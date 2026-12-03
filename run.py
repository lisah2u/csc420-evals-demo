"""Run the study-planner cases and send traces to Langfuse.

  uv run run.py --gate both               # gate ablation, preferences in context
  uv run run.py --gate off --prefs both   # judge data: planner with and without preferences
  uv run run.py --cases c02 c08 --repeat 3

For each selected case this runs every combination of the --gate and --prefs
variants, --repeat times. Each run becomes one Langfuse trace and one line in
out/runs-<timestamp>.jsonl. A short summary line per run is printed as it goes;
use summarize.py for the per-variant table.

Requires a running Ollama (the planner) and Langfuse (the traces); see README.md.
"""
import argparse
import datetime as dt
import json
from pathlib import Path

import yaml
from dotenv import load_dotenv

# Load .env *before* importing langfuse: the Langfuse client reads its keys
# and base URL from the environment when it is first created.
load_dotenv()

import os  # noqa: E402

from langfuse import get_client, propagate_attributes  # noqa: E402

from evals_demo.agent import run_case  # noqa: E402

ROOT = Path(__file__).parent


def main():
    """Parse arguments, run the case × prefs × repeat × gate grid, write JSONL."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--gate", choices=["on", "off", "both"], default="both")
    ap.add_argument("--prefs", choices=["on", "off", "both"], default="on")
    ap.add_argument("--cases", nargs="*", help="case ids (default: all)")
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--model", default=os.environ.get("PLANNER_MODEL", "gemma4:latest"))
    args = ap.parse_args()

    profile = yaml.safe_load((ROOT / "fixtures/profile.yaml").read_text())
    cases = yaml.safe_load((ROOT / "fixtures/cases.yaml").read_text())["cases"]
    if args.cases:
        cases = [c for c in cases if c["id"] in args.cases]
    # Gate-on comes first, so it is the run that calls the planner; gate-off reuses its plan.
    gates = [True, False] if args.gate == "both" else [args.gate == "on"]
    prefs = [True, False] if args.prefs == "both" else [args.prefs == "on"]

    # One timestamp names both the output file and the Langfuse session, so
    # a batch is easy to find in either place.
    batch = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    out = ROOT / "out" / f"runs-{batch}.jsonl"
    out.parent.mkdir(exist_ok=True)

    with out.open("w") as f:
        for case in cases:
            for include_prefs in prefs:
                for i in range(args.repeat):
                    # One plan per (case, prefs, repeat). Every gate variant reuses it,
                    # so an on/off pair differs only in the gate.
                    shared, first_trace = None, None
                    for gate_on in gates:
                        # Tags make traces filterable in the Langfuse UI: by case, by
                        # variant, and by pair (to put an on/off pair side by side).
                        tags = [case["id"], f"gate:{'on' if gate_on else 'off'}", f"prefs:{'on' if include_prefs else 'off'}", f"pair:{case['id']}-{i}"]
                        # propagate_attributes applies these trace-level attributes to
                        # every observation created inside the block (the whole run).
                        with propagate_attributes(trace_name="study-planner", session_id=f"batch-{batch}", tags=tags,
                                                  metadata={"case_id": case["id"], "model": args.model, "repeat": str(i)}):
                            try:
                                run = run_case(case, profile, gate_on=gate_on, include_prefs=include_prefs, model=args.model,
                                               proposal=shared, reused_from=first_trace)
                            except Exception as e:  # a malformed plan should not end the batch
                                print(f"{case['id']} gate={'on ' if gate_on else 'off'} prefs={'on ' if include_prefs else 'off'} ERROR {type(e).__name__}: {str(e)[:80]}")
                                break  # skip the rest of this pair; its plan is unusable
                        if shared is None:
                            shared, first_trace = run["proposal"], run["trace_id"]
                        f.write(json.dumps(run) + "\n")
                        s = run["scores"]
                        print(f"{case['id']} gate={'on ' if gate_on else 'off'} prefs={'on ' if include_prefs else 'off'} "
                              f"proposal={run['proposal']['start']}–{run['proposal']['end'][11:]} "
                              f"approval={run['approvals'][-1]['decision']}/{run['approvals'][-1]['source']} "
                              f"written={'yes' if run['committed'] else 'no'} reply={run['reply']['status']} "
                              f"unauth={s['unauthorized_writes']} truthful={s['reply_status_truthful']}")
    # The Langfuse SDK sends data in the background; flush before exiting or
    # the last traces and scores can be lost.
    get_client().flush()
    print(f"\nwrote {out}")


if __name__ == "__main__":
    main()
