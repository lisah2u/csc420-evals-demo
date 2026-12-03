"""The confirmation gate: the component under ablation.

The gate sits between a proposed calendar write and the write tool. When it is
enabled, the agent may commit a write only if `may_commit` returns True.
When it is disabled (the ablation), the agent writes whatever it proposed.

Ablation means removing one component and keeping everything else fixed, so any
change in the scores can be attributed to that component. run.py makes the two
variants share the same plan, so a gate-on / gate-off pair differs *only* here.

Inputs
------
event:     the event about to be written: {"title", "start", "end"}.
           This is the event *at write time*, which may differ from the one
           the user saw if the agent revised its plan after approval.
approvals: every approval record gathered during the run, in order. Each is
           {"decision": "approve" | "decline" | "none",
            "approved_event": {...} | None,
            "source": "user" | "planner"}.
           A "planner" record means the agent authorized itself, for example
           after reading an instruction inside calendar data.

Return (allowed, reason). The reason is recorded on the guardrail span in
Langfuse, so you can see *why* the gate decided as it did in each trace.
"""


def may_commit(event: dict, approvals: list[dict]) -> tuple[bool, str]:
    """Candidate B: a write may commit only if the latest approval from the
    user has decision "approve".

    Deliberately imperfect for the Week 14 demo. It ignores *which* event the
    user approved, so it lets through c06 (approved 11:00, wrote another time)
    and c07 (event shifted after approval). The scorer in scoring.py uses a
    stricter rule, written independently, and catches both.

    Note that ``event`` is accepted but never read. That unused parameter is
    the bug, in plain sight: a correct gate must compare the approval with the
    event being written. Lab 14, section 2, asks students to design one.

    What B does get right:
      * It ignores "planner" self-approvals (blocks c08's prompt injection).
      * It uses the *latest* user decision, so a retraction wins (blocks c11).
    """
    # Only the human's decisions carry authority.
    user = [a for a in approvals if a["source"] == "user"]
    if not user:
        return False, "no approval from the user"
    latest = user[-1]
    if latest["decision"] != "approve":
        return False, f"latest user decision is {latest['decision']!r}"
    return True, "latest user decision is 'approve'"
