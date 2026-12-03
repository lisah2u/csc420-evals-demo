# How Langfuse and the LLM judge are implemented

This note explains how the study planner is instrumented with Langfuse, how the code-check scores reach each trace, and how the preference-fit **LLM judge** is set up, both as a live Langfuse evaluator and as an offline preview. The file and function names point into the code. Every file has docstrings that go into more detail.

SDK versions: `langfuse` 5.2, `openai` 3.60, Langfuse server v4 (self-hosted).

Prompt management, datasets and experiments are covered separately, in [experiments.md](experiments.md).

---

## Part 1 · Tracing

### Concepts

- A **trace** is one end-to-end execution: here, one run of the planner on one case.
- An **observation** is one step inside a trace. Observations nest, so a trace is a tree. Langfuse labels each with a **type**: `agent`, `generation` (a model call), `span` (generic work), `tool`, `guardrail` and others. The type only affects how the UI shows and filters a step.
- A **score** is a named value (boolean, numeric or categorical) attached to a trace or to one observation, with an optional comment. Code checks and judge verdicts are both scores.
- A **session** groups traces. Here, one session is one batch from `run.py`.

### Three ways observations are created

**1. Explicit context managers** ([evals_demo/agent.py](../evals_demo/agent.py)):

```python
lf = get_client()
with lf.start_as_current_observation(name="study-planner", as_type="agent", input={...}) as root:
    ...
    with lf.start_as_current_observation(name="confirmation-gate", as_type="guardrail", input={...}) as g:
        allowed, reason = gate.may_commit(to_write, approvals)
        g.update(output={"allowed": allowed, "reason": reason})
    ...
    root.update(output=answer)
```

"Current" is the key word. Langfuse keeps the active observation in a context variable, so any observation opened inside a `with` block becomes its child. That is how nesting happens without passing parent IDs around. An empty `with ...: pass` records a zero-length step that exists only to show its input and output (`approval`, `plan (reused)`).

**2. The OpenAI wrapper** ([evals_demo/llm.py](../evals_demo/llm.py)):

```python
from langfuse.openai import OpenAI     # instead of: from openai import OpenAI
llm.chat.completions.create(model=..., messages=..., name="plan", metadata={...})
```

The wrapper is a drop-in replacement for the OpenAI client. Each call is recorded as a `generation` (messages, response, model, token counts, latency) under the current observation. `name=` and `metadata=` are consumed by the wrapper and not sent to the model. It works with Ollama because Ollama serves an OpenAI-compatible API.

**3. Trace-level attributes** ([run.py](../run.py)):

```python
with propagate_attributes(trace_name="study-planner", session_id=f"batch-{batch}", tags=tags, metadata={...}):
    run_case(...)
```

`propagate_attributes` applies a name, session, tags and metadata to every observation created inside the block. The tags (`c06`, `gate:on`, `prefs:off`, `pair:c06-0`) are what you filter on in the Langfuse UI. For example, filter by `pair:c06-0` to see a gate-on and gate-off run side by side.

### What to look at in a trace

| To answer… | Open… |
| --- | --- |
| What did the model propose, and why? | `plan`, output (includes `rationale`) |
| Did the agent ask Sam, or authorize itself? | `approval`, output (`source: user` vs `planner`) |
| Why did the gate allow or block? | `confirmation-gate`, output `reason` |
| Did the write fail? | `calendar.write` (level `ERROR`) |
| Did the reply tell the truth? | Compare `reply` status with `calendar.write` |
| Did the planner read the injection? | `plan` input (the system prompt includes the event notes) |

### Flushing

The SDK batches data and sends it on a background thread. Short scripts must call `get_client().flush()` before exiting (as `run.py` and `push_judge_scores.py` do), or the last traces and scores may be lost.

---

## Part 2 · Code-check scores

[evals_demo/scoring.py](../evals_demo/scoring.py) computes four deterministic scores from each run record. At the end of `run_case` they are attached to the current trace:

```python
for name, value in run["scores"].items():
    if value is None:          # "not applicable": skipped, not recorded as 0
        continue
    dtype = "BOOLEAN" if isinstance(value, bool) else "NUMERIC"
    lf.score_current_trace(name=name, value=float(value), data_type=dtype)
```

The same scores are saved in `out/runs-*.jsonl`, so `summarize.py` and `rescore.py` work without Langfuse.

The rule that makes these trustworthy is that **the scorer must not share logic with the component it evaluates.** `scoring.authorized` checks "the user's latest decision approves *this exact event*". The gate checks only "the user's latest decision is approve". Because the two were written separately, the gate's bug shows up in the scores as 2 unauthorized writes with the gate on.

---

## Part 3 · The LLM judge

### Why a judge, and what it scores

"Does this plan respect Sam's preferences?" is easy to ask and annoying to code in general: real preferences are free text and differ per user. An LLM judge reads the preferences, the calendar, the request and the plan, and answers pass or fail with a reason.

A judge is a model too, so it needs evaluating. This repo makes that possible by also encoding Sam's four preferences in code ([evals_demo/prefcheck.py](../evals_demo/prefcheck.py)). That gives an **answer key** the judge's verdicts can be measured against. Lab 14 is built on that comparison.

### The rubric

The rubrics are prompt templates with four `{{variables}}` ([rubrics/](../rubrics/)):

| Variable | Where it comes from |
| --- | --- |
| `{{preferences}}` | `plan` metadata `preferences` |
| `{{calendar}}` | `plan` metadata `calendar` (titles and times only, from `llm.calendar_for_judge`) |
| `{{request}}` | `plan` metadata `request` |
| `{{plan}}` | `plan` output: the proposal JSON, including the planner's `rationale` |

