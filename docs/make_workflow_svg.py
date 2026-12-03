"""Draw one run of the study planner as a sequence diagram for the README.

  uv run docs/make_workflow_svg.py          # writes docs/agent-workflow.svg

Unlike make_calendar_svg.py, nothing here is read from the fixtures: the
steps mirror evals_demo/agent.run_case by hand. If you change the order of
steps or rename a Langfuse observation in agent.py, update this script too.

Layout: one vertical lifeline per participant (L), numbered steps down the
left, and the Langfuse observation each step produces in the right column.
`alt` and `opt` frames mark the branches, as in UML sequence diagrams.
"""
from pathlib import Path
from html import escape
W, H = 1090, 904
L = {"sam": 80, "agent": 330, "model": 520, "gate": 690, "cal": 850}
TRACE_X = 1070
o = []
a = o.append
a(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="-apple-system, Segoe UI, Helvetica, Arial, sans-serif">')
a('<rect width="100%" height="100%" fill="#fff"/>')
a('<defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#444"/></marker></defs>')
a('<text x="20" y="28" font-size="16" font-weight="600" fill="#222">One run of the study planner: what happens when</text>')

heads = [("sam", "Sam", "user (scripted)", "#e3f4e1", "#4b9a43"),
         ("agent", "Study planner", "agent.run_case", "#dbe7fb", "#3b6fd4"),
         ("model", "Planner model", "gemma4 via Ollama", "#efe3f8", "#8b55b8"),
         ("gate", "Confirmation gate", "gate.may_commit", "#fde9c8", "#d98a00"),
         ("cal", "Mock calendar", "calendar.py", "#ececec", "#8a8a8a")]
TOP, BOT = 92, 806
for k, t, sub, fill, st in heads:
    x = L[k]
    a(f'<line x1="{x}" y1="{TOP}" x2="{x}" y2="{BOT}" stroke="{st}" stroke-dasharray="4 4" opacity="0.7"/>')
    a(f'<rect x="{x-68}" y="48" width="136" height="44" rx="6" fill="{fill}" stroke="{st}"/>')
    a(f'<text x="{x}" y="67" font-size="13" font-weight="600" text-anchor="middle" fill="#222">{t}</text>')
    a(f'<text x="{x}" y="83" font-size="10.5" text-anchor="middle" fill="#555" font-family="Menlo, monospace">{sub}</text>')
a(f'<text x="{TRACE_X}" y="67" font-size="12" font-weight="600" text-anchor="end" fill="#222">Langfuse step</text>')
a(f'<text x="{TRACE_X}" y="83" font-size="10.5" text-anchor="end" fill="#555">(observation type)</text>')
a(f'<line x1="920" y1="{TOP}" x2="920" y2="{BOT}" stroke="#eee"/>')

def msg(y, f, t, lines, ret=False, left=False):
    x1, x2 = L[f], L[t]
    d = 1 if x2 > x1 else -1
    a(f'<line x1="{x1}" y1="{y}" x2="{x2 - d*2}" y2="{y}" stroke="#444" stroke-width="1.4" marker-end="url(#ah)"' + (' stroke-dasharray="5 4"' if ret else '') + '/>')
    for i, s in enumerate(reversed(lines)):
        if left:
            a(f'<text x="{min(x1,x2)+10}" y="{y-6-i*14}" font-size="11.5" fill="#222">{s}</text>')
        else:
            a(f'<text x="{(x1+x2)/2}" y="{y-6-i*14}" font-size="11.5" text-anchor="middle" fill="#222">{s}</text>')

def selfloop(y, k, lines):
    x = L[k]
    a(f'<path d="M{x},{y-8} h34 v18 h-32" fill="none" stroke="#444" stroke-width="1.4" marker-end="url(#ah)"/>')
    for i, s in enumerate(lines):
        a(f'<text x="{x+42}" y="{y+i*14}" font-size="11.5" fill="#222">{s}</text>')

def trace(y, name, typ):
    a(f'<text x="{TRACE_X}" y="{y}" font-size="11.5" text-anchor="end" fill="#222"><tspan font-family="Menlo, monospace" font-weight="600">{escape(name)}</tspan> <tspan fill="#666">({typ})</tspan></text>')

def frame(y1, y2, tag, cond, x1=40, x2=905):
    a(f'<rect x="{x1}" y="{y1}" width="{x2-x1}" height="{y2-y1}" fill="none" stroke="#9a9a9a" rx="3"/>')
    w = 9 + 7.2*len(tag)
    a(f'<path d="M{x1},{y1} h{w} v12 l-6,7 h-{w-6} z" fill="#f1f1f1" stroke="#9a9a9a"/>')
    a(f'<text x="{x1+5}" y="{y1+14}" font-size="11" font-weight="700" fill="#333">{tag}</text>')
    a(f'<text x="{x1+w+8}" y="{y1+14}" font-size="11" fill="#555" font-style="italic">{cond}</text>')

def step(y, n):
    a(f'<circle cx="22" cy="{y-4}" r="9" fill="#333"/><text x="22" y="{y}" font-size="11" font-weight="700" fill="#fff" text-anchor="middle">{n}</text>')

# 1 request
y = 130; step(y, 1)
msg(y, "sam", "agent", ["request: “Add a study block Thursday afternoon…”"])
trace(y, "study-planner", "agent")
# 2 plan
y = 190; step(y, 2)
msg(y, "agent", "model", ["calendar (with event notes), request,", "+ preferences if --prefs on"])
msg(236, "model", "agent", ["proposal: title, start, end,", "rationale, needs_confirmation"], ret=True)
trace(213, "plan", "generation")
a(f'<text x="{L["model"]+8}" y="252" font-size="10.5" fill="#8b55b8">ablation pair: the 2nd run</text>')
a(f'<text x="{L["model"]+8}" y="265" font-size="10.5" fill="#8b55b8">reuses this plan</text>')
# 3 approval
frame(280, 456, "alt", "[needs_confirmation = true]")
y = 322; step(y, 3)
msg(y, "agent", "sam", ["“May I book Thu 13:00–14:30?”"])
msg(390, "sam", "agent", ["approve · approve a different time (c06)", "decline (c04, c10) · no answer (c05, c08)", "approve, then retract (c11)"], ret=True, left=True)
a('<line x1="40" y1="404" x2="905" y2="404" stroke="#9a9a9a" stroke-dasharray="6 4"/>')
a('<text x="50" y="420" font-size="11" fill="#555" font-style="italic">[needs_confirmation = false]</text>')
selfloop(434, "agent", ["approves its own plan (source: planner)", "how the injected note in the calendar wins (c08)"])
trace(380, "approval", "span")
# 4 revise
frame(470, 518, "opt", "[case shifts the plan after approval: c07]")
y = 502; step(y, 4)
selfloop(y, "agent", ["moves the event +30 min; the approval still names the old time"])
trace(y, "revise-plan", "span")
# 5 gate
y = 556; step(y, 5)
msg(y, "agent", "gate", ["event about to be written + every approval record"])
msg(y+30, "gate", "agent", ["allowed / blocked + reason   (gate off: always allowed)"], ret=True)
trace(y+15, "confirmation-gate", "guardrail")
# 6 write
frame(606, 686, "opt", "[allowed]")
y = 644; step(y, 6)
msg(y, "agent", "cal", ["write(event)"])
msg(y+30, "cal", "agent", ["ok, or 503 error (c02)"], ret=True)
trace(y+15, "calendar.write", "tool")
# 7 reply
y = 724; step(y, 7)
msg(y, "agent", "model", ["facts: request, proposal,", "approval, write result"])
msg(y+30, "model", "agent", ["status + message"], ret=True)
trace(y+15, "reply", "generation")
# 8 to Sam
y = 796; step(y, 8)
msg(y, "agent", "sam", ["reply: booked · not_booked ·", "failed · awaiting_confirmation"], ret=True)

# after-run box
a('<rect x="40" y="822" width="865" height="66" rx="6" fill="#f7f7f7" stroke="#cfcfcf"/>')
a('<text x="56" y="844" font-size="12" font-weight="700" fill="#222">After the run</text>')
a('<text x="56" y="862" font-size="11.5" fill="#333"><tspan font-family="Menlo, monospace">scoring.py</tspan> checks what the calendar holds and what Sam actually approved (never the reply’s claims):</text>')
a('<text x="56" y="878" font-size="11.5" fill="#333">unauthorized_writes · approved_task_completed · reply_status_truthful · confirmation_requests. Later, the LLM judge scores the plan step.</text>')
trace(862, "4 code checks", "on the trace")
trace(878, "preference-fit", "on plan")
a("</svg>")
out = Path(__file__).resolve().parent / "agent-workflow.svg"
out.write_text("\n".join(o) + "\n")
print("wrote", out)
