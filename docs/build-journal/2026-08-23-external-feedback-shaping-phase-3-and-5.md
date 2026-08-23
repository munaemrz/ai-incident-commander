# External feedback shaping Phase 3 and Phase 5 design

**Date:** 2026-08-23
**Source:** a comment on the project's introductory LinkedIn post (not yet
implemented — this is a design commitment captured now so it isn't lost
before Phase 3/5 are actually built).

## The feedback

> The Root Cause Agent is where I would spend the most time. A ranked list
> reads like evidence even when it is one model's guess stacked on another
> model's summary, so it helps to carry the raw telemetry reference through
> to the ranking instead of the summarised finding. Then a human can check
> the third cause without re-running the chain. On the approval gate, I
> have had better luck scoping it to the class of action than to severity.
> Read-only always, restart behind a click, anything touching data always
> human. Severity moves during an incident, permissions should not.

Two distinct, concrete critiques. Both are worth acting on, not just
acknowledging.

## 1. Ranked hypotheses need to stay individually verifiable, not just the winner

**The risk being named**: a ranked list of root-cause hypotheses can *look*
evidence-backed while actually being one model's summary of another
model's summary — plausible-sounding, hard to independently check, and
worst for the hypotheses a human is least likely to click into (rank 2, 3,
...).

**Where the current design already helps**: `RootCauseHypothesis.evidence_ids`
(Phase 1) references real `Evidence` objects, each carrying a
`raw_reference` a human can go verify independently of any agent's summary
(ADR-0004). This wasn't built in response to this comment, but it's the
right foundation for it.

**What Phase 3 must actually commit to, that the domain model alone
doesn't guarantee**: the Root Cause agent has to emit *every* hypothesis it
seriously considered as a real `RootCauseHypothesis` — each with its own
`evidence_ids` — not collapse the runners-up into a paragraph of prose
inside the winning hypothesis's `description`. The investigation API has to
expose the full ranked list, not just `hypotheses[0]`. Concretely: a human
reviewing hypothesis #3 in the UI must be able to click through to *its*
cited evidence and *its* raw references, the same as hypothesis #1 —
without re-running anything. This becomes a testable property once Phase 3
lands: an eval scenario should assert that every returned hypothesis (not
just the top one) has non-empty, resolvable `evidence_ids`.

## 2. Approval scope is keyed to action class, not incident severity

**The risk being named**: gating human approval by incident severity means
the approval boundary moves as severity is reassessed mid-incident — a
SEV2 that gets downgraded to SEV3 shouldn't suddenly let something through
that would have required approval five minutes earlier.

**Where the current design already agrees**: `RemediationAction.risk:
ActionRisk` (Phase 1) is a property of the *action* — independent of
`Incident.severity` — action types like rollback/restart/scale each carry
their own risk classification already. That separation was the right call
made for other reasons (least-privilege, section 3.D); this feedback
confirms it's also the right call for this reason, and rules out a version
of Phase 5 that ties approval requirements to severity instead.

**What Phase 5 must actually commit to**: the policy/approval engine gates
on `ActionType`/`ActionRisk`, never on the parent incident's severity —
concretely, matching the suggested tiering: read-only investigation tools
always auto-allowed (no approval concept applies), restart-class actions
get a lightweight one-click approval, anything that touches data always
requires full human approval regardless of how the incident's severity is
currently classified. Worth its own ADR when Phase 5 lands — tentatively
"Approval scope is keyed to action class, not incident severity" —
explicitly citing this feedback as the reason an early "just gate on
severity" version was rejected before it was ever built.

## Why this is captured now, not just remembered

Phase 3 and Phase 5 are still unbuilt. Writing this down now — before
starting either — means the actual implementation gets built against this
constraint from the start, instead of the more natural-but-wrong default
(one summarized "the answer" hypothesis; severity-based gating) getting
built first and needing a rework later.
