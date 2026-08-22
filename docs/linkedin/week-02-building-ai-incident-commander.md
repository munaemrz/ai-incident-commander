**Status:** draft — not published. Review before posting.

---

I'm building AI Incident Commander: a system where specialized AI agents
investigate production incidents — correlating logs, metrics, traces, and
deployment events — and produce root-cause hypotheses a human can actually
verify. It recommends remediation. It does not get to perform it.

The principle driving every design decision so far: **the LLM reasons
about the incident, it does not control the system.** Read-only
investigation can run on its own. Anything that changes production sits in
a `PENDING_APPROVAL` state until a human says yes.

**How I'm building it:** in public, phase by phase, each one shipped with
real tests before I call it done — and a written ADR (Context /
Alternatives considered / Decision / Consequences) for every decision that
isn't obvious from the code. That last part matters more than it sounds:
writing down the alternative I *didn't* pick, and why, is what turns "I
built X" into "I can defend why X."

**What's actually built, two phases in:**

- The domain model makes "hallucinated root cause" a state the type system
  refuses to construct. A `RootCauseHypothesis` has a required
  `evidence_ids` field validated non-empty — try to build one with zero
  cited evidence and it throws before it ever reaches a database, an API
  response, or a UI. Evidence grounding isn't a prompting convention here;
  it's a Pydantic validator.
- A controlled tool layer sits between agents and everything else. Six
  investigation tools (search logs, query metrics, inspect traces, list
  deployments, get service topology, retrieve runbooks), each behind a
  typed provider interface, all routed through one registry that enforces
  which agent can call which tool, times out slow calls, and audits every
  outcome — success or failure. An agent asking for a tool it's not
  permitted to use gets a real, tested `PermissionError`, not a line in a
  prompt asking it nicely not to.
- A seeded demo incident: a checkout-service deployment that quietly
  shrinks its database connection pool, which exhausts under load and
  drives up latency and errors. Nowhere in the code does it say "the root
  cause is the connection pool change" — only the mechanism is encoded.
  Whatever investigates this later has to actually correlate deployment
  timing with the metric, log, and trace changes, the same as a real
  on-call engineer would.
- Postgres, Redis, FastAPI, and a React frontend, containerized, and
  verified end-to-end — the frontend makes a real cross-origin call to the
  real backend, which round-trips through a real database. Along the way:
  a multi-stage Docker build silently broke every installed CLI tool
  because a generated script's shebang line baked in the *builder* stage's
  directory path instead of the final one — `alembic: not found`, despite
  correct permissions and a correct `PATH`. Fixed by removing the stage
  split entirely, since it wasn't buying anything here anyway.

33 tests passing, strict type checking clean, CI running both a
no-infrastructure unit suite and a real-Postgres integration suite.

**What's next:** wiring all of this into an actual multi-agent
investigation — a LangGraph graph with a supervisor and specialized
Triage, Logs, Metrics, Trace, Deployment, Root-Cause, and Remediation
agents, investigating concurrently and converging on a ranked hypothesis.
That's the phase where "agents reason, tools execute" stops being an
architecture diagram and starts being something you can actually watch run.

---

🚀 On the job search side: I'm open to fully remote roles in AI/LLM
Engineering, Senior/Lead Software Engineering, Full Stack Engineering, and
Technical Leadership. 10+ years across hands-on development, architecture,
and engineering leadership — I'd like to be building production AI/agentic
systems or scalable backend platforms with a team, not just solo. If that's
you or someone you know, I'd welcome the conversation.

#AIEngineering #LLMEngineering #AgenticAI #Python #FastAPI #React
#SoftwareArchitecture #SystemDesign #OpenToWork

---

**Suggested visual:** the pipeline diagram rendered this session — a
two-row flowchart: Telemetry → Evidence → Agents → Hypothesis (top row),
flowing down into Action → Approval → Execution (bottom row), color-coded
by category (gray = raw data, purple = AI reasoning, coral = proposed
action, amber = human decision, teal = controlled execution), with a
three-item legend. Attach as-is.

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
