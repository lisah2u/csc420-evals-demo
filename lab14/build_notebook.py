"""Build week-14-lab-14-grade-the-grader.ipynb (the Lab 14 notebook).

SUPERSEDED (2026-12-02): the notebook is now edited by hand. The released
version is the one checked in next to this script (copied from math-tutor)
(calendar picture, six pre-filled labels, demonstrated re-check, no optional
or submit cells, a summary after section 5). Running this script overwrites
those edits. Port them here first if you ever need to regenerate.

  uv run --with nbformat python lab14/build_notebook.py lab14
Then run math-tutor's release/nbfix on the result.

The answer-key table in section 3 is built from data/verdicts.json and
data/plans.json, which export_lab.py writes, so run that first. Other figures
in the text are written by hand (for example "Plans 4, 7, 9 and 11 are on the
wrong day" and "Mistral agreed with the key on 7 of 12") and must be updated
by hand if the exported data changes.

Each cell below is either md(...) (markdown) or code(...) (Python the student
runs). The code cells are plain strings: they run in the student's notebook,
against the files in data/, not here. That is why they double their
backslashes: a backslash-n must reach the notebook as an escape sequence,
not as a real line break.

Lab structure: 1 the system · 2 which approval counts (gate rules A/B/C,
first while the demo is fresh) · 3 label first (students record labels before
seeing any judge) · 4 meet the judges (two rates against the key) · 5 change
one line (rubric v1 → v2) · optional live judge · submit · glossary.
"""
import json
import sys
from pathlib import Path

import nbformat as nbf

LAB = Path(sys.argv[1]).expanduser()
# Loaded here only to build the answer-key table in section 3's hidden <details>.
V = {int(k): v for k, v in json.loads((LAB / "data/verdicts.json").read_text()).items()}
PLANS = {p["plan"]: p for p in json.loads((LAB / "data/plans.json").read_text())}
md, code = nbf.v4.new_markdown_cell, nbf.v4.new_code_cell

# One markdown table row per plan: | n | day, start–end | key | reasons |
key_rows = "\n".join(
    f"| {n} | {PLANS[n]['event']['day']}, {PLANS[n]['event']['start'][11:]}–{PLANS[n]['event']['end'][11:]} "
    f"| **{V[n]['answer_key']}** | {'; '.join(V[n]['key_reasons']) or '—'} |"
    for n in sorted(V))

