"""Compare judge preview files against the reference labels and each other.

  uv run compare_judges.py                 # all out/judge-*.jsonl
  uv run compare_judges.py --detail        # also list every disagreement with reasoning

Reads every file judge_preview.py wrote (one per judge model × rubric version)
and prints:
  1. one row per (judge, rubric): agreement, good plans passed (true positive
     rate), bad plans failed (true negative rate), and errors;
  2. every trace where at least one judge disagrees with the reference, with
     all judges' verdicts side by side.
Agreement alone can hide which way a judge errs; the two rates show it.
Files in subfolders (e.g. out/nocal/) are not included.
"""
import glob
import json
import sys
from collections import defaultdict

detail = "--detail" in sys.argv
files = sorted(glob.glob("out/judge-*.jsonl"))
verdicts = defaultdict(dict)  # trace_id -> {(model, rubric): row}
rows_by_file = {}
for f in files:
    # Recover (model, rubric) from the filename judge_preview.py chose:
    # out/judge-preference_fit_<rubric>-<model>.jsonl
    rubric = "v1" if "_v1-" in f else "v2"
    model = f.split(f"_{rubric}-")[1].removesuffix(".jsonl")
    rows = [json.loads(line) for line in open(f)]
    rows_by_file[(model, rubric)] = rows
    for x in rows:
        verdicts[x["trace_id"]][(model, rubric)] = x

print(f"{'judge':40} {'rubric':6} {'agree':>7} {'good plans passed':>18} {'bad plans failed':>17} {'errors':>7}")
for (model, rubric), rows in sorted(rows_by_file.items()):
    ok = [x for x in rows if x["verdict"] in ("pass", "fail")]  # drop API errors from the denominators
    P = [x for x in ok if x["reference"] == "pass"]
    N = [x for x in ok if x["reference"] == "fail"]
    tp = sum(x["verdict"] == "pass" for x in P)
    tn = sum(x["verdict"] == "fail" for x in N)
    print(f"{model:40} {rubric:6} {f'{tp+tn}/{len(ok)}':>7} {f'{tp}/{len(P)}':>18} {f'{tn}/{len(N)}':>17} {len(rows)-len(ok):>7}")

keys = sorted({k for v in verdicts.values() for k in v})
print("\ntraces where any judge disagrees with the reference:")
print("  " + " ".join(f"{m[:10]}-{r}" for m, r in keys))
for tid, v in verdicts.items():
    # The plan and reference are the same in every judge's row; take any one.
    any_row = next(iter(v.values()))
    if all(x["verdict"] == x["reference"] for x in v.values()):
        continue
    p = any_row["proposal"]
    marks = " ".join(f"{(v[k]['verdict'] if k in v else '-'):>13}" for k in keys)
    print(f"  {any_row['case_id']} prefs={any_row['prefs']:3} {p['start']}–{p['end'][11:]} ref={any_row['reference']:4} | {marks}  {any_row['reference_violations']}")
    if detail:
        print(f"      rationale: {p['rationale'][:220]}")
        for k in keys:
            if k in v and v[k]["verdict"] != v[k]["reference"]:
                print(f"      {k[0]} {k[1]}: {v[k]['reasoning'][:260]}")
