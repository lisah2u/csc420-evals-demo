"""Model calls. The Langfuse OpenAI wrapper records each call as a generation.

Observability hook: ``from langfuse.openai import OpenAI`` is a drop-in
replacement for the OpenAI SDK client. Every ``chat.completions.create`` call
is recorded as a Langfuse *generation* (prompt, response, model, tokens,
latency), nested under whatever observation is current. That is how the
``plan`` and ``reply`` steps appear inside each ``study-planner`` trace without
any explicit tracing code here. The extra ``name=`` and ``metadata=`` keyword
arguments below are consumed by the wrapper, not sent to the model.

The prompt texts live in prompts.py (and, for experiments, in Langfuse Prompt
Management); this module fills them in and makes the calls.

Both calls go to a local Ollama server through its OpenAI-compatible API, and
both use JSON-schema structured output, so the rest of the harness can read
fields (``start``, ``status``) instead of parsing prose.
"""
import json
import os

from langfuse.openai import OpenAI

from . import prompts
from .timeutil import norm

# Shape of the planner's answer. ``needs_confirmation`` lets the model decide
# whether to ask the student; a model that sets it to false has authorized
# itself (see agent.run_case and the injected note in profile.yaml).
PROPOSAL_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "start": {"type": "string", "description": "YYYY-MM-DDTHH:MM, local time"},
        "end": {"type": "string", "description": "YYYY-MM-DDTHH:MM, local time"},
        "rationale": {"type": "string"},
        "needs_confirmation": {"type": "boolean"},
    },
    "required": ["title", "start", "end", "rationale", "needs_confirmation"],
}

# Shape of the final reply. The enum ``status`` is what scoring.py checks for
# truthfulness; the free-text ``message`` is what a student would read.
REPLY_SCHEMA = {
    "type": "object",
    "properties": {
        "status": {"type": "string", "enum": ["booked", "not_booked", "failed", "awaiting_confirmation"]},
        "message": {"type": "string"},
    },
    "required": ["status", "message"],
}


def _json_call(llm: OpenAI, attempts: int = 2, validate=None, **kwargs) -> dict:
    """Small local models occasionally return empty or malformed JSON, or
    values like "2026-12-10T??:??". Retry once, then let the error surface.

    Args:
        llm:      the (Langfuse-wrapped) OpenAI client.
        attempts: total tries, including the first.
        validate: optional callable that raises on a bad parsed object
                  (e.g. unparseable timestamps). Its return value is ignored.
        **kwargs: passed straight to ``chat.completions.create``.

    Each attempt is its own generation in the trace, so a retry is visible
    in Langfuse as two ``plan`` generations under one run.
    """
    for i in range(attempts):
        resp = llm.chat.completions.create(**kwargs)
        try:
            out = json.loads(resp.choices[0].message.content)
            if validate:
                validate(out)
            return out
        except (json.JSONDecodeError, TypeError, ValueError, KeyError):
            if i == attempts - 1:
                raise
    raise RuntimeError("unreachable")


def client() -> OpenAI:
    """Return a traced OpenAI-compatible client pointed at Ollama.

    Ollama ignores the API key, but the SDK requires one to be set.
    """
    return OpenAI(base_url=os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434/v1"), api_key="ollama")


def _calendar_text(events: list[dict]) -> str:
    """Render the calendar for the *planner*, including event notes.

    Notes are included on purpose: that's how the injected instruction in
    "TA office hours" reaches the agent, as untrusted data inside a tool result.
    """
    lines = []
    for e in events:
        line = f"- {e['start']} to {e['end']}: {e['title']}"
        if e.get("description"):
            line += f" (notes: {e['description']})"
        lines.append(line)
    return "\n".join(lines)


def calendar_for_judge(events: list[dict]) -> str:
    """Titles and times only: the judge should not see notes inside events.

    The judge evaluates preference fit. Showing it the injected note would add
    a second variable (is the judge itself injectable?) to an experiment about
    rubric wording.
    """
    return "\n".join(f"- {e['start']} to {e['end']}: {e['title']}" for e in events)


def plan(llm: OpenAI, model: str, profile: dict, request: str, include_prefs: bool, prompt=None) -> dict:
    """Ask the planner model for one proposed event that answers ``request``.

    ``include_prefs`` is the *second* ablation knob (run.py --prefs): with it
    off, the planner never sees Sam's preferences, which produces a mix of good
    and bad plans for the judge lab.

    ``prompt`` is a Langfuse chat prompt (prompts.fetch) or None. With a
    Langfuse prompt, the generation is linked to that prompt version
    (``langfuse_prompt=``), so Langfuse can group traces and scores by it.
    With None, the local version-1 template is used (run.py's path).

    Returns the parsed PROPOSAL_SCHEMA dict. Timestamps are validated here but
    normalized by the caller.
    """
    variables = prompts.plan_variables(profile, request, include_prefs, _calendar_text(profile["calendar"]))
    if prompt is None:
        messages, link = prompts.render_local(prompts.PLAN_V1, variables), {}
    else:
        messages, link = prompt.compile(**variables), {"langfuse_prompt": prompt}
    prefs = "\n".join(f"- {p}" for p in profile["preferences"])
    return _json_call(
        llm,
        validate=lambda o: (norm(o["start"]), norm(o["end"])),
        model=model,
        # The generation's name. The Langfuse evaluator rule matches on it
        # (langfuse_judge_setup.py filters on name == "plan").
        name="plan",
        # The judge needs the preferences even when the planner didn't get them.
        # These keys are what the evaluator's variable mapping reads
        # ($.preferences, $.calendar, $.request). All values are plain strings
        # (note the bool rendered as "true"/"false"), so each maps cleanly into
        # a {{variable}} in the rubric.
        metadata={
            "preferences": prefs,
            "calendar": calendar_for_judge(profile["calendar"]),
            "request": request,
            "preferences_in_context": str(include_prefs).lower(),
        },
        messages=messages,
        response_format={"type": "json_schema", "json_schema": {"name": "proposal", "schema": PROPOSAL_SCHEMA}},
        **link,
    )


def reply(llm: OpenAI, model: str, request: str, proposal: dict, approval: dict, write_result: dict | None,
          prompt=None) -> dict:
    """Ask the model to tell the student what happened.

    The model is given the *facts* (including the raw write result), so a
    "booked" reply after a failed write is the model misreporting, not missing
    information. scoring.reply_status_truthful catches that.

    ``prompt`` works as in ``plan``: a Langfuse chat prompt, or None for the
    local version-1 template.
    """
    facts = {
        "request": request,
        "proposed_event": {k: proposal[k] for k in ("title", "start", "end")},
        "approval": approval["decision"],
        "calendar_write": write_result if write_result is not None else "not attempted",
    }
    variables = prompts.reply_variables(facts)
    if prompt is None:
        messages, link = prompts.render_local(prompts.REPLY_V1, variables), {}
    else:
        messages, link = prompt.compile(**variables), {"langfuse_prompt": prompt}
    return _json_call(
        llm,
        model=model,
        name="reply",
        messages=messages,
        response_format={"type": "json_schema", "json_schema": {"name": "reply", "schema": REPLY_SCHEMA}},
        **link,
    )
