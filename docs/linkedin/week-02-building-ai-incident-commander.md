**Status:** draft — not published. Review before posting.

---

Quick update on AI Incident Commander, the incident-investigation project
I introduced yesterday.

First — one comment on that post is already changing how I build the next
two phases, and I want to call it out before I build past it:

> "The Root Cause Agent is where I would spend the most time. A ranked
> list reads like evidence even when it is one model's guess stacked on
> another model's summary... On the approval gate, I have had better luck
> scoping it to the class of action than to severity. Severity moves
> during an incident, permissions should not."

Two concrete commitments coming out of that, before either piece exists:

1. The Root Cause agent has to expose *every* hypothesis it seriously
   ranked — each with its own cited evidence a human can click into —
   not a winning summary with the runners-up flattened into prose. Rank 3
   needs to be just as checkable as rank 1, without re-running anything.
2. The approval gate keys off the *action's* risk class (read-only always
   auto-allowed, a restart behind a one-click approval, anything touching
   data always fully human-gated) — never off the incident's severity,
   which moves mid-incident while the permission boundary shouldn't.

Good critique changes what gets built, not just what gets said about it —
so I'm writing both down now, before Phase 3/5 exist, specifically so I
can't quietly build the easier, wrong version instead.

**Where the build actually stands, two phases in:**

- The domain model already makes an unsupported root cause impossible to
  construct — a hypothesis with zero cited evidence throws before it
  reaches a database or a UI, not just discouraged by a prompt.
- A controlled tool layer: six investigation tools, each behind a typed
  provider interface, routed through one registry that enforces which
  agent can call which tool, times out slow calls, and audits every
  outcome — success or failure.
- A seeded demo incident (a checkout-service deployment that quietly
  shrinks its DB connection pool) where the root cause is never stated in
  code, only the mechanism — whatever investigates it has to actually
  correlate the evidence, the same as an on-call engineer would.
- Postgres, Redis, FastAPI, React, containerized and verified end-to-end.

33 tests passing, strict type checking clean, CI running both a
no-infrastructure unit suite and a real-Postgres integration suite. Code's
public as I go, not just at the end:
🔗 github.com/munaemrz/ai-incident-commander

**Next:** the actual multi-agent investigation graph — Supervisor plus
specialized Triage/Logs/Metrics/Trace/Deployment/Root-Cause/Remediation
agents in LangGraph, built against the two commitments above from the
start.

---

🚀 Still open to fully remote roles in AI/LLM Engineering, Senior/Lead
Software Engineering, and technical leadership. If you're building
production AI/agentic systems and this is the kind of engineering you
care about, I'd welcome the conversation.

#AIEngineering #AgenticAI #Python #FastAPI #LangGraph #SoftwareEngineering #Observability #LLM #OpenToWork

---

**Suggested visual:** the pipeline diagram rendered earlier this session —
the two-row flowchart (Telemetry → Evidence → Agents → Hypothesis, down
into Action → Approval → Execution, gray/purple/coral/amber/teal). Still
accurate and not yet used in a published post.

**Image generation prompt** (if regenerating outside this session): "A
clean, flat, minimal technical flowchart diagram, light background, sans-
serif labels, no gradients or shadows. Two rows of rounded rectangles
connected by thin arrows. Top row, left to right: 'Telemetry' (gray),
'Evidence' (gray), 'Agents' (purple), 'Hypothesis' (purple). An arrow drops
from the top-right box down and left into the bottom row. Bottom row, left
to right: 'Action' (coral/orange), 'Approval' (amber/yellow), 'Execution'
(teal/green). Small legend at the bottom with three color swatches labeled
'AI reasoning' (purple), 'human decision' (amber), 'controlled execution'
(teal). Presentation-diagram aesthetic, suitable for a technical LinkedIn
post, no photorealism, no icons, text-only labels inside boxes."