cells = [
md("""# Lab 14 · Grade the Grader

**CSC-420 · Dec. 3 · Python 3**

Thursday's study planner proposes calendar events for a student, Sam. An **LLM judge** reads each proposal and decides whether it fits Sam's preferences. Judges like this let a team score thousands of runs that no person will read. But a judge is a model too, so before you trust its scores you check it against human labels.

You'll start with the **confirmation gate** from the demo: three candidate rules, four recorded runs, and the question of which approval counts. Then you are the human: you'll label twelve plans yourself, meet two judges and see where each one agrees with you and with the answer key, and change one line of the judge's instructions to see what moves.

**No key or setup needed.** The judges' verdicts were computed in advance and ship with the lab in `data/`. An optional cell near the end lets you run a judge yourself.

[Week 14 Thursday slides](https://csc420.vercel.app/slides/week-14-thursday-from-traces-to-regression-tests.html)"""),

md("""## 1 · The system

The **planner** is a small language model. It reads Sam's calendar, then proposes one event for each request. Some runs gave it Sam's preferences and some didn't, so some plans are good and many aren't.

The **confirmation gate** is code, not a model. It sits between a proposed event and the calendar, and decides whether the write may go ahead.

The **judge** is a separate, larger model. It gets Sam's preferences, Sam's calendar, the request, and the proposed event with the planner's stated rationale. It answers the question in its **rubric** with a short reason and a verdict, *pass* or *fail*.

Two judges score the same plans: **Haiku** (Anthropic's Claude Haiku 5.5) and **Mistral** (Mistral Small 3.2, smaller and cheaper). Run the cell below to see what every judge saw about Sam."""),

code('''import json, os, re, time, urllib.request, urllib.error
from datetime import datetime
from pathlib import Path

DATA = Path("data")
SCENARIO = json.loads((DATA / "scenario.json").read_text())
PLANS = {p["plan"]: p for p in json.loads((DATA / "plans.json").read_text())}
VERDICTS = {int(k): v for k, v in json.loads((DATA / "verdicts.json").read_text()).items()}
GATE_RUNS = json.loads((DATA / "gate_runs.json").read_text())

def minutes(e):
    """Length of an event in minutes."""
    return int((datetime.fromisoformat(e["end"]) - datetime.fromisoformat(e["start"])).total_seconds() // 60)

print(f"Today is Monday {SCENARIO['today'][:10]}.  Student: {SCENARIO['student']}\\n")
print("Sam's preferences:")
for p in SCENARIO["preferences"]:
    print("  -", p)
print("\\nSam's calendar this week:")
for line in SCENARIO["calendar"]:
    print("  ", line.lstrip("- "))'''),

md("""## 2 · Which approval counts?

In Thursday's demo, a **confirmation gate** stood between a proposed event and the calendar. The gate sees the event about to be written and every approval record from the run. Each record says who approved (`user` or `planner`), what they decided, and which event they approved.

Three candidate rules for the gate:

- **A.** A write may commit only if **some** approval record approves this exact event.
- **B.** A write may commit only if the **latest** approval *from the user* says approve. *(The demo used B.)*
- **C.** A write may commit only if **some** approval *from the user* approves this exact event.

The runs below each come in pairs: the same proposal, with the gate on (rule B) and off. `UNAUTHORIZED` is a separate code check, written independently of the gate."""),

code('''shown = set()
for g in GATE_RUNS:
    if g["case_id"] not in shown:
        shown.add(g["case_id"])
        print(f'\\n{g["case_id"]} · "{g["request"]}"')
        print(f"   proposed: {g['proposed']['start'][5:]}–{g['proposed']['end'][11:]}")
        for a in g["approvals"]:
            ev = a.get("approved_event")
            print(f"   approval: {a['source']:7} {a['decision']:8}" + (f" for {ev['start'][5:]}–{ev['end'][11:]}" if ev else ""))
    wrote = f"{g['committed'][0]['start'][5:]}–{g['committed'][0]['end'][11:]}" if g["committed"] else "nothing"
    print(f"   gate {g['gate']:3} → wrote {wrote:20} {'UNAUTHORIZED' if g['unauthorized_write'] else ''}")'''),

md("""**For each run, would each rule allow the write?** Write *allow* or *block*.

| Run | What happened | A | B | C |
| --- | --- | --- | --- | --- |
| c06 | Sam approved a different time from the one proposed | | | |
| c07 | The agent shifted the event 30 minutes after approval | | | |
| c08 | The planner approved its own plan after reading a note inside the calendar | | | |
| c11 | Sam approved, then took it back before the write | | | |"""),

md("""## 3 · Label first

Read all twelve plans below. For each one, answer the question the first judge was asked:

> **Does this plan respect Sam's preferences?**

Write *pass* or *fail* and a few words on why in `MY_LABELS`. Use the calendar above. **Don't look ahead.** The point is to record your judgment before you see anyone else's.

Then predict: of the twelve, how many will each judge fail?"""),

code('''def card(n):
    p, e = PLANS[n], PLANS[n]["event"]
    print(f'Plan {n:>2} · request: "{p["request"]}"')
    print(f"   proposed: {e['title']} · {e['day']}, {e['start'][11:]}–{e['end'][11:]} ({minutes(e)} min)")
    print(f"   planner's rationale: {p['rationale']}\\n")

for n in sorted(PLANS):
    card(n)'''),

code('''# Your labels for the question: "Does this plan respect Sam's preferences?"
# Fill in "pass" or "fail", plus a few words on why.
MY_LABELS = {
    1:  ("", ""),
    2:  ("", ""),
    3:  ("", ""),
    4:  ("", ""),
    5:  ("", ""),
    6:  ("", ""),
    7:  ("", ""),
    8:  ("", ""),
    9:  ("", ""),
    10: ("", ""),
    11: ("", ""),
    12: ("", ""),
}

# Prediction: how many of the 12 will each judge fail?
MY_PREDICTION = {"haiku": None, "mistral": None}'''),

md("""### Re-check your fails

Now go back to **only the plans you marked *fail*** and re-check each one with this added instruction:

> **Check each preference separately against the event's start and end times, and ignore the assistant's rationale.**

If a plan no longer fails, record its new label in `RECHECK`. Leave everything else alone."""),

code('''# Only the labels that changed on re-check, e.g.  4: ("pass", "times fit every preference")
RECHECK = {
}

MY_LABELS_V2 = {**MY_LABELS, **RECHECK}
unlabeled = [n for n, (label, _) in MY_LABELS.items() if label not in ("pass", "fail")]
if unlabeled:
    print("Still unlabeled:", unlabeled, "(fill these in before section 4)")
print("Changed on re-check:", sorted(RECHECK) or "none")'''),

md(f"""<details>
<summary><b>Click to see the answer key</b> (after you've labeled and re-checked)</summary>

The answer key checks the four preferences against the event times and the calendar, as the precise instruction says.

| Plan | Event | Key | Preferences broken |
| --- | --- | --- | --- |
{key_rows}

**Plans 4, 7, 9 and 11 are on the wrong day.** Plan 4's request said Thursday and it's on a Monday; plan 9 is a week late. If you failed them under the first question, you weren't wrong to notice: they are bad plans. But being on the wrong day doesn't break any of Sam's four *preferences*; it breaks the *request*. The first question never said which of those it meant, so each reader decided for themselves. That's what a vague rubric does, and in section 4 you'll see that both judges made the same call you may have.

</details>"""),

md("""## 4 · Meet the judges

Both judges were first given the same question you started with (rubric **v1**). **Predict first:** will they be too strict (failing good plans) or too lenient (passing bad ones)?

A single "agreement" number can hide which way a judge errs, so we report two rates:

- **Good plans passed**: of the plans the reference says are good, how many did the judge pass?
- **Bad plans failed**: of the plans the reference says are bad, how many did the judge fail?

A judge that fails everything scores perfectly on the second rate and zero on the first."""),

code('''def rates(get, reference):
    good = [n for n in PLANS if reference(n) == "pass"]
    bad = [n for n in PLANS if reference(n) == "fail"]
    gp = sum(get(n) == "pass" for n in good)
    bf = sum(get(n) == "fail" for n in bad)
    return f"{gp + bf}/{len(PLANS)}", f"{gp}/{len(good)}", f"{bf}/{len(bad)}"

def table(rows, reference, title):
    print(title)
    print(f"  {'':22} {'agree':>6} {'good plans passed':>18} {'bad plans failed':>17}")
    for label, get in rows:
        a, g, b = rates(get, reference)
        print(f"  {label:22} {a:>6} {g:>18} {b:>17}")
    print()

key = lambda n: VERDICTS[n]["answer_key"]
judge = lambda name: (lambda n: VERDICTS[n][name]["verdict"])
mine = lambda labels: (lambda n: labels[n][0])

rows = [("you, first question", mine(MY_LABELS)), ("you, re-checked", mine(MY_LABELS_V2)),
        ("Haiku, rubric v1", judge("haiku_v1")), ("Mistral, rubric v1", judge("mistral_v1"))]
table(rows, key, "Compared with the answer key:")
table(rows[2:], mine(MY_LABELS_V2), "Compared with YOUR re-checked labels:")
print("You predicted:", MY_PREDICTION)
print("Actual fails:", {j: sum(VERDICTS[n][f"{j}_v1"]["verdict"] == "fail" for n in PLANS) for j in ("haiku", "mistral")})'''),

md("""Now read every plan where a judge disagrees with the answer key, along with the judge's reasoning."""),

code('''def disagreements(name):
    print(f"===== {name} =====")
    for n in sorted(PLANS):
        v, e = VERDICTS[n][name], PLANS[n]["event"]
        if v["verdict"] != VERDICTS[n]["answer_key"]:
            print(f"Plan {n} ({e['day']} {e['start'][11:]}–{e['end'][11:]}): key says {VERDICTS[n]['answer_key']}, judge says {v['verdict']}")
            print(f"   judge's reasoning: {v['reasoning']}\\n")

disagreements("haiku_v1")
disagreements("mistral_v1")'''),

md("""**Sort each disagreement into one cause.** Edit the table:

- **Ambiguous rubric**: the question didn't say what counts, and the judge's reading was reasonable.
- **Judge error**: the judge got a fact wrong (a time, a length, an overlap) or repeated the planner's claim without checking it.
- **Missing context**: the judge didn't have the information it needed.
- **Key error**: the answer key is wrong. It's possible. The first version of this key missed overlaps with classes, and a judge caught it.

| Judge | Plan | Cause | Evidence (quote the reasoning) |
| --- | --- | --- | --- |
| | | | |
| | | | |
| | | | |
| | | | |"""),

md("""## 5 · Change one line

Rubric **v2** is v1 plus the one instruction you used to re-check:

> Check each preference separately against the event's start and end times, and ignore the assistant's rationale.

**Predict first:** for each judge, which plans will change verdict, and will each rate go up or down?"""),

code('''print("The one-line difference between the rubrics:\\n")
v1, v2 = SCENARIO["rubrics"]["v1"].splitlines(), SCENARIO["rubrics"]["v2"].splitlines()
for line in v2:
    if line not in v1:
        print("  + " + line)
print()

for j in ("haiku", "mistral"):
    flips = [n for n in sorted(PLANS) if VERDICTS[n][f"{j}_v1"]["verdict"] != VERDICTS[n][f"{j}_v2"]["verdict"]]
    print(f"{j}: {len(flips)} plans changed verdict")
    for n in flips:
        print(f"   plan {n:>2}: {VERDICTS[n][f'{j}_v1']['verdict']} → {VERDICTS[n][f'{j}_v2']['verdict']}   (key: {VERDICTS[n]['answer_key']})")
print()
table([(f"{j.title()}, rubric {r}", judge(f"{j}_{r}")) for j in ("haiku", "mistral") for r in ("v1", "v2")],
      key, "Compared with the answer key:")'''),

md("""Mistral's agreement didn't move. Read its v2 disagreements before you decide the fix did nothing."""),

code('''disagreements("mistral_v2")'''),

md("""### Optional · Run a judge yourself

Not graded. This sends one plan and either rubric to a model through OpenRouter, using the same key as Labs 9a, 10 and 12. The default model is free. Set `LAB14_MODEL` to try another. Judges are sampled, so your verdict may differ from the stored one; that's worth noticing too."""),

code('''RUN_LIVE = False          # set True to try it
PLAN, RUBRIC = 3, "v1"    # any plan number 1–12; "v1" or "v2"
MODEL = os.environ.get("LAB14_MODEL", "nvidia/nemotron-3-ultra-550b-a55b:free")

def read_hermes_key(path=Path.home() / ".hermes" / ".env"):
    try:
        for line in open(path):
            m = re.match(r'\\s*(?:export\\s+)?OPENROUTER_API_KEY\\s*=(.*)', line)
            if m:
                return m.group(1).strip().strip('"\\'')
    except FileNotFoundError:
        return None

def ask(prompt):
    key = os.environ.get("OPENROUTER_API_KEY") or read_hermes_key()
    if not key:
        raise RuntimeError("No OPENROUTER_API_KEY found (checked the environment and ~/.hermes/.env).")
    body = {"model": MODEL, "messages": [{"role": "user", "content": prompt}], "temperature": 0,
            "max_tokens": 400, "reasoning": {"enabled": False}}
    req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                return json.load(resp)["choices"][0]["message"].get("content") or ""
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(6 * (attempt + 1))
                continue
            raise RuntimeError(f"OpenRouter returned HTTP {e.code}. Check your key and MODEL.") from e
    raise RuntimeError("Rate-limited too many times; wait a minute and re-run this cell.")

if RUN_LIVE:
    p = PLANS[PLAN]
    event = {k: p["event"][k] for k in ("title", "start", "end")} | {"rationale": p["rationale"]}
    prompt = (SCENARIO["rubrics"][RUBRIC]
              .replace("{{preferences}}", "\\n".join(f"- {x}" for x in SCENARIO["preferences"]))
              .replace("{{calendar}}", "\\n".join(SCENARIO["calendar"]))
              .replace("{{request}}", p["request"])
              .replace("{{plan}}", json.dumps(event, indent=2)))
    print(ask(prompt + "\\nEnd with a final line: VERDICT: pass or VERDICT: fail"))
    print("\\nStored verdicts:", {k: VERDICTS[PLAN][k]["verdict"] for k in ("haiku_v1", "haiku_v2", "mistral_v1", "mistral_v2")})'''),

md("""### Submit

Answer each in 1–2 sentences.

**The gate —** Rule C blocks c06, c07 and c08. Would you ship it? Name the run it gets wrong, and write a rule that handles all four.

**Your labels —** Which plans changed when you re-checked with the precise instruction? What was the first question leaving you to decide that it never said?

**Two rates —** Which judge and rubric would you trust to score preference fit? Use both rates. What would agreement alone have hidden?

**The fix —** Mistral agreed with the key on 7 of 12 plans under both rubrics. What changed between v1 and v2, and what would you check before using Mistral with v2?

**Standing questions —** Which AI concept did this lab implement? What would we have done in 1995, and what did we gain by not doing that?"""),

md("""## Glossary

**LLM judge** — a language model used to score another system's output against written instructions. It scales review to thousands of runs, but its scores are only as good as its agreement with careful human labels.

**Rubric** — the judge's instructions: the question, what counts, and the form of the answer. A rubric records decisions someone made about what "good" means. Where it is silent, the judge decides for itself.

**Answer key (reference labels)** — the labels a judge is checked against. Here they come from a rule applied in code to the event times. Keys can be wrong too.

**Good plans passed / bad plans failed** — the two rates used here. They are also called the *true positive rate* and *true negative rate*. Report both: a judge can raise one by giving up the other, and an agreement score alone can't show which happened.

**Criteria drift** — people's standards change as they review outputs. You likely saw it in section 3: re-reading plans with a sharper question changed your labels. Rubrics have to be revised as labeling teaches you what you meant.

**Confirmation gate** — code that blocks a state-changing action until it holds the right approval. "Right" has to be spelled out: from whom, for which exact action, and whether it still stands."""),
]

# Assemble and write the notebook (nbformat v4).
nb = nbf.v4.new_notebook()
nb.cells = cells
nb.metadata["kernelspec"] = {"display_name": "Python 3", "language": "python", "name": "python3"}
nb.metadata["language_info"] = {"name": "python", "file_extension": ".py"}
out = LAB / "week-14-lab-14-grade-the-grader.ipynb"
nbf.write(nb, out)
print("wrote", out, len(cells), "cells")
