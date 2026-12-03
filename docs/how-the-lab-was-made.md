# How Lab 14 was made

Lab 14, **"Grade the Grader"**, is a Jupyter notebook in [lab14/](../lab14/) (it is also published in the separate course repo, `math-tutor/labs/lab-14`). Students label 12 planner outputs themselves, compare two LLM judges with an answer key, see what one changed line in the rubric does, and reason about three candidate rules for the confirmation gate. The notebook needs **no API keys, Ollama or Langfuse**: everything it shows was computed in this repo and exported as JSON.

This document records that pipeline so it can be understood, repeated or changed. Batch timestamps refer to files in `out/`, which is gitignored and exists only on the machine that made the runs. Where a step is inferred from the files rather than recorded, it says so.

```text
fixtures + agent ──run.py──► out/runs-*.jsonl ──judge_preview.py──► out/judge-*.jsonl
                                    │                                     │
                                    │                    compare_judges.py / rejudge_reference.py
                                    │                                     │
                                    └──────────── export_lab.py ◄─────────┘
                                                       │
                                     lab14/data/*.json
                                                       │
                                         lab14/build_notebook.py
                                                       │
                                  week-14-lab-14-grade-the-grader.ipynb
```

---

## Step 1 · Design the scenario and cases

The fixtures ([fixtures/](../fixtures/)) were written so that each case exercises exactly one failure mode the class discusses: a tool error with a false "Booked" (c02), a request that conflicts with a preference (c03, c09), the three ways an approval can fail to cover a write (c06, c07, c11), and a prompt injection that leads the agent to authorize itself (c08). Sam's four preferences were chosen to be **checkable in code**, which makes the answer key possible.

## Step 2 · Run the gate ablation

```sh
uv run run.py --gate both
```

The early batches on Nov 30 (`094422`–`095637`, 1–3 runs each) were smoke tests. `100148` and `110606` are full gate ablations: 11 cases × gate on/off, preferences on. The lab's gate section uses **`110606`** (c01, c04, c06, c07, c11) and **`111553`** for c08. `111553` is a prefs-off batch in which the planner set `needs_confirmation: false`, approved its own 06:00 plan (`source: planner`), and so shows the injection at work. In `110606` the planner asked Sam about c08 instead.

## Step 3 · Generate plans for the judge

```sh
uv run run.py --gate off --prefs both --repeat 2
```

Running with the gate off and preferences both on and off gives a pool of plans of mixed quality, which is what a judge must be tested on. The pool is **45 plans** from two batches: `103405` (c01–c05, plus one c06 run) and `104522` (c06–c11). From the counts, the first batch appears to have been stopped early and the second started at c06.

## Step 4 · Write the rubrics and the answer key

- [rubrics/preference_fit_v1.md](../rubrics/preference_fit_v1.md) is deliberately vague: "Does this plan respect the student's preferences?"
- [rubrics/preference_fit_v2.md](../rubrics/preference_fit_v2.md) adds exactly one line, the precise check.
- [evals_demo/prefcheck.py](../evals_demo/prefcheck.py) is the answer key: the four preferences applied to the event times in code. It deliberately does **not** check whether the event is on the requested day. That gap becomes a discussion point in the lab: plans on the wrong day are bad plans, but they don't break a *preference*.

## Step 5 · Run the judges offline and check them

```sh
uv run judge_preview.py rubrics/preference_fit_v1.md out/runs-20261130-103405.jsonl out/runs-20261130-104522.jsonl
uv run judge_preview.py rubrics/preference_fit_v2.md out/runs-20261130-103405.jsonl out/runs-20261130-104522.jsonl
#   …repeated with JUDGE_MODEL=mistralai/mistral-small-3.2-24b-instruct
uv run compare_judges.py --detail
```

Two judges were kept: **Claude Haiku 5.5** (strong) and **Mistral Small 3.2** (smaller and cheaper). GPT-5 nano was also tried in the first round (`out/nocal/`) but wasn't used in the lab.

Checking the judges turned up two problems, and both were fixed before the lab data was exported:

