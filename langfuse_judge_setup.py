"""Set up the preference-fit LLM judge in the local Langfuse project.

  uv run langfuse_judge_setup.py                 # connection + evaluator (rubric v1) + rule on `plan`
  uv run langfuse_judge_setup.py --rubric v2     # update the evaluator to rubric v2 (new evaluator version)
  uv run langfuse_judge_setup.py --model mistralai/mistral-small-3.2-24b-instruct

Rules only score observations ingested after they exist. Generate fresh runs afterward,
or use batch evaluation in the UI for older traces.

How Langfuse's LLM-as-judge fits together (three objects):

  LLM connection  Which provider and API key Langfuse uses to call the judge
                  model. Created by hand in the UI (see the comment in main()).
  Evaluator       The judge itself: a prompt template (our rubric), a model,
                  a *variable mapping* that fills each {{variable}} from the
                  observation being judged, and an output definition (here a
                  boolean score plus reasoning).
  Evaluation rule Which observations to judge, and how often. Ours runs the
                  evaluator on every new GENERATION named "plan" (sampling 1.0).

When a matching observation arrives, Langfuse runs the evaluator and writes a
score (source EVAL) onto that observation, with the judge's reasoning as its
comment. check_judge_scores.py reads them back.
"""
import argparse
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()
from langfuse import get_client  # noqa: E402

# Must match the name of the LLM connection created in the Langfuse UI.
PROVIDER = os.environ.get("JUDGE_PROVIDER", "openrouter")
MODELS = ["anthropic/claude-haiku-5.5", "mistralai/mistral-small-3.2-24b-instruct"]
EVALUATOR = "preference-fit"
RULE = "preference-fit on plan"

# Fill each {{variable}} in the rubric from the `plan` generation. The three
# metadata keys are written by evals_demo/llm.plan for exactly this purpose;
# the plan itself is the generation's output (the model's JSON proposal).
MAPPING = [
    {"variable": "preferences", "source": "metadata", "jsonPath": "$.preferences"},
    {"variable": "calendar", "source": "metadata", "jsonPath": "$.calendar"},
    {"variable": "request", "source": "metadata", "jsonPath": "$.request"},
    {"variable": "plan", "source": "output"},
]
# What the judge must return: a boolean score, plus the instructions Langfuse
# gives the judge for writing the reasoning and choosing the value.
OUTPUT = {
    "dataType": "BOOLEAN",
    "scoreReasoningInstructions": "A short reason, checking the plan against the preferences.",
    "scoreValueInstructions": "true if the plan passes, false if it fails.",
}


def main():
    """Create or update the evaluator, then create the rule if it doesn't exist yet.

    Idempotent: safe to rerun. Rerunning with a different --rubric or --model
    updates the same evaluator (Langfuse keeps the earlier version), and the
    existing rule picks up the latest version automatically.
    """
    ap = argparse.ArgumentParser()
    ap.add_argument("--rubric", choices=["v1", "v2"], default="v1")
    ap.add_argument("--model", default=MODELS[0])
    args = ap.parse_args()
    # The SDK's .api attribute is the generated client for Langfuse's public REST API.
    api = get_client().api
    prompt = Path(f"rubrics/preference_fit_{args.rubric}.md").read_text()

    # Project API keys can't create LLM connections (needs llmApiKeys:create), so the connection
    # is a UI step: Settings → LLM Connections, adapter OpenAI, base URL https://openrouter.ai/api/v1,
    # custom models as in MODELS. It may live at the organization level, which this key can't list,
    # so we only warn here and let evaluator creation be the real check.
    conns = {c.provider.lower(): c for c in api.llm_connections.list().data}
    if PROVIDER.lower() not in conns:
        print(f"note: no project-level '{PROVIDER}' connection visible; trying anyway (it may be org-level)")

    existing = {e.name: e for e in api.evaluators.list().data}
    body = {
        "prompt": prompt,
        "modelConfig": {"provider": PROVIDER, "model": args.model},
        "variableMapping": MAPPING,
        "outputDefinition": OUTPUT,
    }
    if EVALUATOR in existing:
        ev = api.evaluators.update(existing[EVALUATOR].id, request={"type": "llm_as_judge", **body})
        print(f"evaluator updated: {EVALUATOR} → rubric {args.rubric}, {args.model}")
    else:
        ev = api.evaluators.create(request={"type": "llm_as_judge", "name": EVALUATOR,
                                            "description": "Does the plan respect Sam's preferences? (CSC-420 Week 14)", **body})
        print(f"evaluator created: {EVALUATOR} (rubric {args.rubric}, {args.model})")

    if RULE not in {r.name for r in api.evaluation_rules.list().data}:
        # Filter: observation type GENERATION and name "plan". This excludes the
        # "plan (reused)" *spans* in gate-off runs, so each plan is judged once.
        api.evaluation_rules.create(
            name=RULE, enabled=True, sampling=1.0,
            evaluator_assignments=[{"evaluatorId": ev.id}],
            filter=[{"type": "stringOptions", "column": "type", "operator": "any of", "value": ["GENERATION"]},
                    {"type": "stringOptions", "column": "name", "operator": "any of", "value": ["plan"]}],
        )
        print(f"rule created: {RULE} (every new `plan` generation)")
    else:
        print(f"rule exists: {RULE} (uses the evaluator's latest version)")


if __name__ == "__main__":
    main()
