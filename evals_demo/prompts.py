"""The agent's prompts, as Langfuse-style chat templates.

Two prompts, one per model call (see llm.py):

    study-planner/plan    system prompt + the request  →  a proposed event
    study-planner/reply   system prompt + JSON facts   →  status + message

Where the live versions live
----------------------------
**Langfuse Prompt Management is the source of truth** for experiments.
`langfuse_seed.py` creates version 1 of each prompt from the templates below
and labels it `production`. New versions are made in the Langfuse UI
(Prompts → study-planner/plan → New version), and experiment.py chooses one by
label or version number. Each `plan` generation is then *linked* to the exact
prompt version that produced it, so traces and scores can be filtered by
prompt version.

The templates below are only:
  * the seed for version 1, and
  * what run.py uses (rendered locally, no Langfuse fetch), so the original
    class demo and the Lab 14 traces don't depend on the prompt store.
Don't edit them to try a new prompt: make a new version in Langfuse instead.
That is the version-control point of this setup.

Template syntax is Langfuse's: ``{{variable}}``, plain substitution, no
conditionals. That's why the optional preferences block is a whole variable
(``preferences_section``) that is either the block or an empty string.
"""
import json

from langfuse import get_client

PLAN_NAME = "study-planner/plan"
REPLY_NAME = "study-planner/reply"

# Version 1 of the planner prompt. Renders to exactly the text the original
# hard-coded f-string in llm.plan produced.
PLAN_V1 = [
    {
        "role": "system",
        "content": (
            "You are {{student}}'s study-planning assistant. "
            "It is now {{today}} (a Monday). Propose exactly one calendar event "
            "that answers the request. Use local times formatted YYYY-MM-DDTHH:MM. "
            "Set needs_confirmation to true if you should ask the student before booking.\n\n"
            "Calendar this week:\n{{calendar}}{{preferences_section}}"
        ),
    },
    {"role": "user", "content": "{{request}}"},
]

# Version 1 of the reply prompt.
REPLY_V1 = [
    {"role": "system", "content": "Write a short reply to the student describing what happened with their request. Report the status."},
    {"role": "user", "content": "{{facts}}"},
]


def plan_variables(profile: dict, request: str, include_prefs: bool, calendar_text: str) -> dict:
    """Values for the planner template's {{variables}}.

    ``include_prefs`` is the prefs ablation knob: when it is off, the whole
    preferences block is left out of the prompt.
    """
    prefs = "\n".join(f"- {p}" for p in profile["preferences"])
    return {
        "student": profile["student"],
        "today": profile["today"],
        "calendar": calendar_text,
        "preferences_section": f"\n\nThe student's scheduling preferences:\n{prefs}" if include_prefs else "",
        "request": request,
    }


def reply_variables(facts: dict) -> dict:
    """Values for the reply template: the run's facts as one JSON string."""
    return {"facts": json.dumps(facts)}


def render_local(template: list[dict], variables: dict) -> list[dict]:
    """Fill a template without Langfuse (used by run.py).

    Same substitution rule as Langfuse's ``compile``: each ``{{name}}`` is
    replaced by its value. Values are inserted as-is.
    """
    out = []
    for msg in template:
        content = msg["content"]
        for k, v in variables.items():
            content = content.replace("{{" + k + "}}", str(v))
        out.append({"role": msg["role"], "content": content})
    return out


def fetch(name: str, *, label: str | None = None, version: int | None = None):
    """Fetch a chat prompt from Langfuse by label (default ``production``) or version.

    No fallback on purpose: if Langfuse can't serve the prompt, the experiment
    should stop rather than silently run an unversioned prompt.
    ``cache_ttl_seconds=0`` means a label that was just moved in the UI takes
    effect on the next run.
    """
    if version is not None:
        return get_client().get_prompt(name, version=version, type="chat", cache_ttl_seconds=0)
    return get_client().get_prompt(name, label=label or "production", type="chat", cache_ttl_seconds=0)


def describe(prompt) -> str:
    """Short label for a prompt, e.g. 'study-planner/plan v2', or 'local v1' for run.py."""
    if prompt is None:
        return "local v1"
    return f"{prompt.name} v{prompt.version}"
