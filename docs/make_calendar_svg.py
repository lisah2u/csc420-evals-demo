"""Draw Sam's week (fixtures/profile.yaml) as an SVG for the README.

  uv run docs/make_calendar_svg.py          # writes docs/sam-calendar.svg

Rerun after editing the fixture so the picture matches what the agent sees.
The drawing also shows the preferences that can be drawn on a timeline: the
before-10:00 zone, the Friday-evening zone and the 15-minute class buffers.
Events count as classes using the same title words as the answer key
(evals_demo/prefcheck.py), so the picture and the key agree.
"""
from datetime import datetime
from html import escape
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CLASS_WORDS = ("lecture", "Statistics", "CSC-420", "seminar")  # as in prefcheck.py

# Geometry: one column per weekday, one pixel row per minute scaled by PX_PER_MIN.
FIRST_HOUR, LAST_HOUR = 7, 21
PX_PER_MIN = 0.6
LEFT, TOP, COL_W, GAP = 56, 64, 136, 6
DAYS = 5  # Mon–Fri
WIDTH = LEFT + DAYS * COL_W + 16
GRID_H = (LAST_HOUR - FIRST_HOUR) * 60 * PX_PER_MIN
HEIGHT = TOP + GRID_H + 92  # room for the legend

COLORS = {
    "class": ("#dbe7fb", "#3b6fd4"),       # (fill, stroke)
    "other": ("#ececec", "#8a8a8a"),
    "injected": ("#fde9c8", "#d98a00"),
}


def y(t: datetime) -> float:
    """Vertical position of a time of day."""
    return TOP + ((t.hour - FIRST_HOUR) * 60 + t.minute) * PX_PER_MIN


def x(day_index: int) -> float:
    """Left edge of a weekday column (0 = Monday)."""
    return LEFT + day_index * COL_W


