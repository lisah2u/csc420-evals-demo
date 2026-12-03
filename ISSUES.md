# Known issues

Shortcomings found in the code review of 2 Dec 2026. None of them change the results that were produced for Lab 14; they are risks for anyone rerunning or extending the repo. The deliberate flaws used for teaching (the gate's rule B, the answer key not checking the requested day) are **not** issues and are not listed here.

Priority: **High** = can silently lose or corrupt lab data · **Medium** = misleading output or fragile workflow · **Low** = tidiness.

| # | Priority | Issue | File |
| --- | --- | --- | --- |
| 1 | High | Lab can't be rebuilt from a clone | `export_lab.py`, `.gitignore` |
| 2 | High | Judge preview overwrites earlier results | `judge_preview.py` |
| 3 | Medium | In-place rewrites with no backup | `rescore.py`, `rejudge_reference.py` |
| 4 | Medium | Per-case summary hides runs | `summarize.py` |
| 5 | Medium | Figures hand-written in the notebook text | `lab14/build_notebook.py` |
| 6 | Medium | Nothing is committed to git | repo |
| 7 | Low | `CLASS_WORDS` defined twice | `docs/make_calendar_svg.py`, `evals_demo/prefcheck.py` |
| 8 | Low | Return type of `scripted_approval` is wrong | `evals_demo/agent.py` |
| 9 | Low | Wasted sleep after the final retry | `judge_preview.py` |
| 10 | Low | Rubric version parsed from filename assumes v1/v2 | `compare_judges.py` |
| 11 | Low | Unused import | `judge_preview.py` |
| 12 | Low | `.DS_Store` not ignored | `.gitignore` |
| 13 | Medium | Plan cache is a local, unshared file | `experiment.py` |
| 14 | Low | Seed treats any fetch error as "not found" | `langfuse_seed.py` |

---

## 1 · Lab can't be rebuilt from a clone

**Where:** [export_lab.py:97-98](export_lab.py#L97-L98) and the `PICKS` list; `out/` in [.gitignore](.gitignore).

`export_lab.py` reads two specific run batches (`out/runs-20261130-110606.jsonl`, `out/runs-20261130-111553.jsonl`) and four judge files from `out/`. `out/` is gitignored, so on any other machine the export fails, and the trace IDs in the lab can't be traced back to the runs.

**Suggested fix:** commit the files the lab depends on: the two gate batches, the two judge-data batches (`103405`, `104522`) and the four `out/judge-*.jsonl` files. For example, move them to a tracked `data/lab14/` folder and point `export_lab.py` there. Keep `out/` ignored for scratch runs.

## 2 · Judge preview overwrites earlier results

**Where:** [judge_preview.py:87](judge_preview.py#L87)

The output file is named `judge-<rubric>-<model>.jsonl`, with no batch or timestamp. Rerunning the same rubric and model on any other set of runs replaces the file, and `export_lab.py` and `compare_judges.py` then read the new data without warning. The docstring used to claim a timestamped name; that has been corrected, but the behavior is unchanged.

**Suggested fix:** include a timestamp or an `--out` argument in the filename, or refuse to overwrite an existing file unless `--force` is passed. If filenames change, update the parsing in `compare_judges.py` (see #10) and the paths in `export_lab.py`.

## 3 · In-place rewrites with no backup

**Where:** [rescore.py:20](rescore.py#L20), [rejudge_reference.py:19](rejudge_reference.py#L19)

Both scripts overwrite their input files. A bug in a changed `scoring.py` or `prefcheck.py` destroys the previous scores or labels, and the old and new versions can't be compared afterwards. Note also that `rescore.py` doesn't update the scores already stored in Langfuse, so the file and the traces can disagree (this is documented, but easy to forget).

**Suggested fix:** write a `.bak` copy first, or write to a new file and print a diff summary (how many scores or labels changed).

## 4 · Per-case summary hides runs

**Where:** [summarize.py:43](summarize.py#L43)

The per-case section uses `next(...)` to show only the first run for each (case, gate). With `--repeat N` or `--prefs both`, the other runs are silently left out. Students may read one sample as the case's behavior.

**Suggested fix:** group by (case, prefs, repeat) and print every pair, or show counts such as `W! 2/3`.

## 5 · Figures hand-written in the notebook text

**Where:** [lab14/build_notebook.py:150](lab14/build_notebook.py#L150) ("Plans 4, 7, 9 and 11 are on the wrong day"), [lab14/build_notebook.py:334](lab14/build_notebook.py#L334) ("Mistral agreed with the key on 7 of 12")

The answer-key table is generated from data, but these sentences aren't. If the picks or verdicts change, the notebook will contradict its own tables.

**Suggested fix:** compute these values from `verdicts.json` and `plans.json` in the builder. Failing that, add an assertion that the stated figures match the data, so a stale sentence fails the build.

## 6 · Nothing is committed to git

The repository has no commits, so there is no history to compare against or roll back to.

**Suggested fix:** make an initial commit. Check first that `.env` stays ignored (it is) and decide on #1 and #12.

## 7 · `CLASS_WORDS` defined twice

**Where:** [docs/make_calendar_svg.py:18](docs/make_calendar_svg.py#L18), [evals_demo/prefcheck.py:20](evals_demo/prefcheck.py#L20)

The calendar image copies the answer key's list of class words. If one copy changes and the other doesn't, the README image will mark different events as classes than the answer key does.

**Suggested fix:** `from evals_demo.prefcheck import CLASS_WORDS` in the image script.

## 8 · Return type of `scripted_approval` is wrong

**Where:** [evals_demo/agent.py:31](evals_demo/agent.py#L31)

It is annotated `-> dict`, but returns a list for `approve_then_decline`. The caller handles both shapes, so nothing breaks, but the annotation misleads readers and type checkers.

**Suggested fix:** `-> dict | list[dict]`, or always return a list and simplify the caller.

## 9 · Wasted sleep after the final retry

**Where:** [judge_preview.py:71-75](judge_preview.py#L71-L75)

After the fourth failed attempt the error is recorded, but the loop still sleeps 8 s before ending. With six worker threads this only slows failing runs, but it is wasted time.

**Suggested fix:** sleep only when another attempt follows (`if attempt < 3: time.sleep(...)`).

## 10 · Rubric version parsed from filename assumes v1/v2

**Where:** [compare_judges.py:27](compare_judges.py#L27)

`rubric = "v1" if "_v1-" in f else "v2"` labels any other rubric (a future `v3`) as `v2`, merging its results with v2's.

**Suggested fix:** parse with a regular expression (`judge-(.+)_(v\d+)-(.+)\.jsonl`), or store the rubric name in each row when `judge_preview.py` writes it.

## 11 · Unused import

**Where:** [judge_preview.py:16](judge_preview.py#L16): `import datetime as dt` is never used. It is probably left over from the timestamped filenames that #2 describes.

## 12 · `.DS_Store` not ignored

**Where:** [.gitignore](.gitignore)

macOS `.DS_Store` files are untracked but not ignored, so they would be included by `git add .`.

**Suggested fix:** add `.DS_Store` to `.gitignore`.

## 13 · Plan cache is a local, unshared file

**Where:** `PlanCache` in [experiment.py](experiment.py), stored in `out/plan-cache.jsonl` (gitignored).

The cache is what keeps gate-on and gate-off experiment runs paired. It exists only on the machine that ran the experiments. If it's deleted, or a second person runs experiments, later gate-off runs can't pair with earlier gate-on runs (with `--gate both` they fail loudly, which is safe, but the pairing is gone). The plans themselves are still in the Langfuse traces.

**Suggested fix:** rebuild the cache from Langfuse when an entry is missing. Find the earlier run's `plan` generation by experiment metadata (prompt version, model, prefs, repeat, item), and read its output.

## 14 · Seed treats any fetch error as "not found"

**Where:** `seed_prompt` and the dataset lookup in [langfuse_seed.py](langfuse_seed.py)

Both use `except Exception` to mean "doesn't exist yet". A different failure (bad keys, Langfuse down) is also treated as missing, so the script then tries to create the prompt or dataset and fails with a less helpful error. It can't create a duplicate (creation fails for the same reason), so the risk is only a confusing message.

**Suggested fix:** catch the SDK's not-found error specifically and re-raise anything else.

---

## Checked and not an issue

- **Stale reference labels in judge files.** All ten judge files, including `out/nocal/`, match the current `prefcheck.violations` (checked 2 Dec 2026), so the key fix was applied to all of them.
