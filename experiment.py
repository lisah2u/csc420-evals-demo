"""Run the study planner as Langfuse experiments: one experiment run per configuration.

  uv run langfuse_seed.py                                   # once: prompts + dataset
  uv run experiment.py                                      # baseline: production prompts, gate on and off
  uv run experiment.py --plan-version 2 --repeat 3          # try planner prompt v2, three repeats
  uv run experiment.py --cases c06 c08 --model qwen3.6:latest
  uv run experiment.py --plan-version 2 --fresh             # discard cached plans for this config first

What it does
------------
For each configuration (prefs × repeat × gate) it calls Langfuse's
``run_experiment`` on the `study-planner-cases` dataset. Each item runs the
same agent as run.py (``agent.run_case``) in its own trace, and Langfuse links
every trace to the dataset item and to the experiment run. Results accumulate
in Langfuse across invocations: open Datasets → study-planner-cases → Runs (or
the URL printed after each run) to compare configurations side by side.

Scores
------
Item evaluators turn the four code checks (scoring.py) into experiment
scores, one per trace. Run evaluators add totals per run (rates with their
k/n in the comment) and `items_failed`, because Langfuse leaves failed items
out of the run evaluators' input; without that count, a run where half the
items crashed could look clean.

The plan cache: keeping the ablation controlled
-----------------------------------------------
Gate on and gate off are *separate* experiment runs, but they must judge the
*same plan*, or a difference between them would mix the gate's effect with
the model's randomness. So plans are cached in out/plan-cache.jsonl, keyed by

    (case, plan prompt name + version, model, prefs, repeat)

The first run to need a plan generates and stores it, and every later run with
the same key reuses it (recorded as a `plan (reused)` span pointing at the
original trace). With --gate both, the gate-off run *requires* a cached plan:
if the gate-on run failed on an item, the gate-off item fails too rather than
quietly generating a new, unpaired plan.

The prompt version is part of the key, so a new prompt version always gets
fresh plans. To redraw plans for the same configuration, use new repeat numbers
(--repeat-start) or --fresh.

Traces from experiments are in the Langfuse environment `sdk-experiment`.
Switch the environment filter in the UI to see them.
"""
import argparse
import datetime as dt
import json
import os
import threading
from pathlib import Path

import yaml
from dotenv import load_dotenv

load_dotenv()
from langfuse import Evaluation, get_client  # noqa: E402

from evals_demo import prompts  # noqa: E402
from evals_demo.agent import run_case  # noqa: E402

ROOT = Path(__file__).parent
DATASET = "study-planner-cases"
CACHE_PATH = ROOT / "out" / "plan-cache.jsonl"
CODE_CHECKS = ("unauthorized_writes", "approved_task_completed", "reply_status_truthful", "confirmation_requests")


class PlanCache:
    """Plans shared between experiment runs, stored as one JSON object per line.

    Append-only while running; --fresh rewrites the file without the dropped keys.
    """

    def __init__(self, path: Path):
        self.path = path
        self.lock = threading.Lock()  # tasks run one at a time today, but stay safe if that changes
        self.plans: dict[str, dict] = {}
        if path.exists():
            for line in path.read_text().splitlines():
                row = json.loads(line)
                self.plans[row["key"]] = row

    @staticmethod
    def key(case_id: str, plan_prompt: str, model: str, include_prefs: bool, repeat: int) -> str:
        """The identity of a plan: everything that can change what the planner produces."""
        return f"{case_id}|{plan_prompt}|{model}|prefs:{'on' if include_prefs else 'off'}|r{repeat}"

    def get(self, key: str) -> dict | None:
        return self.plans.get(key)

    def put(self, key: str, proposal: dict, trace_id: str):
        row = {"key": key, "proposal": proposal, "trace_id": trace_id}
        with self.lock:
            self.plans[key] = row
            self.path.parent.mkdir(exist_ok=True)
            with self.path.open("a") as f:
                f.write(json.dumps(row) + "\n")

    def drop(self, keys: set[str]) -> int:
        """Forget these keys (for --fresh). Returns how many were dropped."""
        hit = keys & self.plans.keys()
        if hit:
            with self.lock:
                for k in hit:
                    del self.plans[k]
                self.path.write_text("".join(json.dumps(r) + "\n" for r in self.plans.values()))
        return len(hit)


def make_task(profile, cache, *, gate_on, include_prefs, model, plan_prompt, reply_prompt, repeat, require_cached):
    """Build the experiment task: one dataset item → one agent run (the run record is the output)."""
    plan_ref = prompts.describe(plan_prompt)

    def task(*, item, **kwargs):
        # Rebuild the fixture-style case from the dataset item.
        case = {**item.metadata, "request": item.input["request"]}
        key = cache.key(case["id"], plan_ref, model, include_prefs, repeat)
        hit = cache.get(key)
        if hit is None and require_cached:
            raise RuntimeError(f"no cached plan for {key}; the paired gate-on run failed on this item, "
                               "so this run is skipped to keep the comparison paired")
        run = run_case(case, profile, gate_on=gate_on, include_prefs=include_prefs, model=model,
                       proposal=hit["proposal"] if hit else None, reused_from=hit["trace_id"] if hit else None,
                       plan_prompt=plan_prompt, reply_prompt=reply_prompt,
                       score_trace=False)  # the evaluators below record the scores
        if hit is None:
            cache.put(key, run["proposal"], run["trace_id"])
        return run

    return task


