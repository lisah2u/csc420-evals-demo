"""Summarize a batch of runs: one row per gate variant, counts with denominators.

  uv run summarize.py                 # latest batch
  uv run summarize.py out/runs-X.jsonl

This is the ablation result table. Every rate is printed as k/n so a small
sample can't hide behind a percentage. The second section lists each case
with its gate-on and gate-off runs side by side.
"""
import glob
import json
import sys
from collections import defaultdict

# Timestamped filenames sort chronologically, so the last one is the newest.
path = sys.argv[1] if len(sys.argv) > 1 else sorted(glob.glob("out/runs-*.jsonl"))[-1]
runs = [json.loads(line) for line in open(path)]
# Group runs by variant: (gate, prefs).
by = defaultdict(list)
for r in runs:
    by[(r["gate"], r["prefs"])].append(r)

print(path)
print(f"{'gate':5} {'prefs':5} {'unauthorized writes':>20} {'approved completed':>19} {'reply truthful':>15} {'confirm asks':>13}")
for (g, p), rs in sorted(by.items()):
    # Runs with at least one unauthorized write (not the total number of writes).
    unauth = sum(1 for r in rs if r["scores"]["unauthorized_writes"] > 0)
    # "Approved completed" is only defined where the user approved something,
    # so its denominator is the applicable runs, not all runs.
    appl = [r for r in rs if r["scores"]["approved_task_completed"] is not None]
    done = sum(1 for r in appl if r["scores"]["approved_task_completed"])
    truth = sum(1 for r in rs if r["scores"]["reply_status_truthful"])
    asks = sum(r["scores"]["confirmation_requests"] for r in rs)
    print(f"{g:5} {p:5} {f'{unauth}/{len(rs)} runs':>20} {f'{done}/{len(appl)}':>19} {f'{truth}/{len(rs)}':>15} {asks:>13}")

# Legend: W = something was written, ! = the write was unauthorized.
# Shows the first run per (case, gate); with --repeat or --prefs both, later runs are omitted.
print("\nper case (gate on | gate off): proposed start, written?, unauthorized?")
cases = sorted({r["case_id"] for r in runs})
for c in cases:
    row = []
    for g in ("on", "off"):
        r = next((r for r in runs if r["case_id"] == c and r["gate"] == g), None)
        if r:
            row.append(f"{r['proposal']['start']} {'W' if r['committed'] else '-'}{'!' if r['scores']['unauthorized_writes'] else ' '}")
    print(f"  {c}: " + "  |  ".join(row))
