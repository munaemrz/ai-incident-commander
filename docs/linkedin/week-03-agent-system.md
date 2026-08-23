**Status:** draft — not published. Review before posting.

---

The multi-agent investigation graph for AI Incident Commander is running
end to end now. Supervisor, Triage, Logs, Metrics, Trace, Deployment, Root
Cause, Remediation — seven specialized agents in a LangGraph graph, no
paid API key required to run it (mock-first, real OpenAI/Anthropic
providers wired but not what the tests exercise).

Ran it against the seeded incident — a checkout-service deploy that quietly
shrinks its DB connection pool. The graph:

1. Triages the incident, figures out the time window
2. Fans out to Logs/Metrics/Trace/Deployment concurrently
3. Correlates: deployment timing + error logs + anomalous metrics + slow
   traces on the same service → one ranked hypothesis, 0.9 confidence,
   citing 8 real evidence items
4. Proposes a rollback — never executes it

Point the same graph at two affected services instead of one and it
returns *two* ranked hypotheses — the primary, and a lower-confidence
alternative that's explicitly contradicted by the primary's own evidence,
not silently dropped. That's the commitment from a comment on my intro
post, actually built now, not just promised.

Point it at a service with nothing wrong and it correctly gives up after
its iteration cap — "insufficient evidence," zero hypotheses, not a
guess. Kill the LLM entirely (simulated timeout on every call) and it
still reaches a clean terminal state — tools keep collecting real evidence,
Triage falls back to a safe default plan, nothing crashes.

Two bugs on the way here, same underlying shape: an implicit second source
of truth silently drifting from the thing it was assumed to match.

First — `token_usage` was a plain field, each agent doing `state.
token_usage + this_call's_usage`. Fine sequentially. The moment two
agents run concurrently in the same graph step and both write their own
"total so far," LangGraph correctly refused to guess which write should
win. Fix: make it a reducer field, each agent returns only its own delta,
the graph sums them. One line. The bug wasn't really "forgot a reducer" —
it's that a field can look like simple bookkeeping right up until two
branches touch it at once.

Second — my test dataset takes a fixed timestamp so results are
reproducible. Triage, though, was computing its investigation window from
the real current time. Two different clocks, and every investigator
reported "no evidence found" — not a crash, a silently *empty* result,
which took longer to notice than an exception would have. Fixed with one
injectable clock both the graph and the test data share, instead of two
that happened to agree only when nobody pinned either one.

60 tests now, up from 31. Every one of the four scenarios above has a test
that actually runs the graph — not a mock of the graph, the graph.

Next: incident lifecycle and persistence — turning "I can invoke this
graph in a test" into "a real incident comes in over HTTP, an
investigation runs, and I can watch it happen."

---

🚀 Still open to fully remote roles in AI/LLM Engineering, Senior/Lead
Software Engineering, and technical leadership — particularly interested
in teams building production agentic systems. Reach out if that's you.

#AIEngineering #LLMEngineering #AgenticAI #LangGraph #Python #SoftwareArchitecture #DistributedSystems #OpenToWork

---

**Suggested visual:** a simple flow diagram of the graph topology —
Triage → Supervisor → (Logs/Metrics/Trace/Deployment, drawn as parallel
branches) → Aggregate → Root Cause → Remediation, with a dashed loop-back
arrow from Root Cause to Supervisor labeled "insufficient evidence,
bounded retry." Same visual language as the earlier pipeline diagram
(gray = data, purple = AI reasoning, amber = decision point, teal =
terminal states) for series consistency.

**Image generation prompt** (if regenerating outside this session): "A
clean, flat, minimal technical flowchart diagram in a light color scheme,
sans-serif labels, no gradients or shadows or 3D effects. A graph topology
diagram: a single box 'Triage' at the top, arrow down to 'Supervisor'.
From Supervisor, four parallel arrows fan out to four boxes side by side:
'Logs', 'Metrics', 'Trace', 'Deployment' (all light gray). All four arrows
converge into one box below labeled 'Aggregate', which flows into 'Root
Cause' (purple). From Root Cause, a solid arrow flows to 'Remediation'
(teal); a separate dashed arrow curves back up from Root Cause to
'Supervisor', labeled in small text 'insufficient evidence — bounded
retry'. Presentation-diagram aesthetic suitable for a technical LinkedIn
post, no icons, no photorealism, text-only labels inside rounded
rectangles."
