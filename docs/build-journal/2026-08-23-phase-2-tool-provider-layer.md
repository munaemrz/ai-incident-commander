# Phase 2: Tool/provider layer

**Date:** 2026-08-23
**Milestone:** Typed tools, provider interfaces, mock telemetry providers, audit logging, tests

## Objective

Build the boundary that keeps agents (Phase 3) from ever touching
infrastructure directly: a controlled tool layer where every capability is
typed, permission-checked per agent, timed out, and audited — regardless of
whether it succeeds.

## What was implemented

- `aic.tools.providers.base`: five provider interfaces (`LogProvider`,
  `MetricsProvider`, `TraceProvider`, `DeploymentProvider`,
  `RunbookProvider`), each with typed Pydantic request/response models.
- `aic.tools.base` + `aic.tools.registry`: `Tool` ABC, `ToolContext`,
  `ToolResult`, and `ToolRegistry.execute` — the single entry point every
  tool call goes through. Enforces: tool exists (else `ToolNotFoundError`),
  agent is on the tool's allowlist (else `ToolPermissionError`), arguments
  validate against the tool's input schema (else `ToolValidationError`) —
  all three are raised, since they're caller/programmer mistakes. A slow or
  unavailable provider, or even a bug inside a tool, becomes a
  `ToolResult(status="timeout"|"error")` instead — those are normal
  operational outcomes an agent needs to reason about, not crashes.
- `aic.tools.catalog`: the six concrete tools from section 7 —
  `search_logs`, `query_metrics`, `inspect_trace`, `get_deployments`,
  `get_service_topology`, `retrieve_runbook` — each translating its
  provider's response into `Evidence` (the same domain object from Phase 1).
- `aic.tools.demo`: a deterministic seeded dataset (`scenario.py`) and demo
  provider implementations. Encodes the section-8 incident mechanically — a
  checkout-service deployment shrinks its DB connection pool at a fixed
  offset before "now," and every metric/log/trace series is a function of
  elapsed time since that deployment — without any code path stating "the
  root cause is X." Correlating deployment timing with the metric/log/trace
  changes is left for Phase 3's Root Cause agent to actually do.
- `aic.audit.service`: `AuditSink` protocol, `InMemoryAuditSink` (tests),
  `DbAuditSink` (persists to the `audit_events` table already migrated in
  Phase 1).
- `aic.tools.factory.build_demo_registry`: wires the demo providers into a
  `ToolRegistry` with the actual least-privilege matrix — e.g. only the
  Metrics agent can call `query_metrics`; the Supervisor gets no tool
  access at all, since it only routes.
- ADR-0006: why the tool layer exists as a hard boundary, alternatives
  considered, and the raise-vs-result failure split.

## Problems encountered

Smaller phase, no debugging war stories on the level of Phase 1's Docker
bug — most of the actual iteration was mypy `--strict` catching real
type-safety gaps, not runtime bugs:

- Passed a `dict[str, object]` (deployment fields) through `**kwargs` into
  a Pydantic model constructor — mypy correctly refused to accept
  `object`-typed values against fields typed `str`/`datetime`. Fixed by
  having `scenario.deployment_events()` construct and return real
  `DeploymentEvent` objects directly instead of passing loosely-typed dicts
  around — simpler and caught a real "this could silently accept the wrong
  shape" gap before it existed at runtime.

## Trade-offs

- The demo dataset is hand-maintained Python, not real telemetry — it has
  to correlate correctly by construction (deployment offset, then a phase
  function every metric/log/trace reads from) rather than emerging from
  real system behavior. Necessary until Phase 6's actual instrumented demo
  services exist, and deliberately built so *nothing* states the
  conclusion directly — only the underlying mechanism.
- `get_service_topology` is classified as `EvidenceSourceType.DEPLOYMENT`
  evidence rather than a new source type, since it comes from the same
  `DeploymentProvider` and no existing type fit better. Revisit if a real
  topology source (e.g. a service-mesh API) ends up wanting its own
  category.

## Tests / results

31 unit tests passing (up from 9): permission enforcement, the
raise-vs-result split (timeout, provider-unavailable, and an unexpected
exception all become results; unknown-tool/permission/validation all
raise), audit emission on every outcome, and demo-provider correctness
(latency rises only on checkout-service and only after the deployment
time; an unrelated service stays flat; logs/traces show the same
correlation). `ruff`, `ruff format --check`, and `mypy --strict` clean
across `src` and `tests`. Integration suite (2 tests, real Postgres)
unaffected and still passing.

## Possible LinkedIn story

The raise-vs-result design (`ToolNotFoundError`/`ToolPermissionError`/
`ToolValidationError` raise; timeout/unavailable/unexpected-exception all
become a `ToolResult`) is a clean, explainable example of "not every
failure should be handled the same way" — pairs well with a short post on
why an agent reasoning about an unavailable metrics backend needs that as
data, not an exception that kills the whole investigation.