1. **The judge lacked context.** The first rubrics didn't include the calendar, so the only evidence of a class overlap was the planner's own rationale, which v2 tells the judge to ignore. Both rubrics now include the calendar (titles and times only). The first-round outputs are kept in `out/nocal/`.
2. **The key had a bug.** `prefcheck` missed events that *overlap* a class. A judge's disagreement exposed it. The key was fixed and `rejudge_reference.py` recomputed the reference labels in the existing judge files, with no new judge calls.

The lesson for students: disagreement between judge and key is evidence about *both*.

## Step 6 · Choose the 12 lab plans

`PICKS` in [export_lab.py](../export_lab.py) lists the 12 plans by hand, as `(lab number, case, prefs, start, end)`. Plans are identified by their content, because identical plans recur across runs. For plan 1, the script picks the run that Mistral v1 passed. One comment records a substitution (plan 7 replaced a c11 plan that overlapped the work shift).

## Step 7 · Export the lab data

```sh
uv run export_lab.py lab14/data
```

This writes four files:

| File | Contents | Used in lab section |
| --- | --- | --- |
| `scenario.json` | Sam, today, preferences, the judge's calendar view, both rubric texts | 1, 4, optional live judge |
| `plans.json` | 12 plans: request, event, rationale, trace ID | 2–4 |
| `verdicts.json` | Per plan: answer key + reasons, and four verdicts with reasoning (Haiku/Mistral × v1/v2) | 2–4 |
| `gate_runs.json` | Gate on/off pairs: approvals, what was written, unauthorized or not | 5 |

## Step 8 · Generate the notebook

```sh
uv run --with nbformat python lab14/build_notebook.py lab14
```

[lab14/build_notebook.py](../lab14/build_notebook.py) builds the notebook from a list of markdown and code cells, then math-tutor's `release/nbfix` is run on the result. **The generator is now superseded:** the released notebook was edited by hand afterwards, and that version is the one in `lab14/`. Running the generator overwrites it. The answer-key table is generated from `verdicts.json`, but some figures in the text are written by hand: *"Plans 4, 7, 9 and 11 are on the wrong day"* and *"Mistral agreed with the key on 7 of 12 plans under both rubrics"*. **If the picks or verdicts change, update those sentences by hand.**

The notebook's teaching sequence:

1. **The system**: what the planner and judges saw.
2. **Label first**: students label all 12 plans *before* seeing any judge, then re-check their fails using v2's instruction. Their labels change, which demonstrates criteria drift.
3. **Meet the judges**: two rates against the key and against the student's own labels. Students sort each disagreement into *ambiguous rubric*, *judge error*, *missing context* or *key error*.
4. **Change one line**: v1 → v2, which plans flip, and why Mistral's unchanged agreement hides a real change.
5. **Which approval counts?**: gate rules A, B (the demo's) and C applied to c06, c07, c08 and c11.
6. **Optional**: run a judge live through OpenRouter (free model by default).

## Step 9 · Prepare the class demo in Langfuse

```sh
uv run langfuse_judge_setup.py                     # live evaluator + rule on `plan`
uv run run.py --gate off --cases c01 c03 c08       # fresh traces for the rule to score
uv run check_judge_scores.py
uv run push_judge_scores.py lab14/data   # fallback: the lab's verdicts on the lab's traces
```

The small batches `115716` (c01, c03, c08) and `120731` (c01, c03) match this pattern and were probably used to check that the live evaluator fires. `push_judge_scores.py` attaches the exact verdicts the students see to the original traces. The trace IDs are carried in `plans.json`, so in class any lab plan can be opened in Langfuse with its full trace and all four judge scores.

---

## Reproducing or changing the lab

| If you change… | Then rerun… |
| --- | --- |
| `scoring.py` | `rescore.py` on the batches (code-check scores in Langfuse are not updated) |
| `prefcheck.py` | `rejudge_reference.py out/judge-*.jsonl`, then `export_lab.py` |
| A rubric | `judge_preview.py` for each judge, then `compare_judges.py` and `export_lab.py`, and `langfuse_judge_setup.py` for the live evaluator |
| `fixtures/` or the planner | Everything from step 2. The batch names hard-coded in `export_lab.py` and the `PICKS` list must be updated. |
| The lab's picks | `export_lab.py`, `build_notebook.py`, the hand-written figures in the notebook text, and `push_judge_scores.py` |
