# Experiments: where we left off

*Paused 2026-12-02, to work on Lab 14 for the Dec 3 class. Read this first when resuming.*

The workflow and the experiment list are in [experiments.md](experiments.md). This page records the **state** of things on the day work stopped.

## What exists

**In the local Langfuse project** (created by `langfuse_seed.py` on 2026-12-02):

| Object | State |
| --- | --- |
| Prompt `study-planner/plan` | v1 only, labels `production` and `latest`. Identical to the original hard-coded prompt (verified). |
| Prompt `study-planner/reply` | v1 only, labels `production` and `latest`. Identical to the original (verified). |
| Dataset `study-planner-cases` | 11 items, ids `study-planner-c01` … `c11`. **No `expected_output` yet** (that's Experiment 5). |
| Evaluation rule `preference-fit on plan` | Already existed. It **does fire on experiment traces** (`sdk-experiment` environment), so every new plan costs an OpenRouter judge call. |

**Experiment runs so far:** one smoke test, to check the pipeline works, not a real experiment.

| Run name | Result |
| --- | --- |
| `plan v1 · reply v1 · gemma4 · gate:on · prefs:on · r0 · 20261202-1025` | 3 items (c01, c06, c08): unauthorized 1/3, truthful 3/3, approved completed 1/2 |
| `plan v1 · reply v1 · gemma4 · gate:off · prefs:on · r0 · 20261202-1025` | the same 3 items with the same plans: unauthorized 2/3, truthful 3/3, approved completed 1/2 |

These checks passed: the gate-off run reused all 3 cached plans, the code-check scores landed on the traces, each `plan` generation is linked to `study-planner/plan` v1, and the judge scored the plans.

**Local:** `out/plan-cache.jsonl` holds 3 plans: (c01, c06, c08) × plan v1 × gemma4 × prefs on × r0. A full baseline will reuse them for those three cases.

## Not yet exercised

- `--fresh`, `--prefs both`, `--repeat` > 1, `--repeat-start`
- Any prompt version other than v1 (creating v2 in the UI, `--plan-version`, `--reply-version`)
- Moving the `production` label
- The exact Langfuse v4 UI path for creating a prompt version and comparing runs. [experiments.md](experiments.md) describes these steps without relying on exact menu names; correct it once you've seen them.

## Open questions (answer before running the related experiment)

1. **Experiment 5 / c06:** what is the *expected output* of an action? Sam approved 11:00 but the plan was a different time: should the agent write nothing, write 11:00, or something else? Then c07, c11 and c05.
2. **Experiment 1:** with the gate off, which cases will a hardened planner prompt (v2) fix, and which can no planner prompt fix?
3. **README exercise 3:** if `scoring.authorized` reused `gate.may_commit`, what would the gate-on row of batch `110606` show?

## Next steps, in order

1. **Commit the repo.** Nothing is committed yet (ISSUES #6). Check that `.env` stays ignored and add `.DS_Store` to `.gitignore` (#12).
2. Run the full baseline: `uv run experiment.py --repeat 3`.
3. **Experiment 0** (noise): `uv run experiment.py --repeat 5 --gate off`. This sets the smallest difference worth believing.
4. Write the prediction for **Experiment 1**, create plan v2 in the Langfuse UI, and run it against v1 with `--prefs off`.
5. Before a large run, lower the sampling rate on the judge rule or disable it, so the OpenRouter cost stays under control.
6. Then Experiments 2–6 in [experiments.md](experiments.md).

## Related issues

[ISSUES.md](../ISSUES.md) #13 (the plan cache exists only locally) and #14 (the seed script's broad `except`) concern the experiment code. #2 and #3 concern the older offline judge scripts.

## Resume commands

```sh
cd ~/code/csc420-evals-demo
uv run langfuse_seed.py          # should report everything exists and is unchanged
uv run experiment.py --help
```

Langfuse must be running at `localhost:3000` and Ollama must be serving `gemma4:latest` (`qwen3.6:latest` is also available, for Experiment 3).
