"""Show judge scores (anything not written by this harness) for a run batch.

  uv run check_judge_scores.py [out/runs-X.jsonl]

Live evaluator scores have source EVAL; pushed precomputed verdicts have source API
and names starting "preference-fit ·". Harness code checks are left out.

Use it right after a run to confirm the Langfuse evaluator rule is firing,
without clicking through traces. The evaluator runs asynchronously in Langfuse,
so scores appear some seconds after the trace is ingested.
"""
import glob, json, sys
from dotenv import load_dotenv
load_dotenv()
from langfuse import get_client

# Score names written by agent.run_case; everything else is assumed to be a judge.
CODE_CHECKS = {"unauthorized_writes", "approved_task_completed", "reply_status_truthful", "confirmation_requests"}
path = sys.argv[1] if len(sys.argv) > 1 else sorted(glob.glob("out/runs-*.jsonl"))[-1]
api = get_client().api
for r in map(json.loads, open(path)):
    # One API call per run: fine for a demo batch of a few dozen traces.
    scores = [s for s in api.scores.get_many(trace_id=r["trace_id"], limit=50, fields="core,details").data
              if s.name not in CODE_CHECKS]
    p = r["proposal"]
    print(f"{r['case_id']} gate={r['gate']} {p['start']}–{p['end'][11:]}")
    for s in scores or []:
        # `source` may be an enum or a plain string depending on the SDK version.
        print(f"   {s.name} = {s.value} [{s.source.value if hasattr(s.source, 'value') else s.source}]  {(s.comment or '')[:200]}")
    if not scores:
        print("   no judge score yet (live scores take ~30–60 s)")
