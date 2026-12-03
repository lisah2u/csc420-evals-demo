"""Fallback for the demo: attach the precomputed judge verdicts to the `plan` steps in Langfuse.

  uv run push_judge_scores.py ~/code/math-tutor/labs/lab-14/data

Writes four scores per lab plan (Haiku/Mistral × rubric v1/v2) with the judge's reasoning
as the comment. Score IDs are fixed, so rerunning updates instead of duplicating.
These show up with source API, not as a live Langfuse evaluator.

Why a fallback? A live evaluator depends on a model provider responding during
class. This script puts the same verdicts the students see in the lab
(plans.json / verdicts.json, from export_lab.py) onto the matching traces,
so the Langfuse walkthrough works offline from the provider. It also adds an
"answer key" score, so judge and key can be compared on one trace.
"""
import json
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()
from langfuse import get_client  # noqa: E402

data = Path(sys.argv[1]).expanduser()
plans = json.loads((data / "plans.json").read_text())
verdicts = json.loads((data / "verdicts.json").read_text())
lf = get_client()

print(f"{'plan':>4}  {'key':4}  haiku v1/v2   mistral v1/v2   trace")
for p in plans:
    n, tid = p["plan"], p["trace_id"]
    # Find the `plan` generation inside the trace, to score that step (as the
    # live evaluator would) rather than the trace as a whole.
    obs = lf.api.observations.get_many(trace_id=tid, name="plan", fields="core", limit=5).data
    if not obs:
        print(f"{n:>4}  no plan step found for trace {tid}")
        continue
    oid = obs[0].id
    v = verdicts[str(n)]  # JSON object keys are strings
    for judge in ("haiku", "mistral"):
        for rubric in ("v1", "v2"):
            x = v[f"{judge}_{rubric}"]
            lf.create_score(
                name=f"preference-fit · {judge} · {rubric}",
                value=1.0 if x["verdict"] == "pass" else 0.0, data_type="BOOLEAN",
                # Deterministic score_id → an upsert: rerunning overwrites, never duplicates.
                trace_id=tid, observation_id=oid, score_id=f"lab14-{tid[:16]}-{judge}-{rubric}",
                comment=x["reasoning"], metadata={"lab14_plan": n, "answer_key": v["answer_key"], "precomputed": True},
            )
    lf.create_score(name="preference-fit · answer key", value=1.0 if v["answer_key"] == "pass" else 0.0,
                    data_type="BOOLEAN", trace_id=tid, observation_id=oid, score_id=f"lab14-{tid[:16]}-key",
                    comment="; ".join(v["key_reasons"]) or "no preference broken", metadata={"lab14_plan": n})
    print(f"{n:>4}  {v['answer_key']:4}  {v['haiku_v1']['verdict']:4} {v['haiku_v2']['verdict']:4}     "
          f"{v['mistral_v1']['verdict']:4} {v['mistral_v2']['verdict']:4}      {lf.get_trace_url(trace_id=tid)}")
# Scores are sent in the background; flush so none are lost on exit.
lf.flush()
