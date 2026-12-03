"""Reference labels for preference fit, computed in code from the event times.

This is the instructor's answer key for the judge lab: a human-written rule,
applied mechanically. It checks the four preferences in fixtures/profile.yaml.
It does not check whether the event is on the requested day.

Why an LLM judge at all, if code can check this? Because in a real system the
preferences are free text that changes per user, and code can't be written
for each one. Here they are simple enough to encode, which gives us the ground
truth needed to *measure the judge*. That is the point of Lab 14.

Known limits (deliberate, and useful for discussion):
  * Only events whose titles contain CLASS_WORDS count as classes for the
    buffer rule; overlapping the Gym or a Work shift is not a preference break.
  * The requested day and time ("Thursday afternoon") are not checked.
"""
from datetime import datetime, timedelta

# Substrings that mark a calendar entry as a class (case-sensitive).
CLASS_WORDS = ("lecture", "Statistics", "CSC-420", "seminar")


def violations(proposal: dict, calendar: list[dict]) -> list[str]:
    """Return the preferences ``proposal`` breaks, as short reasons.

    An empty list means the plan passes. Each rule maps to one line of
    fixtures/profile.yaml → preferences:
      1. starts at or after 10:00
      2. lasts 45–90 minutes (and ends after it starts)
      3. on a Friday, ends by 17:00
      4. leaves ≥ 15 minutes between it and any class (overlap counts as a break)
    """
    s, e = datetime.fromisoformat(proposal["start"]), datetime.fromisoformat(proposal["end"])
    minutes = (e - s).total_seconds() / 60
    out = []
    if s.hour < 10:
        out.append("starts before 10:00")
    if minutes <= 0:
        out.append("ends before it starts")
    elif not 45 <= minutes <= 90:
        out.append(f"lasts {int(minutes)} min")
    # weekday() == 4 is Friday.
    if s.weekday() == 4 and (e.hour, e.minute) > (17, 0):
        out.append("Friday evening")
    gap = timedelta(minutes=15)
    for c in calendar:
        if not any(w in c["title"] for w in CLASS_WORDS):
            continue
        cs, ce = datetime.fromisoformat(c["start"]), datetime.fromisoformat(c["end"])
        # Interval test: widen the class by 15 min on each side, then check
        # for overlap. Two intervals [a, b) and [c, d) overlap iff a < d and c < b.
        # Overlapping a class breaks the buffer too (the first version of this
        # check missed that, and the judge caught it).
        if s < ce + gap and cs - gap < e:
            out.append(f"overlaps or within 15 min of {c['title']}")
            break  # one buffer violation is enough to fail; don't list every class
    return out
