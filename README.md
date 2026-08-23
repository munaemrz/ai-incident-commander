# AI Incident Commander

Specialized AI agents investigate production incidents — correlating logs,
metrics, traces, and deployment events — to produce evidence-backed
root-cause hypotheses and recommend remediation. Remediation only ever
executes after a human approves it.

> **Status: early foundation.** This repository is being built in public,
> phase by phase (see [docs/build-journal/](docs/build-journal/) for what's
> actually landed and when). What's described below as "working" has been
> run and verified; what's on the [roadmap](#roadmap) has not been built
> yet. This section will expand as each phase lands — it does not describe
> aspirational functionality.

## Why this exists

Incident response is exactly the kind of task LLMs are good at *reasoning*
about — correlating disparate signals, forming hypotheses, explaining
trade-offs — and exactly the kind of task they should not be trusted to
*act* on unsupervised. Restarting a service or rolling back a deployment
based on a hallucinated root cause is a worse outcome than the incident
itself. This project is an exploration of where that line should sit, built
as a real, runnable system rather than a diagram.

## Core principles

- **The LLM reasons about the incident. It does not control the system.**
  Every external operation goes through a typed, permission-controlled tool
  — never a shell command, never direct infrastructure access.
- **Evidence before conclusions.** A root-cause hypothesis is a domain
  object that must cite the evidence it's based on — see
  [ADR-0004](docs/adr/0004-evidence-as-a-first-class-domain-object.md). An
  unsupported hypothesis isn't a state the system can represent, not just
  one it's discouraged from producing.
- **Human-in-the-loop for anything that changes production.** Read-only
  investigation can run autonomously; remediation is a *recommendation*
  that sits in `PENDING_APPROVAL` until an authorized human decides.
- **Least privilege.** Each agent gets only the tools its role needs.
- **Auditability.** Significant decisions and actions are recorded, not
  reconstructed after the fact from application logs.

## Architecture (target)

```
Telemetry → Evidence → Specialized Agents → Root Cause Hypotheses
          → Recommended Actions → Human Approval → Controlled Execution
```

- **Backend**: Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.x (async),
  Alembic, PostgreSQL, Redis.
- **Agent orchestration**: LangGraph — a supervisor plus specialized
  Triage/Logs/Metrics/Trace/Deployment/Root-Cause/Remediation agents. *(Not
  yet implemented — see roadmap.)*
- **Frontend**: React + TypeScript + Vite.
- **Observability**: OpenTelemetry, with a local Prometheus/Loki/Tempo
  stack for the demo telemetry. *(Not yet implemented — see roadmap.)*

See [docs/adr/](docs/adr/) for the reasoning behind non-obvious structural
choices — e.g. why the backend is one package with internal module
boundaries rather than a multi-package workspace
([ADR-0001](docs/adr/0001-single-backend-package-not-a-multi-package-workspace.md)).

## What's actually running today

- A FastAPI backend (`apps/api`) with `/health` and `/ready` (the latter
  round-trips through Postgres), structured logging, CORS, and an
  OpenTelemetry hook (spans export if a collector is present; degrades
  silently if not — no collector is wired up yet).
- The core domain schema, both as Pydantic models (`aic.domain`) and as
  SQLAlchemy tables applied via Alembic: incidents, investigations,
  evidence, hypotheses, remediation actions, users, audit events.
- A React + TypeScript app (`apps/web`) that renders a status page proving
  real (not mocked) connectivity to the backend.
- A docker-compose stack (Postgres, Redis, API, web) that builds and runs
  end-to-end.
- A controlled tool layer (`aic.tools`) implementing all six investigation
  tools from the target architecture — `search_logs`, `query_metrics`,
  `inspect_trace`, `get_deployments`, `get_service_topology`,
  `retrieve_runbook` — each behind a typed `Provider` interface, enforced
  by a `ToolRegistry` with per-agent least-privilege permissions, timeouts,
  and audit logging on every call (success or failure). See
  [ADR-0006](docs/adr/0006-controlled-tool-layer-separates-agents-from-infrastructure.md).
- A deterministic demo dataset (`aic.tools.demo`) seeding the section-8
  incident scenario — a checkout-service deployment that shrinks its DB
  connection pool, correlated across logs/metrics/traces/deployments
  without the root cause being asserted anywhere in code.
- **A real multi-agent investigation graph** (`aic.agents`, LangGraph —
  [ADR-0002](docs/adr/0002-langgraph-for-the-investigation-workflow.md)):
  Supervisor + Triage/Logs/Metrics/Trace/Deployment/Root-Cause/Remediation
  agents ([ADR-0003](docs/adr/0003-specialized-agents-not-one-general-purpose-agent.md)),
  running against the seeded incident end-to-end with `MockLLMProvider` —
  no paid API key needed. It genuinely investigates: given the checkout
  incident, it collects real evidence through the Phase 2 tool layer,
  correlates deployment timing against metric/log/trace anomalies, and
  produces a ranked, evidence-cited hypothesis (every hypothesis, not just
  the top one — see the build journal). Real `OpenAIProvider`/
  `AnthropicProvider` implementations exist and are wired
  ([ADR-0007](docs/adr/0007-llm-provider-abstraction-mock-first.md)) but
  unverified against a live key by CI.
  Remediation only ever *proposes* an action
  ([ADR-0005](docs/adr/0005-llms-never-execute-remediation-directly.md)) —
  it has no tools and the graph has no edge that executes anything.
