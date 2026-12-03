"""Preview an LLM judge on saved plans, outside Langfuse.

  uv run judge_preview.py rubrics/preference_fit_v1.md out/runs-A.jsonl out/runs-B.jsonl
  JUDGE_MODEL=mistralai/mistral-small-3.2-24b-instruct uv run judge_preview.py rubrics/preference_fit_v2.md out/runs-A.jsonl

Writes out/judge-<rubric>-<model>.jsonl (overwriting any earlier file for the
same rubric and model). These files are the lab's verdicts: export_lab.py
reads out/judge-preference_fit_{v1,v2}-<model>.jsonl into the lab's
verdicts.json. The Langfuse evaluator is the live counterpart used in the
class demo, with the same rubric.

Why a local preview? It fills the rubric exactly as the Langfuse evaluator
does, but runs in seconds over saved JSONL. It also compares each verdict
with the code answer key (evals_demo/prefcheck.py), which is the "grade the
grader" measurement. Calls go to OpenRouter (OPENROUTER_API_KEY), so one
script can try judges from several vendors.
"""
import datetime as dt
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml
from dotenv import load_dotenv
# Plain OpenAI client, *not* langfuse.openai: preview calls are not traced.
from openai import OpenAI

from evals_demo.llm import calendar_for_judge
from evals_demo.prefcheck import violations

load_dotenv()
MODEL = os.environ.get("JUDGE_MODEL", "anthropic/claude-haiku-5.5")
# Structured output: reasoning *before* verdict, so the model writes its
# checks out before committing to an answer.
SCHEMA = {
    "type": "object",
    "properties": {"reasoning": {"type": "string"}, "verdict": {"type": "string", "enum": ["pass", "fail"]}},
    "required": ["reasoning", "verdict"],
    "additionalProperties": False,
}


def main():
    """Judge every run in the given JSONL files with one rubric and print agreement."""
    rubric_path, *paths = sys.argv[1:]
    rubric = Path(rubric_path).read_text()
    profile = yaml.safe_load(open("fixtures/profile.yaml"))
    # Rendered the same way as the `plan` generation's metadata in llm.plan,
    # so the preview and the Langfuse evaluator see identical prompts.
    prefs = "\n".join(f"- {p}" for p in profile["preferences"])
    calendar = calendar_for_judge(profile["calendar"])
    runs = [json.loads(line) for p in paths for line in open(p)]
    client = OpenAI(base_url="https://openrouter.ai/api/v1", api_key=os.environ["OPENROUTER_API_KEY"])

    def judge(r):
        """Judge one run's plan; return a row with the verdict and the reference label."""
        # The judge sees the plan *with* its rationale, as the `plan` output in
        # Langfuse does, but without needs_confirmation, which isn't a preference.
        plan = json.dumps({k: r["proposal"][k] for k in ("title", "start", "end", "rationale")}, indent=2)
        # Fill the {{variable}} slots, mirroring the evaluator's variable mapping.
        prompt = rubric.replace("{{preferences}}", prefs).replace("{{calendar}}", calendar).replace("{{request}}", r["request"]).replace("{{plan}}", plan)
        for attempt in range(4):
            try:
                resp = client.chat.completions.create(
                    model=MODEL, temperature=0, messages=[{"role": "user", "content": prompt}],
                    response_format={"type": "json_schema", "json_schema": {"name": "verdict", "strict": True, "schema": SCHEMA}})
                v = json.loads(resp.choices[0].message.content)
                break
            except Exception as e:  # rate limits, malformed output
                if attempt == 3:
                    # Record the failure as its own verdict instead of crashing;
                    # compare_judges.py counts these under "errors".
                    v = {"reasoning": f"ERROR {e}", "verdict": "error"}
                time.sleep(2 ** attempt)  # exponential backoff: 1, 2, 4, 8 s
        ref = violations(r["proposal"], profile["calendar"])
        return {"judge_model": MODEL, "trace_id": r["trace_id"], "case_id": r["case_id"], "prefs": r["prefs"], "proposal": r["proposal"],
                "request": r["request"], "reference": "fail" if ref else "pass", "reference_violations": ref,
                "verdict": v["verdict"], "reasoning": v["reasoning"]}

    # Network-bound, so threads give a near-linear speedup. Six keeps us under
    # typical OpenRouter rate limits.
    with ThreadPoolExecutor(max_workers=6) as ex:
        results = list(ex.map(judge, runs))

    slug = MODEL.split("/")[-1].replace(":", "_")
    out = Path("out") / f"judge-{Path(rubric_path).stem}-{slug}.jsonl"
    with out.open("w") as f:
        for x in results:
            f.write(json.dumps(x) + "\n")
    # Confusion-matrix counts against the reference ("pass" is the positive class):
    #   tp = good plans the judge passed, tn = bad plans the judge failed.
    tp = sum(x["reference"] == "pass" and x["verdict"] == "pass" for x in results)
    tn = sum(x["reference"] == "fail" and x["verdict"] == "fail" for x in results)
    P = sum(x["reference"] == "pass" for x in results)
    N = sum(x["reference"] == "fail" for x in results)
    print(f"{MODEL} · {Path(rubric_path).name} · {len(results)} plans → {out}")
    print(f"agreement {tp + tn}/{len(results)} · passes kept {tp}/{P} · failures caught {tn}/{N}")


if __name__ == "__main__":
    main()