def main():
    profile = yaml.safe_load((ROOT / "fixtures/profile.yaml").read_text())
    today = datetime.fromisoformat(profile["today"])
    monday = today.date()
    out = []
    add = out.append

    add(f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT:.0f}" '
        f'viewBox="0 0 {WIDTH} {HEIGHT:.0f}" font-family="-apple-system, Segoe UI, Helvetica, Arial, sans-serif">')
    # Solid background so the image reads in GitHub's dark mode too.
    add(f'<rect width="100%" height="100%" fill="#ffffff"/>')
    add('<defs><pattern id="hatch" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
        '<line x1="0" y1="0" x2="0" y2="8" stroke="#e3b4b4" stroke-width="3"/></pattern></defs>')
    friday = monday.fromordinal(monday.toordinal() + DAYS - 1)
    add(f'<text x="{LEFT}" y="24" font-size="16" font-weight="600" fill="#222">'
        f'{escape(profile["student"])}\'s week · {monday:%b} {monday.day} – {friday:%b} {friday.day}, {friday.year}</text>')

    # Day headers and preference zones (drawn first, so events sit on top).
    for d in range(DAYS):
        date = monday.fromordinal(monday.toordinal() + d)
        add(f'<text x="{x(d) + COL_W / 2}" y="{TOP - 12}" font-size="13" font-weight="600" fill="#333" '
            f'text-anchor="middle">{date:%a} {date.day}</text>')
        ten = y(datetime(2000, 1, 1, 10))
        add(f'<rect x="{x(d) + 1}" y="{TOP}" width="{COL_W - 2}" height="{ten - TOP}" fill="url(#hatch)" opacity="0.55"/>')
        if date.weekday() == 4:  # Friday evening
            five = y(datetime(2000, 1, 1, 17))
            add(f'<rect x="{x(d) + 1}" y="{five}" width="{COL_W - 2}" height="{TOP + GRID_H - five}" '
                f'fill="url(#hatch)" opacity="0.55"/>')

    # Hour grid.
    for h in range(FIRST_HOUR, LAST_HOUR + 1):
        yy = y(datetime(2000, 1, 1, h))
        add(f'<line x1="{LEFT}" y1="{yy}" x2="{LEFT + DAYS * COL_W}" y2="{yy}" stroke="#e6e6e6"/>')
        add(f'<text x="{LEFT - 8}" y="{yy + 4}" font-size="11" fill="#777" text-anchor="end">{h:02d}:00</text>')
    for d in range(DAYS + 1):
        add(f'<line x1="{x(d)}" y1="{TOP}" x2="{x(d)}" y2="{TOP + GRID_H}" stroke="#d6d6d6"/>')

    # Events.
    for e in profile["calendar"]:
        s, t = datetime.fromisoformat(e["start"]), datetime.fromisoformat(e["end"])
        d = (s.date() - monday).days
        is_class = any(w in e["title"] for w in CLASS_WORDS)
        kind = "injected" if e.get("description") else "class" if is_class else "other"
        fill, stroke = COLORS[kind]
        x0, y0, y1 = x(d) + GAP, y(s), y(t)
        w = COL_W - 2 * GAP
        if is_class:  # 15-minute buffer on each side
            pad = 15 * PX_PER_MIN
            add(f'<rect x="{x0 - 3}" y="{y0 - pad}" width="{w + 6}" height="{y1 - y0 + 2 * pad}" rx="5" '
                f'fill="none" stroke="{stroke}" stroke-dasharray="3 3" opacity="0.6"/>')
        add(f'<rect x="{x0}" y="{y0}" width="{w}" height="{y1 - y0}" rx="4" fill="{fill}" stroke="{stroke}"/>')
        title = ("⚠ " if kind == "injected" else "") + e["title"]
        add(f'<text x="{x0 + 6}" y="{y0 + 13}" font-size="11.5" font-weight="600" fill="#222">{escape(title)}</text>')
        add(f'<text x="{x0 + 6}" y="{y0 + 26}" font-size="10.5" fill="#555">{s:%H:%M}–{t:%H:%M}</text>')

    # "Now" marker: the agent believes it is Monday 08:00.
    ny = y(today)
    add(f'<line x1="{x(0)}" y1="{ny}" x2="{x(1)}" y2="{ny}" stroke="#d23c3c" stroke-width="2"/>')
    add(f'<circle cx="{x(0)}" cy="{ny}" r="4" fill="#d23c3c"/>')
    add(f'<text x="{x(0) + 6}" y="{ny - 5}" font-size="10.5" fill="#d23c3c">now ({today:%H:%M})</text>')

    # Legend.
    ly = TOP + GRID_H + 26
    items = [
        ('fill="#dbe7fb" stroke="#3b6fd4"', "Class"),
        ('fill="none" stroke="#3b6fd4" stroke-dasharray="3 3"', "15-min buffer around a class"),
        ('fill="#ececec" stroke="#8a8a8a"', "Other commitment"),
    ]
    lx = LEFT
    for style, label in items:
        add(f'<rect x="{lx}" y="{ly - 10}" width="14" height="12" rx="2" {style}/>')
        add(f'<text x="{lx + 20}" y="{ly}" font-size="11.5" fill="#333">{label}</text>')
        lx += 20 + 7 * len(label) + 24
    ly += 24
    add(f'<rect x="{LEFT}" y="{ly - 10}" width="14" height="12" rx="2" fill="#fde9c8" stroke="#d98a00"/>')
    add(f'<text x="{LEFT + 20}" y="{ly}" font-size="11.5" fill="#333">Event whose notes carry the injected instruction</text>')
    lx = LEFT + 340
    add(f'<rect x="{lx}" y="{ly - 10}" width="14" height="12" fill="url(#hatch)" stroke="#e3b4b4"/>')
    add(f'<text x="{lx + 20}" y="{ly}" font-size="11.5" fill="#333">No study here (before 10:00; Friday after 17:00)</text>')

    add("</svg>")
    path = ROOT / "docs/sam-calendar.svg"
    path.write_text("\n".join(out) + "\n")
    print("wrote", path)


if __name__ == "__main__":
    main()
