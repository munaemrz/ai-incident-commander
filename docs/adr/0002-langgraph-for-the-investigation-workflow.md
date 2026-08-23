# ADR-0002: LangGraph for the investigation workflow

## Status

Accepted

## Context

An investigation has real control flow that a simple "call the LLM once,
get an answer" loop can't express: Triage has to run before anything else;
Logs/Metrics/Trace/Deployment can run concurrently once Triage decides
which of them are relevant; their results have to converge before Root
Cause can run; and Root Cause needs to be able to say "not enough evidence,
investigate more" and route back into another pass — bounded, so that
doesn't become an infinite loop (section 4 of the project brief).

## Alternatives considered

1. **A hand-rolled orchestration loop** — a Python function/state machine
   calling agents in sequence, with manual `asyncio.gather` for the
   concurrent branches and manual bookkeeping for the retry-with-wider-
   window path.
2. **LangGraph** — model the investigation as a graph: nodes are agents,
   edges are control flow, a shared typed state (`InvestigationState`)
   flows through and accumulates via reducers on the fields that need to
   merge across concurrent branches.

## Decision

LangGraph (`aic.agents.graph`). Concretely: a `StateGraph` over
`InvestigationState` itself (the Pydantic model from Phase 1, unchanged) —
`Triage → Supervisor →` a **dynamic subset** of
`{Logs, Metrics, Trace, Deployment}` (decided per run by
`investigation_plan.branches`, via a conditional edge whose routing
function returns a list of node names) `→ Aggregate → Root Cause →`
either `Remediation → END`, back to `Supervisor` (bounded by
`max_investigation_iterations`), or `Insufficient Evidence → END`.

## Rationale

The specific feature that made this an easy call, not just a "use the
trendy framework" one: LangGraph's conditional edges can fan out to a
*list* of next nodes, and `InvestigationState`'s `Annotated[list[X],
operator.add]` reducer fields (`evidence`, `tool_results`, `agent_history`)
merge automatically when those parallel branches converge back to
`aggregate`. A hand-rolled version of this — dynamic concurrent fan-out
sized to a runtime-decided subset, correct merge semantics, plus a bounded
retry loop — is a small, well-known distributed-systems problem to get
subtly wrong (partial merges, a branch's results silently dropped, an
off-by-one in the loop bound). LangGraph makes the concurrency and the loop
structural, checked against a schema, rather than something re-derived by
hand in this codebase.

The other real benefit: because the graph's state *is* the same
`InvestigationState` domain model everything else in the system already
uses (not a LangGraph-specific state shape translated at the boundary),
`graph.ainvoke()`'s result is directly `InvestigationState.model_validate(...)`
— no adapter layer between "what the graph produced" and "what the rest of
the system understands."

## Consequences

- LangGraph's own `recursion_limit` (a generic safety net, not aware of
  this graph's semantics) has to be set generously enough that our own
  `max_investigation_iterations` check fires first — see the comment in
  `aic.agents.graph` for the actual numbers and why.
- Every node function's dependencies (`ToolRegistry`, `LLMProvider`,
  `Settings`, an injectable clock) are bound via `functools.partial`
  closures at graph-build time rather than LangGraph's `config`/
  `configurable` mechanism — simpler for dependencies that never change
  mid-run, at the cost of not using a LangGraph-native pattern some
  readers familiar with the framework might expect.