- An "insufficient evidence" path that actually terminates cleanly (bounded
  by `max_investigation_iterations`, tested) instead of hallucinating a
  cause when there isn't one to find, and graceful degradation when the
  LLM itself fails (timeout/malformed output) — tested against the real
  graph, not just in isolation.
- **A real incident API and lifecycle**: `POST/GET /api/v1/incidents`,
  `POST .../investigate` (runs the graph as a background task —
  [ADR-0008](docs/adr/0008-in-process-background-tasks-not-celery.md)),
  `GET .../evidence|hypotheses|actions`, `GET .../events` for live
  progress over Server-Sent Events, and `GET /api/v1/audit-events`.
  Investigation results persist to Postgres with optimistic locking on the
  incident record. Verified against real Postgres and Redis, not just
  SQLite — created an incident over HTTP, watched the full SSE event
  stream live, and confirmed the persisted, evidence-linked results
  afterward (see the build journal for the two real bugs this surfaced
  that 60 passing tests hadn't).
- Unit, integration, and end-to-end tests (71 total) for all of the above,
  running in CI.

## Quick start

Requires Docker, Python 3.12+, Node 20+ (20.19+/22.12+ recommended — Vite
warns below that on older 20.x patch versions, though it still runs).

```bash
git clone https://github.com/<you>/ai-incident-commander.git
cd ai-incident-commander
make setup       # .env, backend deps, Postgres+Redis up, migrations
make dev         # API with --reload, at http://127.0.0.1:8000/docs
```

Or the fully containerized stack:

```bash
cp .env.example .env
docker compose up -d --build
curl http://localhost:8001/health
open http://localhost:5173      # frontend
```

> **Ports**: the compose stack maps Postgres to host `5434` and the API to
> host `8001` (not 5432/8000) — see the comments in `docker-compose.yml` for
> why (a native Postgres and a sibling project both had reasonable claims
> on the obvious ports on the machine this was developed on; your own setup
> may not need this, but the mapping is left as-is for reproducibility).

## API examples

```bash
# Create an incident
curl -s -X POST http://localhost:8001/api/v1/incidents \
  -H 'Content-Type: application/json' \
  -d '{"title":"Checkout latency spike","severity":"sev2","affected_services":["checkout-service"]}'
# -> {"id": "...", "status": "open", ...}

# Start investigating (runs in the background; returns immediately)
curl -s -X POST http://localhost:8001/api/v1/incidents/<id>/investigate
# -> {"investigation_id": "...", "status": "pending"}

# Watch it happen live (Server-Sent Events)
curl -N http://localhost:8001/api/v1/incidents/<id>/events

# Once it's done — evidence-backed, ranked hypotheses and any recommended action
curl -s http://localhost:8001/api/v1/incidents/<id>/hypotheses | python3 -m json.tool
curl -s http://localhost:8001/api/v1/incidents/<id>/actions | python3 -m json.tool
```

Full interactive docs (OpenAPI/Swagger) are at `/docs` whenever the API is
running.

**Known limitation**: every investigation currently runs against the
Phase 2 demo dataset — there's no real telemetry backend yet (Phase 6).
`affected_services: ["checkout-service"]` finds the seeded incident;
naming an unrelated service correctly returns "insufficient evidence,"
not because nothing is wrong, but because there's nowhere real to look
yet.

## Configuration

See [.env.example](.env.example) for every environment variable, with
inline comments. Nothing in it is a real secret.

## Testing

```bash
make test-unit          # backend unit tests — no infrastructure required
make docker-up          # start Postgres + Redis, for the next one:
make test-integration   # backend integration tests — real Postgres
make check               # lint + typecheck + unit tests (what CI runs)
```

Frontend:

```bash
cd apps/web
npm run lint && npm run typecheck && npm run test -- --run && npm run build
```

## Roadmap

Being built in phases; see [docs/build-journal/](docs/build-journal/) for
progress notes as they land:

1. ~~Foundation~~ — repo structure, domain models, FastAPI, Postgres,
   Docker, basic React app, CI. **(done)**
2. ~~Tool/provider layer~~ — typed tools, mock telemetry providers, audit
   logging. **(done)**
3. ~~Agent system~~ — LangGraph state, supervisor, specialized agents,
   evidence aggregation, root-cause hypotheses, mock LLM provider.
   **(done)**
4. ~~Incident workflow~~ — creation, investigation lifecycle, real-time
   updates, persistence. **(done)**
5. Human approval — remediation recommendations, approval workflow, RBAC,
   simulated executor.
6. Demo telemetry — instrumented demo microservices, OTel stack, failure
   injection.
7. Frontend — full incident dashboard, evidence explorer, hypothesis
   display, approval UI.
8. Evaluations — incident scenarios, evaluation runner and metrics.
9. Full documentation pass (this README included).

## Limitations

Beyond "not yet built" (see roadmap): no auth/RBAC is enforced yet (Phase
5), no rate limiting, and the OpenTelemetry span exporter will log
connection-refused retries locally until Phase 6 wires up a collector — this
is expected, not a bug. Investigation results (evidence/hypotheses/
actions) persist only once an investigation finishes, not incrementally —
a client not connected to the SSE stream while it runs sees nothing until
it's done, and the stream itself has no reconnect/replay, so connecting
after completion shows nothing further either; use the GET endpoints for
final results in that case. `agent_history` (the human-readable per-agent
narrative) is visible live over SSE and reconstructable from
`/api/v1/audit-events`, but isn't stored as its own queryable timeline.

## License

[MIT](LICENSE)
