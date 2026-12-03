"""Create the prompts and the dataset that experiment.py uses, in the local Langfuse project.

  uv run langfuse_seed.py            # add whatever is missing; never overwrites
  uv run langfuse_seed.py --update   # also overwrite dataset items from fixtures/cases.yaml

Creates:
  * prompt  study-planner/plan   version 1, label `production` (from evals_demo/prompts.py)
  * prompt  study-planner/reply  version 1, label `production`
  * dataset study-planner-cases  one item per case in fixtures/cases.yaml

After seeding, Langfuse is the source of truth for both. Make new prompt
versions in the UI (Prompts → study-planner/plan → New version) rather than
editing prompts.py, and edit items (for example their expected output) in the
UI too. That's why this script only adds what's missing: rerunning it never
overwrites a prompt or an item edit. Pass --update only to resync the items
from the YAML on purpose.
"""
import argparse
from pathlib import Path

import yaml
from dotenv import load_dotenv

load_dotenv()
from langfuse import get_client  # noqa: E402

from evals_demo import prompts  # noqa: E402

DATASET = "study-planner-cases"
ROOT = Path(__file__).parent


def seed_prompt(lf, name: str, template: list[dict], note: str):
    """Create version 1 of a chat prompt, labelled production, unless the prompt already exists."""
    try:
        existing = lf.get_prompt(name, type="chat", cache_ttl_seconds=0)
        print(f"prompt exists: {name} (production = v{existing.version}); left unchanged")
        return
    except Exception:  # not found (the SDK raises on a 404)
        pass
    p = lf.create_prompt(name=name, type="chat", prompt=template, labels=["production"],
                         tags=["csc420"], commit_message=note)
    print(f"prompt created: {name} v{p.version} (label production)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--update", action="store_true", help="overwrite existing dataset items from cases.yaml")
    args = ap.parse_args()
    lf = get_client()

    seed_prompt(lf, prompts.PLAN_NAME, prompts.PLAN_V1, "v1: the original planner prompt, seeded from evals_demo/prompts.py")
    seed_prompt(lf, prompts.REPLY_NAME, prompts.REPLY_V1, "v1: the original reply prompt, seeded from evals_demo/prompts.py")

    try:
        ds = lf.get_dataset(DATASET)
        existing = {item.id for item in ds.items}
        print(f"dataset exists: {DATASET} ({len(existing)} items)")
    except Exception:
        lf.create_dataset(
            name=DATASET,
            description="CSC-420 Week 14: one item per study-planner case. Input is the request; "
                        "metadata is the scripted user response and fault flags.",
            metadata={"profile": "fixtures/profile.yaml", "cases": "fixtures/cases.yaml"},
        )
        existing = set()
        print(f"dataset created: {DATASET}")

    cases = yaml.safe_load((ROOT / "fixtures/cases.yaml").read_text())["cases"]
    added = updated = 0
    for case in cases:
        # Item ids must be unique across the whole project, hence the prefix.
        item_id = f"study-planner-{case['id']}"
        if item_id in existing and not args.update:
            continue
        lf.create_dataset_item(
            dataset_name=DATASET,
            id=item_id,  # same id → upsert, so --update overwrites instead of duplicating
            input={"request": case["request"]},
            # Everything else that defines the case: how "Sam" answers, and fault flags.
            metadata={k: v for k, v in case.items() if k != "request"},
            # expected_output is left empty on purpose: deciding what it should be
            # for an agent whose output is an *action* is an exercise in docs/experiments.md.
        )
        if item_id in existing:
            updated += 1
        else:
            added += 1
    print(f"dataset items: {added} added, {updated} updated, {len(cases) - added - updated} unchanged")
    lf.flush()


if __name__ == "__main__":
    main()
