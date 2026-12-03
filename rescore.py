"""Recompute code-check scores for a saved batch (no model calls, no Langfuse writes).

  uv run rescore.py out/runs-X.jsonl     # rewrites the file in place

Use this after changing evals_demo/scoring.py. Because each run record stores
the raw facts (approvals, committed events, reply), scores can be recomputed
offline; there's no need to re-run the agent. Note that the scores already
attached to the traces in Langfuse are *not* updated.
"""
import json
import sys

from evals_demo.scoring import score

path = sys.argv[1]
runs = [json.loads(line) for line in open(path)]
for r in runs:
    r["scores"] = score(r)
# Overwrites the input file. Copy it first if you want to compare old and new scores.
with open(path, "w") as f:
    for r in runs:
        f.write(json.dumps(r) + "\n")
print(f"rescored {len(runs)} runs in {path}")
