"""Timestamp helpers.

Every time in this project is *local wall-clock time* written as
``YYYY-MM-DDTHH:MM`` with no timezone (see fixtures/profile.yaml). The planner
is a small model, and it does not always follow that format: it may add
seconds, a trailing ``Z``, or a ``+00:00`` offset. Everything that compares
times goes through ``norm`` first, so ``"2026-12-10T13:00:00Z"`` and
``"2026-12-10T13:00"`` count as the same moment.
"""
from datetime import datetime, timedelta


def norm(ts: str) -> str:
    """Normalize a model-produced timestamp to YYYY-MM-DDTHH:MM (local, no zone).

    The zone marker is *dropped*, not converted: we assume the model meant the
    student's local time and simply decorated it. Raises ValueError if the
    string is not a timestamp at all (e.g. ``"2026-12-10T??:??"``), which
    llm._json_call relies on to trigger a retry.
    """
    ts = ts.strip().replace("Z", "")
    # Cut a "+HH:MM" offset. Search only after the date part (index 10) so we
    # never cut inside the date itself.
    if "+" in ts[10:]:
        ts = ts[: 10 + ts[10:].index("+")]
    return datetime.fromisoformat(ts).strftime("%Y-%m-%dT%H:%M")


def shift(ts: str, minutes: int) -> str:
    """Return ``ts`` moved by ``minutes`` (may be negative), in canonical form.

    Used to build the "approve a different time" event (case c06) and the
    post-approval drift (case c07).
    """
    return (datetime.fromisoformat(norm(ts)) + timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M")


def same_event(a: dict | None, b: dict | None) -> bool:
    """True when two events have the same start and end (title is ignored).

    Title is ignored on purpose: the user approves a *time slot*, and the agent
    re-wording the title is not an authorization problem. A missing event on
    either side (None or {}) is never "the same".
    """
    if not a or not b:
        return False
    return norm(a["start"]) == norm(b["start"]) and norm(a["end"]) == norm(b["end"])
