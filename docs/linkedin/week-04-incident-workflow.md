**Status:** draft — not published. Review before posting.

---

AI Incident Commander now runs as a real API: create an incident, POST
/investigate, watch it happen over Server-Sent Events, get back
evidence-linked ranked hypotheses and a proposed remediation action —
persisted, not just a test fixture in memory.

60 tests were passing before this phase. The API still failed on
literally its first real request.

The investigation runner built its own dependencies inline, using a
mock LLM provider with no reasoning behind it — the "smart" mock logic
that actually correlates evidence lived in a separate helper function,
one that every single test called and the production code path didn't.
Every call failed with "no handler registered," caught cleanly by the
exact resilience path I'd built for a real LLM outage — which is *why*
nothing caught it. The failure looked identical to a test working
correctly.

Green tests weren't lying about the code they tested. They were
lying about which code path actually runs in production, because two
places built the same "wire an investigation together" logic slightly
differently, and only one of them was under test. Fixed it by deleting
the second path, not by adding a test that checks the two agree — a
test asserting two duplicate implementations match is still carrying two
implementations to keep in sync.

Second bug, real Postgres this time: the moment more than one
investigation agent runs concurrently (which is the whole point of the
graph — Logs/Metrics/Trace/Deployment fan out in parallel), their audit
writes crashed with a genuine SQLAlchemy concurrency error. One shared
database session, hit from multiple branches at once. Same root shape as
last week's `token_usage` bug, one layer further down: fixed by handing
out a fresh session per write instead of one held across calls.

And a third one worth admitting: my own integration tests were quietly
wiping my dev database's schema after every run, because the test
fixture's cleanup didn't know the difference between "tables I created for
this test" and "tables Alembic migrated." Isolated the test suite onto
its own database. Obvious in hindsight; wasn't obvious while debugging
why a migration I'd just written showed up against an empty database.

71 tests now. All three bugs were found by actually running the thing
over HTTP against real infrastructure, not by the test suite — which is
itself the point I keep coming back to in this build: tests passing and
the system working are related, not the same claim.

Next: human approval. The remediation action sitting there right now,
`status: "proposed"` — making the path from that to actually executing
require an explicit, authorized human decision, not a bigger confidence
number.

---

🚀 Still open to fully remote roles in AI/LLM Engineering, Senior/Lead
Software Engineering, and technical leadership. Reach out if you're
building production agentic systems and this is the kind of engineering
you care about.

#AIEngineering #LLMEngineering #Python #FastAPI #PostgreSQL #DistributedSystems #SoftwareEngineering #OpenToWork

---

**Suggested visual:** a simple sequence-style diagram — client → POST
/incidents → POST /investigate (returns immediately) → background:
LangGraph runs, streams events → SSE stream to client (live events
listed vertically: started, tool.called, evidence.discovered ×N,
hypothesis.generated, action.recommended, completed) → GET endpoints
returning the persisted final state. Same visual language as prior posts
for series consistency.

**Image generation prompt** (if regenerating outside this session): "A
clean, flat, minimal technical sequence diagram, light background, sans-
serif labels, no gradients or shadows. Left column: a small box labeled
'Client'. Right of it, a box labeled 'API'. An arrow from Client to API
labeled 'POST /investigate', then a dashed arrow immediately back labeled
'202 Accepted'. Below the API box, a vertical dashed line down to a box
labeled 'Background: LangGraph run' with small text bullets streaming
sideways toward a third box labeled 'SSE stream' back to the Client:
'investigation.started', 'tool.called', 'evidence.discovered',
'hypothesis.generated', 'action.recommended', 'investigation.completed'.
Presentation-diagram aesthetic suitable for a technical LinkedIn post, no
icons, no photorealism, text-only labels."
