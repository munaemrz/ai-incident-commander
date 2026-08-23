# Phase 3: Agent system

**Date:** 2026-08-23
**Milestone:** LangGraph investigation graph, 7 specialized agents, MockLLMProvider, evidence aggregation, root-cause hypotheses, remediation proposals

## Objective

Wire Phase 1's domain models and Phase 2's tool layer into an actual
multi-agent investigation: a LangGraph graph that triages an incident,
dispatches specialized investigators concurrently, correlates their
findings into ranked root-cause hypotheses, and proposes (never executes)
a remediation action — built from the start against the two design
commitments captured after feedback on the intro post: every ranked
hypothesis carries its own evidence, and remediation risk is independent
of incident severity.

## What was implemented

- `aic.llm`: `LLMProvider` interface (`generate`/`generate_structured`/
  `healthcheck`), `MockLLMProvider` (dispatches by response-model type to a
  registered handler, with timeout/error injection for testing), and real
  `OpenAIProvider` (Structured Outputs) / `AnthropicProvider` (forced
  tool-use) implementations — wired but unverified against a live key in
  CI, matching the mock-first approach from ADR-0007.
- `aic.agents.schemas`: the LLM-facing structured response models
  (`TriageResult`, `InvestigatorFinding`, `RootCauseAnalysisResult` with
  `HypothesisDraft`, `RemediationProposal`) — deliberately distinct from
  the `aic.domain` models they get validated into.
- `aic.agents.nodes`: eight node functions (`triage`, `supervisor`, four
  investigators sharing a common tool-calling helper, `aggregate`,
  `root_cause`, `remediation`, plus a terminal `insufficient_evidence`
  node), each closing over an `AgentDeps` (tool registry, LLM provider,
  settings, an injectable clock) bound via `functools.partial`.
- `aic.agents.graph`: the compiled `StateGraph` — dynamic conditional
  fan-out from Supervisor to a runtime-decided subset of investigators,
  fan-in via `InvestigationState`'s reducer-annotated fields, a bounded
  retry loop back through Supervisor when Root Cause reports insufficient
  evidence, and a hard terminal path when the iteration cap is hit.
- `aic.agents.demo_reasoning`: the mock's actual "reasoning" for this
  scenario — a deterministic correlation heuristic (deployment timing ×
  error logs × anomalous metrics × slow traces → confidence) that produces
  real, evidence-cited, ranked hypotheses instead of a canned answer. Also
  produces a legitimate secondary hypothesis (a downstream service with its
  own anomalous metrics but no deployment) when there's evidence to
  support one — exercising the "every ranked hypothesis is independently
  checkable" commitment for real.
- ADR-0002 (LangGraph), ADR-0003 (specialized agents), ADR-0005 (LLMs never
  execute remediation).

## Problems encountered (both real, both fixed)

1. **Concurrent branches writing the same non-reducer field crashed the
   graph.** `token_usage` was a plain (non-`Annotated`) field on
   `InvestigationState`, and each node computed
   `state.token_usage + this_call's_usage` and wrote the total back. That's
   fine sequentially — it's wrong the moment two branches run in the same
   LangGraph step: Logs and Metrics both read the same `state.token_usage`
   and each write back their own "total so far," and LangGraph correctly
   refused to guess which write should win
   (`InvalidUpdateError: At key 'token_usage': Can receive only one value
   per step`). Fixed by making `token_usage` a reducer field too
   (`Annotated[TokenUsage, operator.add]`, using the `__add__` already
   defined on `TokenUsage` from Phase 1) and changing every node to return
   only *its own* delta — the reducer does the summing, not the node. The
   general lesson: any field two concurrent branches can both write needs
   a reducer, even one that "looks like" simple last-write-wins bookkeeping
   until it isn't.

2. **A fixed test anchor silently produced zero overlapping evidence.** The
   demo tool providers (Phase 2) take an `anchor` parameter so tests can
   pin "now" to a fixed instant. `triage_node`, though, computed its
   investigation time window from real `datetime.now(UTC)` — correct for
   the actual demo (where providers also default to real "now"), but when
   a test passed a fixed historical `anchor` to the providers *without*
   also fixing the graph's own notion of "now," Triage's window and the
   providers' seeded evidence timestamps stopped overlapping entirely.
   Every investigator legitimately reported "no evidence found" — not a
   crash, just a silently wrong (empty) result, which is a worse kind of
   bug to catch. Fixed by adding an injectable clock (`AgentDeps.now`,
   real wall-clock by default) that `triage_node` and initial-state
   construction call instead of `datetime.now(UTC)` directly, and having
   `build_demo_deps(anchor=...)` pin that same clock to the same anchor it
   hands the providers — one source of truth for "when is now" across the
   whole test, instead of two clocks that happened to agree only when
   nobody pinned either of them.

## Trade-offs

- The Metrics agent checks a fixed set of four metric names per service
  rather than discovering what's actually exported — an honest v1 given
  there's no real metrics backend yet (Phase 6).
- Triage always dispatches all four investigator branches rather than
  reasoning about which ones are relevant to a given incident description
  — the interesting "should Trace even run for this incident" decision is
  deferred; today's value is in the fan-out/fan-in mechanics and the
  bounded retry loop being real and tested, not in Triage's plan being
  clever.
- `EvidenceSourceType.DEPLOYMENT` is reused for both real deployment events
  and topology evidence (from Phase 2), which meant `demo_reasoning`
  needed its own `_is_real_deployment` check (service set + a `version`
  attribute) to tell them apart — noted as a consequence in ADR-0006
  rather than fixed now.

## Tests / results

60 tests passing (up from 31): the LLM mock's dispatch/failure-injection
mechanism, the correlation heuristic in isolation (no evidence → insufficient;
one signal type → lower confidence; three signal types → 0.9; a flat metric
correctly not counted as a signal; a lone anomalous service with no
deployment and no primary hypothesis to contrast against correctly produces
*no* hypothesis rather than an unsupported one), and — the ones that matter
most — full graph runs against the seeded scenario: single-service
investigation converges on the correct cause with a ≥0.6-confidence,
fully evidence-backed hypothesis and a remediation proposal whose risk is
independent of the incident's severity; multi-service investigation
produces two ranked, independently-evidenced, mutually-contradicting
hypotheses; an uninvolved service correctly and cleanly terminates as
`INSUFFICIENT_EVIDENCE` after exactly the configured iteration cap, never
looping forever; and a permanently-failing LLM still lets the graph reach a
clean terminal state, with tools still collecting real evidence throughout.
`ruff`, `ruff format --check`, and `mypy --strict` all clean across `src`
and `tests`.

## Possible LinkedIn story

The `token_usage` reducer bug is a clean, specific example of "concurrency
bugs in agent state don't always look like concurrency bugs" — the fix is
one line (`Annotated[..., operator.add]`), but the *diagnosis* is the
actual lesson: a field can be perfectly correct in every single-threaded
test and still be wrong the moment two graph branches touch it in the same
step, and the error message (`InvalidUpdateError`) points at the symptom
(two values arrived) rather than the cause (this field was never
associated with a merge strategy). Good pairing with the anchor/clock bug
as a "two bugs, same underlying lesson" post: both were caused by an
implicit second source of truth (a second clock, a field with no explicit
merge rule) that worked by coincidence until a test finally split it from
the thing it had quietly been assumed to match.
