# ADR-0006: A controlled tool layer separates agents from infrastructure

## Status

Accepted

## Context

Agents need to read logs, metrics, traces, deployment history, and
runbooks. The most direct way to get there is for agent code to hold a
Prometheus/Loki/Tempo client (or, once a real LLM is wired in, for the model
itself to be handed API credentials and asked to "figure out the right
query"). That directness is exactly what section 3.A of the project brief
rules out: *"agents reason, tools execute."*

## Alternatives considered

1. **Agents call telemetry backends directly.** Fastest to build; couples
   every agent to specific infrastructure clients and makes "what can this
   agent actually touch" an unanswerable question without reading its code.
2. **A controlled tool layer**: agents only ever see a `ToolRegistry` and
   their own `AgentName`; each tool wraps exactly one `Provider` interface
   (`LogProvider`, `MetricsProvider`, `TraceProvider`, `DeploymentProvider`,
   `RunbookProvider`); the registry enforces which agent may call which
   tool, applies a timeout, and audits every call — success or failure.

## Decision

Option 2. Concretely:

- `aic.tools.providers.base` defines the five provider interfaces as typed
  request/response Pydantic models — no agent or tool ever sees a raw
  Prometheus/Loki/Tempo response shape.
- `aic.tools.catalog` implements the six tools from section 7
  (`search_logs`, `query_metrics`, `inspect_trace`, `get_deployments`,
  `get_service_topology`, `retrieve_runbook`), each converting its
  provider's response into `Evidence` (ADR-0004) — the *only* place that
  translation happens.
- `aic.tools.registry.ToolRegistry.execute` is the only entry point:
  it requires an explicit per-tool `allowed_agents` set at registration
  (no permissive default — an unregistered permission means "no one can
  call this," not "everyone can"), wraps every call in a timeout, and
  emits an audit event regardless of outcome.
- `aic.tools.demo` provides the only concrete providers today — deterministic,
  seeded data (section 8's example incident). Swapping in real
  Prometheus/Loki/Tempo-backed providers later touches only
  `aic.tools.factory`'s provider construction; the registry, tools, and
  every agent that calls them are unaffected.

## Rationale

This gives three things a direct-access design can't:

- **Least privilege is checkable, not just documented.** `ToolRegistry`
  can be asked, in a test, "can the Metrics agent call `get_deployments`?"
  and get a real answer (`ToolPermissionError`), rather than that boundary
  living only in a docstring an agent's prompt might not respect.
- **Timeouts and failures are handled once, correctly, everywhere.** A
  provider hanging or erroring becomes a `ToolResult(status="timeout"|
  "error")` for every tool, not a maybe-handled edge case each tool author
  has to remember. See `ToolRegistry.execute`'s docstring for exactly which
  failures raise (caller/programmer error) vs. which become a result
  (expected operational failure) — the same distinction IronRail's tool
  layer made, applied here for the same reason: an agent reasoning about
  "the metrics backend timed out" needs that as data it can act on, not an
  exception that aborts the whole investigation.
- **A real provider swap is a one-file change.** Because tools depend on
  `LogProvider` etc. (interfaces), not `DemoLogProvider` (a concrete
  class), replacing the demo backend with Prometheus/Loki/Tempo touches
  `aic.tools.factory` and nothing else.

## Consequences

- Every new tool needs a provider interface, a demo implementation, and a
  catalog entry — more upfront ceremony than "just call the API inline,"
  which is the deliberate cost of the boundary this ADR argues for.
- The demo dataset (`aic.tools.demo.scenario`) has to be maintained by hand
  until real telemetry backends exist (Phase 6) — acceptable since it's the
  only way to make "the root cause is discoverable from evidence, not
  hardcoded" (section 8) actually true today.
