# ADR-0004: Evidence is a first-class, typed domain object

## Status

Accepted

## Context

The system's core promise is "root-cause hypotheses are evidence-backed, not
fabricated." That promise has to be enforceable in code, not just asked for
in a prompt — an LLM instructed to "always cite evidence" will still,
sometimes, produce a plausible-sounding hypothesis with nothing real behind
it. Something structural has to make that failure mode impossible to
represent, not merely discouraged.

## Alternatives considered

1. **Evidence as free-form text embedded in the hypothesis.** An agent's
   prompt includes retrieved logs/metrics/traces as context, and the
   hypothesis it returns is just a string that (hopefully) references them.
   Simplest to implement; asks the LLM to self-police citation.
2. **Evidence as a typed, identified domain object** (`aic.domain.evidence.
   Evidence`), collected once by a tool call, given a stable `id`, and
   referenced by id from a hypothesis (`evidence_ids: list[UUID]`).

## Decision

Option 2. `Evidence` is its own Pydantic model with a `source_type`,
`timestamp`, `raw_reference` (so a human can independently verify it against
the real source), and `tool_call_id` (so it's traceable to the exact
invocation that produced it). `RootCauseHypothesis.evidence_ids` is
validated to be non-empty — see the `field_validator` in
`aic.domain.hypothesis` — so a hypothesis with zero cited evidence fails to
construct at all; it is not a state the type system allows into the rest of
the pipeline (persistence, API responses, the UI).

## Rationale

Making evidence addressable turns "cite your sources" from a prompting
convention into a structural constraint: the *only* way a hypothesis can
claim support is by referencing an `Evidence.id` that itself has to have
been actually collected and stored. This also directly enables:

- **Auditability** (section 17 of the brief) — every hypothesis's evidence
  trail is a list of ids resolvable back to concrete `Evidence` rows, not a
  paraphrase living only inside a hypothesis's free-text description.
- **The "insufficient evidence" outcome** (section 21) — if a Root Cause
  agent has no `Evidence` objects worth citing, it has nothing to put in
  `evidence_ids`, and the validator itself refuses to let it fabricate a
  hypothesis to fill the gap. The correct behavior (report insufficient
  evidence) is the path of least resistance, not something that has to be
  separately prompted for.
- **Independent verification** — `raw_reference` means a human reviewing a
  hypothesis can go check the actual log query / PromQL expression / trace
  id themselves, rather than trusting the agent's summary of it.

## Consequences

- Every tool that produces evidence must construct real `Evidence` objects
  (not just return a string for the agent to summarize) — this is more
  upfront structure in the tool layer (`aic.tools`) than a "return whatever
  the API gives you" implementation would need.
- `Evidence` is immutable (`model_config = ConfigDict(frozen=True)`) —
  once collected, a piece of evidence doesn't change; a corrected or updated
  observation is new evidence, not a mutation of old evidence. This keeps
  the audit trail honest: nothing already cited by a hypothesis can be
  silently altered out from under it.
