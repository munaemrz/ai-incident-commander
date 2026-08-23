# Phase 4: Incident workflow — creation, lifecycle, real-time updates, persistence

**Date:** 2026-08-23
**Milestone:** Incident CRUD, investigation trigger + lifecycle, SSE real-time events, persistence, failure handling

## Objective

Turn "I can invoke the investigation graph in a test" into "a real incident
comes in over HTTP, an investigation runs, and I can watch it happen" —
the incident/investigation REST API, real-time progress over SSE, and
durable persistence of results.

## What was implemented

- `aic.db.repositories`: `IncidentRepository` (CRUD + optimistic locking
  on `Incident.version`, same pattern as Phase 1's `RemediationAction.
  version`) and `InvestigationRepository` (creates the investigation row
  up front, persists evidence/hypotheses/actions once the investigation
  finishes, and keeps the incident's own `affected_services`/`time_window`
  in sync with what Triage actually decided to investigate).
- `aic.events`: `InvestigationEvent` + the section-13 event types,
  `EventBus` protocol with `InMemoryEventBus` (tests, single-process) and
  `RedisEventBus` (real pub/sub) implementations.
- `aic.orchestration.InvestigationRunner`: loads the incident, runs the
  graph via `astream(..., stream_mode="values")`, diffs consecutive state
  snapshots to derive real-time events (see the second bug below for why
  this approach was chosen), and persists the final result — with the
  whole thing wrapped so a crash always ends in a persisted `FAILED`
  status and an `investigation.failed` event, never a silent no-op.
- `aic.api.routers.incidents`: `POST/GET /api/v1/incidents`, `GET /api/v1/
  incidents/{id}`, `POST .../investigate` (runs via FastAPI
  `BackgroundTasks` — ADR-0008), `GET .../evidence|hypotheses|actions`,
  `GET .../events` (SSE). Plus `GET /api/v1/audit-events`.
- ADR-0008 (in-process background tasks, not Celery, for the reasons
  actually true of this project's current scale).

## Problems encountered (three real bugs, all fixed)

1. **The integration test fixture was quietly destroying the dev
   database's schema.** Regenerating a migration for a new column showed
   the target Postgres database had *no tables at all* except
   `alembic_version`. Cause: `tests/integration/conftest.py`'s
   `db_session` fixture ran `Base.metadata.create_all()` then
   `drop_all()` against the *same* database `make migrate` targets —
   `drop_all()` doesn't know or care which tables were Alembic-migrated
   versus fixture-created, it drops everything in the metadata. Every
   integration test run had been silently wiping the real schema back to
   nothing. Fixed by isolating the test suite onto its own database
   (`{name}_test`, auto-created via an admin connection to the app's real
   database, which is guaranteed to already exist) — the actual fix is
   the isolation, not a reminder to re-migrate after tests run.

2. **The API's investigations failed 100% of the time with "no mock
   handler registered."** `InvestigationRunner` built its own `AgentDeps`
   inline, using a bare `MockLLMProvider()` with no handlers — the
   demo-reasoning handlers (`aic.agents.demo_reasoning`) were only wired
   into `aic.agents.factory.build_demo_deps`, which the test suite called
   but the runner didn't. Every LLM call correctly hit the "no handler
   registered" failure path built for a genuinely unavailable LLM (section
   19) — which is exactly *why* no test caught it: the failure looked
   identical to an intentional resilience test, and every existing test
   called `build_demo_deps` directly rather than going through
   `InvestigationRunner`. Fixed by making `build_demo_deps` the single
   function that builds investigation dependencies — both callers now go
   through it, so there's exactly one path to keep correctly wired
   instead of two that can silently drift apart. Found by actually running
   the API over real HTTP and watching the SSE stream, not by a test —
   worth noting plainly: none of Phase 3's 60 passing tests caught this,
   because none of them exercised the runner's own wiring.

3. **The API's second investigation crashed with `InvalidRequestError:
   session is provisioning a new connection; concurrent operations are
   not permitted`.** `DbAuditSink` held one `AsyncSession`, reused across
   every `record()` call. Fine when everything runs sequentially — false
   the moment Logs/Metrics/Trace/Deployment run as genuinely concurrent
   LangGraph branches (ADR-0002) against real Postgres: several branches'
   tool calls hit `ToolRegistry.execute`, which calls `audit_sink.record()`
   concurrently, all against the same shared session. `AsyncSession` isn't
   safe for concurrent use from multiple tasks. Fixed by having
   `DbAuditSink` take a session *factory* and open one short-lived session
   per audit write instead of one held across calls — the same "don't
   share one session across concurrent work" lesson Phase 3's `token_usage`
   reducer bug taught at the LangGraph-state level, showing up again one
   layer down, at the database-session level.

## Trade-offs

- Evidence/hypotheses/actions persist once, when the investigation
  finishes — not incrementally as they're produced. Real-time visibility
  comes entirely from the SSE stream; a client that wasn't connected while
  an investigation ran sees only the final result via the GET endpoints,
  never the blow-by-blow. Acceptable because the event stream already
  delivers the live experience; incremental persistence would mainly help
  a client that reconnects mid-investigation, which isn't supported yet
  either (see below).
- No SSE reconnection/replay: a client connecting after an investigation
  has already completed sees nothing further on that stream. Documented
  directly in the endpoint's docstring rather than silently left as a
  surprise.
- `agent_history` (the human-readable per-agent narrative) isn't persisted
  to its own table — visible live via SSE and reconstructable after the
  fact from `audit_events`, but not as a single queryable timeline. A
  deliberate schema-economy cut for this phase, not an oversight.

## Tests / results

71 tests passing (up from 60): repository round-trip and optimistic-
locking tests against real Postgres, and — the ones that matter most — a
full HTTP-driven flow (`tests/e2e`) creating a real incident, triggering
investigation through the real API, and asserting on the persisted
evidence/hypotheses/actions/audit-events afterward, plus the
insufficient-evidence and unknown-incident-404 paths. `ruff`, `ruff format
--check`, and `mypy --strict` clean.

Beyond the automated suite: ran the actual API locally against real
Postgres and Redis, created an incident over HTTP, watched the live SSE
stream end-to-end (`investigation.started` → `tool.called` ×N →
`evidence.discovered` ×N → `agent.completed` ×5 → `hypothesis.generated` →
`action.recommended` → `investigation.completed`), and confirmed the
persisted results and 8 audit events — the two real bugs above (#2 and #3)
were caught exactly this way, not by the automated suite, which is itself
the honest reason both are recorded here as real findings rather than
edited out of the story.

## Possible LinkedIn story

Bug #2 is a good "your test suite can look green and still be lying to
you" story: 60 passing tests, and the actual API failed on literally the
first real request, because every test happened to go through a
correctly-wired helper function that the production code path didn't
use. The lesson isn't "write more tests" — it's that duplicated
construction logic is itself the risk, independent of how well-tested
each copy is; collapsing to one function was the fix, not a new test
asserting the two copies agree.
