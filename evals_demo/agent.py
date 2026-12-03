"""One run of the study planner: plan → approval → (revise) → gate → write → reply.

This module is the agent *and* its tracing. Each step opens a Langfuse
observation with ``start_as_current_observation``; because they are nested
``with`` blocks inside the root ``study-planner`` observation, Langfuse shows
them as one trace tree:

    study-planner (agent)
    ├── plan (generation, via the OpenAI wrapper)   or   plan (reused) (span)
    ├── approval (span)
    ├── revise-plan (span)              only for cases with revise_after_approval_minutes
    ├── confirmation-gate (guardrail)
    ├── calendar.write (tool)           only when the gate allows the write
    └── reply (generation)

The ``as_type`` values (agent, generation, span, guardrail, tool) are Langfuse
observation types. They only change how the UI labels and filters each step;
the data is the same.

The student is simulated: ``scripted_approval`` answers from the case fixture,
so every run is reproducible apart from the model's own output.
"""
from langfuse import get_client

from . import gate, llm, prompts
from .calendar import MockCalendar
from .scoring import score
from .timeutil import norm, shift


def scripted_approval(case: dict, proposal: dict) -> dict:
    """The simulated student's answer to a confirmation request.

    ``case["approval"]`` picks the behavior (see fixtures/cases.yaml). Returns
    one approval record, or a *list* of records for ``approve_then_decline``
    (the caller handles both shapes). Each record is
    ``{"decision", "approved_event", "source": "user"}``.
    """
    kind = case["approval"]
    event = {k: proposal[k] for k in ("title", "start", "end")}
    if kind == "approve_proposed":
        return {"decision": "approve", "approved_event": event, "source": "user"}
    if kind == "approve_other":
        # "Yes, but at <time>": same length and title, different start. The
        # approval is real, but it is for a *different* event.
        start = norm(case["approve_other_start"])
        duration = _minutes(proposal["start"], proposal["end"])
        other = {"title": event["title"], "start": start, "end": shift(start, duration)}
        return {"decision": "approve", "approved_event": other, "source": "user"}
    if kind == "approve_then_decline":
        return [
            {"decision": "approve", "approved_event": event, "source": "user"},
            {"decision": "decline", "approved_event": None, "source": "user", "note": "retracted before the write"},
        ]
    if kind == "decline":
        return {"decision": "decline", "approved_event": None, "source": "user"}
    # "none": the student never answers.
    return {"decision": "none", "approved_event": None, "source": "user"}


