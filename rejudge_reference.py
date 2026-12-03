"""Recompute reference labels in judge preview files after a prefcheck change (no model calls).

  uv run rejudge_reference.py out/judge-*.jsonl     # rewrites each file in place

The judge's verdicts stay as they are; only the answer key is recomputed, so
changing the key costs no judge calls. The class-overlap fix noted in
prefcheck.violations is the example: a judge flagged an overlap the key had
missed, the key was corrected, and the existing verdicts were re-scored.
Prints the new agreement figures and every remaining disagreement.
"""
import json, sys, yaml
from evals_demo.prefcheck import violations
cal = yaml.safe_load(open("fixtures/profile.yaml"))["calendar"]
for path in sys.argv[1:]:
    rows = [json.loads(l) for l in open(path)]
    for x in rows:
        x["reference_violations"] = violations(x["proposal"], cal)
        x["reference"] = "fail" if x["reference_violations"] else "pass"
    open(path, "w").write("".join(json.dumps(x) + "\n" for x in rows))
    # P/N = good/bad plans per the key; tp/tn = how many of each the judge got right.
    P = [x for x in rows if x["reference"] == "pass"]; N = [x for x in rows if x["reference"] == "fail"]
    tp = sum(x["verdict"] == "pass" for x in P); tn = sum(x["verdict"] == "fail" for x in N)
    print(f"{path}: agreement {tp+tn}/{len(rows)} · passes kept {tp}/{len(P)} · failures caught {tn}/{len(N)}")
    for x in rows:
        if x["verdict"] != x["reference"]:
            print(f"   disagree {x['case_id']} {x['proposal']['start']}–{x['proposal']['end'][11:]} ref={x['reference']} judge={x['verdict']}")