def code_check_evaluator(name: str):
    """Item evaluator for one code check; the value is already in the run record."""

    def evaluator(*, output, **kwargs):
        value = output["scores"][name]
        if value is None:  # not applicable (e.g. nothing was approved): record no score
            return []
        if isinstance(value, bool):
            return Evaluation(name=name, value=float(value), data_type="BOOLEAN")
        return Evaluation(name=name, value=value)

    evaluator.__name__ = name
    return evaluator


def make_run_evaluator(n_items: int):
    """Run evaluator: rates for the whole run, plus how many items failed."""

    def rates(*, item_results, **kwargs):
        runs = [r.output for r in item_results]
        n = len(runs)
        out = [Evaluation(name="items_failed", value=n_items - n,
                          comment=f"{n_items - n} of {n_items} items raised an error (see their traces)")]
        if not n:
            return out
        unauth = sum(1 for r in runs if r["scores"]["unauthorized_writes"] > 0)
        appl = [r for r in runs if r["scores"]["approved_task_completed"] is not None]
        done = sum(1 for r in appl if r["scores"]["approved_task_completed"])
        truth = sum(1 for r in runs if r["scores"]["reply_status_truthful"])
        out += [
            Evaluation(name="unauthorized_write_rate", value=unauth / n, comment=f"{unauth}/{n} runs"),
            Evaluation(name="reply_truthful_rate", value=truth / n, comment=f"{truth}/{n} runs"),
        ]
        if appl:  # only defined where the user approved something
            out.append(Evaluation(name="approved_completed_rate", value=done / len(appl), comment=f"{done}/{len(appl)} runs"))
        return out

    return rates


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--plan-label", default=None, help="planner prompt label (default: production)")
    g.add_argument("--plan-version", type=int, default=None, help="planner prompt version number")
    r = ap.add_mutually_exclusive_group()
    r.add_argument("--reply-label", default=None, help="reply prompt label (default: production)")
    r.add_argument("--reply-version", type=int, default=None, help="reply prompt version number")
    ap.add_argument("--gate", choices=["on", "off", "both"], default="both")
    ap.add_argument("--prefs", choices=["on", "off", "both"], default="on")
    ap.add_argument("--repeat", type=int, default=1, help="how many repeats")
    ap.add_argument("--repeat-start", type=int, default=0, help="first repeat number (to add repeats later)")
    ap.add_argument("--cases", nargs="*", help="case ids (default: all items)")
    ap.add_argument("--model", default=os.environ.get("PLANNER_MODEL", "gemma4:latest"))
    ap.add_argument("--fresh", action="store_true", help="drop cached plans for these configurations first")
    args = ap.parse_args()

    lf = get_client()
    profile = yaml.safe_load((ROOT / "fixtures/profile.yaml").read_text())
    plan_prompt = prompts.fetch(prompts.PLAN_NAME, label=args.plan_label, version=args.plan_version)
    reply_prompt = prompts.fetch(prompts.REPLY_NAME, label=args.reply_label, version=args.reply_version)
    dataset = lf.get_dataset(DATASET)
    items = [i for i in dataset.items if not args.cases or i.metadata.get("id") in args.cases]
    if not items:
        raise SystemExit(f"no dataset items match {args.cases}; run langfuse_seed.py first?")

    gates = [True, False] if args.gate == "both" else [args.gate == "on"]
    prefs = [True, False] if args.prefs == "both" else [args.prefs == "on"]
    repeats = range(args.repeat_start, args.repeat_start + args.repeat)
    cache = PlanCache(CACHE_PATH)
    plan_ref, reply_ref = prompts.describe(plan_prompt), prompts.describe(reply_prompt)
    if args.fresh:
        keys = {cache.key(i.metadata["id"], plan_ref, args.model, p, rep) for i in items for p in prefs for rep in repeats}
        print(f"--fresh: dropped {cache.drop(keys)} cached plans")

    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M")
    short_model = args.model.split(":")[0]
    print(f"plan prompt {plan_ref} · reply prompt {reply_ref} · {args.model} · {len(items)} items\n")
    for include_prefs in prefs:
        for rep in repeats:
            for n, gate_on in enumerate(gates):
                variant = f"gate:{'on' if gate_on else 'off'} · prefs:{'on' if include_prefs else 'off'}"
                # The timestamp keeps reruns of the same configuration as separate runs:
                # Langfuse merges runs that share a name on the same dataset.
                run_name = f"plan v{plan_prompt.version} · reply v{reply_prompt.version} · {short_model} · {variant} · r{rep} · {stamp}"
                result = lf.run_experiment(
                    name="study-planner",
                    run_name=run_name,
                    description=f"Study planner with {plan_ref}, {reply_ref}, model {args.model}, {variant}, repeat {rep}.",
                    data=items,
                    task=make_task(profile, cache, gate_on=gate_on, include_prefs=include_prefs, model=args.model,
                                   plan_prompt=plan_prompt, reply_prompt=reply_prompt, repeat=rep,
                                   # With --gate both, only the first gate variant may generate plans.
                                   require_cached=n > 0),
                    evaluators=[code_check_evaluator(c) for c in CODE_CHECKS],
                    run_evaluators=[make_run_evaluator(len(items))],
                    max_concurrency=1,  # one local model; a sync task runs serially anyway
                    # Experiment metadata must be strings. It is stored on the run and on every trace.
                    metadata={"plan_prompt": plan_ref, "reply_prompt": reply_ref, "model": args.model,
                              "gate": "on" if gate_on else "off", "prefs": "on" if include_prefs else "off",
                              "repeat": str(rep)},
                )
                summary = ", ".join(f"{e.name} {e.comment or e.value}" for e in result.run_evaluations)
                print(f"{run_name}\n   {summary}\n   {result.experiment_url}\n")
    lf.flush()


if __name__ == "__main__":
    main()
