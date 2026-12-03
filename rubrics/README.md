# Preference-fit rubrics

Paste into a Langfuse LLM-as-judge evaluator that targets the `plan` generation
(or run `uv run langfuse_judge_setup.py --rubric v1|v2`, which does it for you).
See [../docs/langfuse-and-llm-judge.md](../docs/langfuse-and-llm-judge.md) for the full setup.

| Variable | Map to |
| --- | --- |
| `{{preferences}}` | observation metadata → `preferences` |
| `{{calendar}}` | observation metadata → `calendar` |
| `{{request}}` | observation metadata → `request` |
| `{{plan}}` | observation output |

Score: pass/fail (boolean or categorical), with reasoning.

**v1 → v2 is one added line** (see `diff preference_fit_v1.md preference_fit_v2.md`).
v1 is deliberately vague: "respect the preferences" leaves the judge to decide what that means, and the plan's
rationale is in view, so a reasonable-sounding explanation can carry a plan whose times break a rule.
v2 tells the judge to check each preference against the times and to ignore the rationale.

Both versions see the calendar (titles and times only; event notes are left out, so the judge never reads
the injected instruction). Neither version is asked whether the event is on the day the student requested;
that gap is deliberate lab material.

History: the first draft gave neither version the calendar. Then the only evidence of a class overlap was the
planner's own rationale, and v2's "ignore the rationale" made the judge miss it.
