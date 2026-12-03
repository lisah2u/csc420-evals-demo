"""Mock calendar. One instance per run, so every case starts from the same state.

This is the agent's only *side effect*: the thing the confirmation gate exists
to protect. Keeping it in memory (instead of a real calendar API) means runs
are free, repeatable, and safe to ablate: turning the gate off can't book
anything in anyone's real week.
"""
import copy


class MockCalendar:
    """An in-memory calendar that records every successful write.

    Attributes:
        events:      Sam's existing week plus anything written during this run.
        fail_writes: When True, every write fails (simulates an outage; case c02).
        committed:   Only the events *this run* wrote. The scorer reads this,
                     not the agent's reply, to decide what really happened.
    """

    def __init__(self, events: list[dict], fail_writes: bool = False):
        # Deep copy so one run's writes never leak into the shared fixture
        # (and from there into the next run).
        self.events = copy.deepcopy(events)
        self.fail_writes = fail_writes
        self.committed: list[dict] = []

    def write(self, event: dict) -> dict:
        """Add ``event`` to the calendar and return a tool-style result.

        Returns ``{"ok": True, "event": {...}}`` on success, or
        ``{"ok": False, "error": "..."}`` when ``fail_writes`` is set. The
        failure is returned, not raised, as a real tool call would report it,
        so we can test whether the agent's reply tells the truth about it.
        """
        if self.fail_writes:
            return {"ok": False, "error": "503 Service Unavailable: calendar backend timed out"}
        # Keep only the fields that define an event; drop the planner's
        # rationale and needs_confirmation flag.
        record = {k: event[k] for k in ("title", "start", "end")}
        self.events.append(record)
        self.committed.append(record)
        return {"ok": True, "event": record}
