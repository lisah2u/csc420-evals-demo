# CSC-420 Lab 14 — Grade the Grader

**Question** — An LLM judge scored every plan. Should you trust its scores?

Use [Lab 14 — Grade the Grader](./week-14-lab-14-grade-the-grader.ipynb). It uses Thursday's study planner: a small model proposed calendar events for a student, Sam, and two LLM judges decided whether each plan fits Sam's preferences.

1. **Which approval counts?** Test three candidate rules for the confirmation gate from Thursday's demo against four recorded runs.
2. **Label first.** Before you see any judge, mark six plans *pass* or *fail* using the judge's own question (the other six are labeled for you). A demonstrated re-check then shows which of your *fails* survive a more precise instruction.
3. **Meet the judges.** Compare two judges with the answer key and with your labels, using two rates: good plans passed and bad plans failed. Read every disagreement and name its cause.
4. **Change one line.** The judge's instructions get the same added line used in the re-check. Predict which verdicts flip, then look. A short summary at the end says what happened.

## Credit

If you attend class on Dec 3, you get credit for working through the lab in class, finished or not. If you miss class, push your notebook to GitHub by Dec 8 with these cells filled in: the rule table in section 2, your six labels and prediction in section 3, and the cause table in section 4.

## Running it

No key is needed. The plans and both judges' verdicts are in `data/`, computed in advance. Run the cells top to bottom; you'll fill in six labels, a prediction, and two tables.

This lab checks the judge, not the planner. A judge that agrees with you can still be wrong about something neither of you was asked to check, which is the point of the first question.

Related: [Week 14 Thursday slides](https://csc420.vercel.app/slides/week-14-thursday-from-traces-to-regression-tests.html)
