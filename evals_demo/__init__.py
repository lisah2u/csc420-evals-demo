"""Week 14 study-planner harness: traces, a confirmation gate, and code-check scores.

Package layout (each module has one job, so students can read them in order):

    timeutil.py   Timestamp normalization and comparison helpers.
    calendar.py   An in-memory mock calendar: the agent's only side effect.
    prompts.py    The prompt templates (version 1) and fetching versions from Langfuse.
    llm.py        The two model calls (plan, reply), traced via Langfuse's OpenAI wrapper.
    gate.py       The confirmation gate: the component under ablation.
    scoring.py    Level 1 deterministic code checks, written independently of the gate.
    prefcheck.py  The answer key for the LLM-judge lab (preference rules in code).
    agent.py      One end-to-end run: plan → approval → (revise) → gate → write → reply.

The command-line scripts at the repository root (run.py, experiment.py, ...)
drive this package. See README.md for the full picture.
"""