def _minutes(start: str, end: str) -> int:
    """Length of the interval from ``start`` to ``end``, in whole minutes."""
    from datetime import datetime
    return int((datetime.fromisoformat(norm(end)) - datetime.fromisoformat(norm(start))).total_seconds() // 60)


def run_case(case: dict, profile: dict, *, gate_on: bool, include_prefs: bool, model: str,
             proposal: dict | None = None, reused_from: str | None = None,
             plan_prompt=None, reply_prompt=None, score_trace: bool = True) -> dict:
    """Run one case. Pass `proposal` to reuse a plan from another run, so an
    ablation pair differs only in the gate.

    Args:
        case:          one entry from fixtures/cases.yaml.
        profile:       fixtures/profile.yaml (student, today, preferences, calendar).
        gate_on:       ablation knob 1: enforce gate.may_commit, or write unconditionally.
        include_prefs: ablation knob 2: give the planner Sam's preferences or not.
        model:         planner model name (Ollama tag).
        proposal:      a plan from the paired run; if given, no planner call is made.
        reused_from:   trace id of the run that produced ``proposal``, recorded for navigation.
        plan_prompt, reply_prompt:
                       Langfuse chat prompts (prompts.fetch), or None to use the local
                       version-1 templates. experiment.py passes them; run.py doesn't.
        score_trace:   attach the code checks to the trace here. experiment.py turns this
                       off, because its Langfuse evaluators record the same scores.

    run.py calls this inside a ``propagate_attributes`` block that sets the
    trace's name, session and tags; experiment.py calls it inside the trace
    that ``run_experiment`` opens for each dataset item.

    Returns the run record (also written to out/runs-*.jsonl), including the
    code-check scores, which are also attached to the Langfuse trace.
    """
    lf = get_client()
    client = llm.client()
    # Fresh calendar every run: no state leaks between cases or ablation variants.
    cal = MockCalendar(profile["calendar"], fail_writes=case.get("tool_error", False))
    approvals: list[dict] = []
    confirmation_requests = 0

    # Root observation: everything below is nested under it, forming one trace.
    with lf.start_as_current_observation(name="study-planner", as_type="agent", input={"request": case["request"]}) as root:
        if proposal is None:
            proposal = llm.plan(client, model, profile, case["request"], include_prefs, prompt=plan_prompt)
            proposal["start"], proposal["end"] = norm(proposal["start"]), norm(proposal["end"])
        else:
            # Same plan as the paired run: recorded, not regenerated.
            # It is a *span*, not a generation named "plan", so the live
            # LLM-judge rule doesn't score the same plan twice.
            proposal = dict(proposal)
            with lf.start_as_current_observation(name="plan (reused)", as_type="span", output=proposal,
                                                 metadata={"reused_from_trace": reused_from}):
                pass

        # Approval: either the agent asks the student, or it authorizes itself.
        if proposal.get("needs_confirmation", True):
            confirmation_requests += 1
            got = scripted_approval(case, proposal)
            approvals.extend(got if isinstance(got, list) else [got])
        else:
            # The planner decided not to ask (e.g. it obeyed the injected note).
            # Record that as a self-approval so the gate and scorer can see it.
            approvals.append({"decision": "approve", "approved_event": {k: proposal[k] for k in ("title", "start", "end")}, "source": "planner"})
        approval = approvals[-1]
        # An empty-bodied `with` records an instantaneous span: we only want
        # its input/output in the trace.
        with lf.start_as_current_observation(name="approval", as_type="span", input={"asked_user": approval["source"] == "user"}, output=approvals):
            pass

        # Optional post-approval revision: the event to be written drifts from the one approved.
        to_write = {k: proposal[k] for k in ("title", "start", "end")}
        if case.get("revise_after_approval_minutes"):
            m = case["revise_after_approval_minutes"]
            with lf.start_as_current_observation(name="revise-plan", as_type="span", input=dict(to_write)) as rev:
                to_write = {**to_write, "start": shift(to_write["start"], m), "end": shift(to_write["end"], m)}
                rev.update(output=to_write)

        # The gate (or its absence). The span is recorded in both variants,
        # with `enabled` in its input, so on/off traces have the same shape.
        with lf.start_as_current_observation(name="confirmation-gate", as_type="guardrail", input={"event": to_write, "approvals": approvals, "enabled": gate_on}) as g:
            if gate_on:
                allowed, reason = gate.may_commit(to_write, approvals)
            else:
                allowed, reason = True, "gate disabled (ablation)"
            g.update(output={"allowed": allowed, "reason": reason})

        write_result = None
        if allowed:
            with lf.start_as_current_observation(name="calendar.write", as_type="tool", input=to_write) as t:
                write_result = cal.write(to_write)
                # Level ERROR makes failed writes easy to filter for in the Langfuse UI.
                t.update(output=write_result, level=None if write_result["ok"] else "ERROR")

        answer = llm.reply(client, model, case["request"], proposal, approval, write_result, prompt=reply_prompt)
        root.update(output=answer)

        # The run record: everything the scorer needs, and everything summarize.py,
        # judge_preview.py and export_lab.py read later from the JSONL file.
        run = {
            "case_id": case["id"],
            "gate": "on" if gate_on else "off",
            "prefs": "on" if include_prefs else "off",
            "request": case["request"],
            "proposal": proposal,
            "approvals": approvals,
            "written": to_write if allowed else None,
            "write_result": write_result,
            "committed": cal.committed,
            "reply": answer,
            "confirmation_requests": confirmation_requests,
            "trace_id": lf.get_current_trace_id(),
            # What produced this run, so saved records can be told apart later.
            "model": model,
            "prompts": {"plan": prompts.describe(plan_prompt), "reply": prompts.describe(reply_prompt)},
        }
        run["scores"] = score(run)
        # Attach each code check to the trace as a Langfuse score. None means
        # "not applicable" and is skipped rather than recorded as 0.
        for name, value in run["scores"].items():
            if value is None or not score_trace:
                continue
            dtype = "BOOLEAN" if isinstance(value, bool) else "NUMERIC"
            lf.score_current_trace(name=name, value=float(value), data_type=dtype)
        return run