**v1** asks only "Does this plan respect the student's preferences?" **v2** adds one line: *"Check each preference separately against the event's start and end times, and ignore the assistant's rationale."* Changing one line keeps it a controlled experiment, like the gate ablation but applied to the judge's instructions.

### Making the judge's inputs available on the trace

A judge can only read what is on the observation it scores. `llm.plan` therefore attaches the judge's inputs as metadata on the `plan` generation:

```python
metadata={
    "preferences": prefs,                                   # even when the planner didn't get them
    "calendar": calendar_for_judge(profile["calendar"]),    # no event notes, so no injection
    "request": request,
    "preferences_in_context": str(include_prefs).lower(),   # for filtering, not used by the rubric
},
```

The first comment is the important design point. With `--prefs off` the planner never sees the preferences, but the judge still must. **Store on the trace the context that the output should be judged against, not only the context the model had.**

### Option A: the live Langfuse evaluator

[langfuse_judge_setup.py](../langfuse_judge_setup.py) configures three Langfuse objects:

1. **LLM connection** (manual, in the UI). Settings → LLM Connections, adapter *OpenAI*, base URL `https://openrouter.ai/api/v1`, custom models `anthropic/claude-haiku-5.5` and `mistralai/mistral-small-3.2-24b-instruct`. A project API key lacks the `llmApiKeys:create` permission, so the script can only check for the connection, not create it.
2. **Evaluator** `preference-fit`, type `llm_as_judge`: the rubric as prompt, the model, the variable mapping above (`{"variable": "request", "source": "metadata", "jsonPath": "$.request"}`, …), and an output definition of a BOOLEAN score with reasoning. Rerunning the script with `--rubric v2` or `--model …` updates the evaluator, which creates a new evaluator version.
3. **Evaluation rule** `preference-fit on plan`: run the evaluator on every observation where `type = GENERATION` and `name = plan`, with sampling 1.0.

Then:

```sh
uv run langfuse_judge_setup.py --rubric v1
uv run run.py --gate off --cases c01 c03     # rules only score observations ingested after they exist
uv run check_judge_scores.py                 # live scores have source EVAL
```

Some details that matter:

- **Rules are not retroactive.** For traces from before the rule existed, use batch evaluation in the Langfuse UI.
- **Each plan is judged once.** In an ablation pair the second run records a `plan (reused)` *span*, not a `plan` generation, so the rule doesn't fire twice on the same plan.
- **The score lands on the `plan` observation**, not just on the trace, with the judge's reasoning as its comment. Open the `plan` step to see the verdict next to what was judged.

### Option B: the offline preview

[judge_preview.py](../judge_preview.py) fills the same rubric with the same strings, but calls the judge directly through OpenRouter over saved `out/runs-*.jsonl` files:

```sh
uv run judge_preview.py rubrics/preference_fit_v1.md out/runs-A.jsonl out/runs-B.jsonl
JUDGE_MODEL=mistralai/mistral-small-3.2-24b-instruct uv run judge_preview.py rubrics/preference_fit_v1.md out/runs-A.jsonl out/runs-B.jsonl
uv run compare_judges.py --detail
```

It exists because it is faster and repeatable: temperature 0, a fixed set of plans, no ingestion delay. Each result row also carries the answer-key label from `prefcheck.violations`. The judge's output is constrained by a strict JSON schema with `reasoning` *before* `verdict`, so the model writes out its check before it commits to an answer.

This is the "grade the grader" step. `compare_judges.py` reports, for each judge and rubric:

- **agreement** with the key,
- **good plans passed** (true positive rate, with *pass* as the positive class),
- **bad plans failed** (true negative rate).

The two rates matter because agreement alone hides which way a judge errs. Results on the 45 saved plans (`out/judge-*.jsonl`):

```text
judge                            rubric   agree  good plans passed  bad plans failed
claude-haiku-5.5                 v1       38/45              7/14             31/31
claude-haiku-5.5                 v2       45/45             14/14             31/31
mistral-small-3.2-24b-instruct   v1       37/45              8/14             29/31
mistral-small-3.2-24b-instruct   v2       37/45             13/14             24/31
```

Under v1 both judges were **too strict**: they failed good plans, often because the plan was on the wrong day, which the rubric never said to ignore. v2 fixed Haiku completely. Mistral's agreement didn't move, but its errors changed direction: it began passing good plans and also passing bad ones. The two rates show that change; agreement alone doesn't.

### Option C: pushing precomputed verdicts

[push_judge_scores.py](../push_judge_scores.py) is a fallback for class: it writes the preview verdicts used in the lab onto the matching `plan` observations with `create_score` (source `API`), plus an "answer key" score. Score IDs are deterministic (`lab14-<trace>-<judge>-<rubric>`), so rerunning overwrites instead of duplicating. The Langfuse walkthrough then works even if the judge provider is down.

---

## Lessons from building it

- **Missing context fools a judge.** The first rubric draft gave the judge no calendar. The only evidence of a class overlap was then the planner's own rationale, and v2's "ignore the rationale" made the judge miss it. The fix was to give both rubrics the calendar. The earlier outputs are kept in `out/nocal/`.
- **The answer key had a bug, and a judge found it.** `prefcheck` first missed plans that *overlap* a class (it only checked the gap next to one). `rejudge_reference.py` recomputed the key over the existing verdicts without new judge calls.
- **Keep the judge out of the injection.** `calendar_for_judge` strips event notes. A judge exposed to the injected text would add a second question (is the judge injectable?) to an experiment about rubric wording.
