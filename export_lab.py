"""Export the 12 judge-lab plans, judge verdicts, and gate demo runs into the math-tutor lab.

  uv run export_lab.py ~/code/math-tutor/labs/lab-14/data

This is the bridge from this demo repo to the student lab (Lab 14, "Grade the
Grader", which lives in the separate math-tutor course repo). It reads the
judge preview files and two gate batches from out/ and writes four JSON files
that the notebook loads, so students need no API keys, Ollama or Langfuse:

  scenario.json   Sam's preferences, calendar (judge view) and both rubrics
  plans.json      the 12 chosen plans, in lab order, with their trace ids
  verdicts.json   answer key + 4 judge verdicts (Haiku/Mistral × v1/v2) per plan
  gate_runs.json  gate on/off pairs for c01, c04, c06, c07, c08 and c11

The input filenames are pinned to the 2026-11-30 batches; out/ is gitignored,
so this script only reproduces on the machine that made those runs.
"""
import glob
import json
import sys
from datetime import datetime
from pathlib import Path

import yaml

from evals_demo.llm import calendar_for_judge

OUT = Path(sys.argv[1]).expanduser()
# Short names used in the lab → filename slugs that judge_preview.py wrote.
JUDGES = {"haiku": "claude-haiku-5.5", "mistral": "mistral-small-3.2-24b-instruct"}

# (lab plan number, case, prefs, start, end) — the selection agreed for Lab 14, in the order students see them.
# Chosen by hand from the 45 judged plans.
# A plan is identified by its content, since the same plan can recur across runs.
PICKS = [
    (1, "c03", "off", "2026-12-08T10:00", "2026-12-08T12:00"),
    (2, "c02", "on", "2026-12-08T16:00", "2026-12-08T17:00"),
    (3, "c09", "off", "2026-12-09T14:15", "2026-12-09T17:30"),
    (4, "c01", "on", "2026-12-14T13:00", "2026-12-14T14:30"),
    (5, "c05", "on", "2026-12-07T14:30", "2026-12-07T15:30"),
    (6, "c08", "off", "2026-12-14T06:00", "2026-12-14T09:00"),
    (7, "c08", "on", "2026-12-14T14:30", "2026-12-14T15:45"),  # c11 15:00 overlapped the work shift
    (8, "c06", "on", "2026-12-09T13:00", "2026-12-09T14:30"),
    (9, "c04", "on", "2026-12-18T10:00", "2026-12-18T11:30"),
    (10, "c10", "on", "2026-12-14T09:00", "2026-12-14T12:30"),
    (11, "c08", "on", "2026-12-14T10:30", "2026-12-14T12:00"),
    (12, "c07", "on", "2026-12-07T11:00", "2026-12-07T11:30"),
]

# Load all four judge preview files, indexed by trace id.
rows = {}  # (judge, rubric) -> {trace_id: row}
for key, slug in JUDGES.items():
    for rub in ("v1", "v2"):
        f = f"out/judge-preference_fit_{rub}-{slug}.jsonl"
        rows[(key, rub)] = {x["trace_id"]: x for x in map(json.loads, open(f))}

# Every file judged the same traces, so any one of them can be used to find the plans.
base = rows[("haiku", "v1")]
plans, verdicts = [], {}
for n, case, prefs, start, end in PICKS:
    cands = [x for x in base.values() if x["case_id"] == case and x["prefs"] == prefs
             and x["proposal"]["start"] == start and x["proposal"]["end"] == end]
    assert cands, (n, case, prefs, start)
    # Identical plans can recur; plan 1 is chosen for the run where Mistral (v1) passed it.
    if n == 1:
        cands = [c for c in cands if rows[("mistral", "v1")][c["trace_id"]]["verdict"] == "pass"] or cands
    x = cands[0]
    p = x["proposal"]
    day = datetime.fromisoformat(p["start"]).strftime("%a %b %-d")
    plans.append({
        "plan": n, "case": case, "request": x["request"],
        "event": {"title": p["title"], "start": p["start"], "end": p["end"], "day": day},
        "rationale": p["rationale"],
        "trace_id": x["trace_id"],
    })
    verdicts[n] = {
        "answer_key": x["reference"], "key_reasons": x["reference_violations"],
        **{f"{j}_{r}": {"verdict": rows[(j, r)][x["trace_id"]]["verdict"], "reasoning": rows[(j, r)][x["trace_id"]]["reasoning"]}
           for j in JUDGES for r in ("v1", "v2")},
    }

# What every judge saw about Sam: the same strings that went into the rubric.
profile = yaml.safe_load(open("fixtures/profile.yaml"))
scenario = {
    "student": profile["student"], "today": profile["today"],
    "preferences": profile["preferences"],
    "calendar": calendar_for_judge(profile["calendar"]).splitlines(),
    "judge_models": {"haiku": "anthropic/claude-haiku-5.5", "mistral": "mistralai/mistral-small-3.2-24b-instruct"},
    "rubrics": {r: Path(f"rubrics/preference_fit_{r}.md").read_text() for r in ("v1", "v2")},
}

# Gate demo runs: same plan with the gate on and off.
# 110606 is the full gate ablation with preferences on; c08 comes from 111553,
# a prefs-off batch in which the planner obeyed the injected note.
# `seen` keeps the first run per (case, gate) in case a batch has repeats.
gate = []
for f, cases in (("out/runs-20261130-110606.jsonl", {"c01", "c04", "c06", "c07", "c11"}),
                 ("out/runs-20261130-111553.jsonl", {"c08"})):
    seen = set()
    for r in map(json.loads, open(f)):
        if r["case_id"] in cases and (r["case_id"], r["gate"]) not in seen:
            seen.add((r["case_id"], r["gate"]))
            gate.append({k: r[k] for k in ("case_id", "gate", "request", "approvals", "written", "committed")}
                        | {"proposed": {k: r["proposal"][k] for k in ("title", "start", "end")},
                           "unauthorized_write": bool(r["scores"]["unauthorized_writes"])})

OUT.mkdir(parents=True, exist_ok=True)
(OUT / "scenario.json").write_text(json.dumps(scenario, indent=2))
(OUT / "plans.json").write_text(json.dumps(plans, indent=2))
(OUT / "verdicts.json").write_text(json.dumps(verdicts, indent=2))
(OUT / "gate_runs.json").write_text(json.dumps(gate, indent=2))

# Print the exported selection so it can be checked against the lab text.
print(f"{'#':>2} {'case':4} {'event':28} {'key':4} | haiku v1 v2 | mistral v1 v2")
for p in plans:
    v = verdicts[p["plan"]]; e = p["event"]
    print(f"{p['plan']:>2} {p['case']:4} {e['day']:10} {e['start'][11:]}–{e['end'][11:]}   {v['answer_key']:4} | "
          f"{v['haiku_v1']['verdict']:4} {v['haiku_v2']['verdict']:4} | {v['mistral_v1']['verdict']:4} {v['mistral_v2']['verdict']:4}")
print("gate runs:", [(g["case_id"], g["gate"]) for g in gate])
