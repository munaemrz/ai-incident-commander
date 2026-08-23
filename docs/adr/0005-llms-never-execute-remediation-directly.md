# ADR-0005: LLMs never execute remediation — only propose it

## Status

Accepted

## Context

Once a Root Cause agent has a confident hypothesis, the tempting next step
is to let the system act on it directly — restart the service, roll back
the deployment. That's exactly the boundary section 3.A of the project
brief draws: *"the LLM should reason about the incident, it should not
control the system."* This ADR is about where, concretely, that boundary
sits in the Remediation agent's implementation.

## Alternatives considered

1. **The Remediation agent calls an execution tool directly** once
   confidence clears some threshold — fastest path to a fully automated
   "self-healing" demo.
2. **The Remediation agent can only construct a `RemediationAction`
   domain object** (`aic.domain.remediation`) with `status=PROPOSED`. No
   tool exists that executes anything. A human approval step — outside the
   LangGraph graph entirely — is the only path from `PROPOSED` to
   `EXECUTING` (Phase 5).

## Decision

Option 2, and it's structural, not a threshold the agent chooses to
respect. `aic.tools.factory.build_demo_registry` grants the Remediation
agent (`AgentName.REMEDIATION`) **no tools at all** — the same
"no allowlist entry means no access" enforcement described in ADR-0006. It
has nothing to call even if a prompt tried to talk it into acting. The
graph itself ends at `remediation → END` (`aic.agents.graph`) — there is no
edge from `remediation` to anything that executes a change.

## Rationale

A confidence threshold inside the agent ("only auto-execute above 0.9") is
still the LLM controlling the system — it just controls it conditionally.
The actual boundary this project argues for has to be enforced by what the
agent *can reach*, not by what it's instructed to decide. Two independent
things back that up here: the tool permission matrix (nothing to call) and
the graph topology (nowhere to route to). Either one being wrong would
still leave the other in place — not a single point of failure resting on
"the prompt says not to."

`RemediationAction.risk` (ADR-0007's build-journal note, and the design
commitment captured after external feedback on the intro post) reinforces
this from a different angle: risk is a property of the action the
Remediation agent proposes, independent of the incident's severity — the
part of this decision a human approver (Phase 5) will actually gate on.

## Consequences

- The current system genuinely cannot demonstrate an end-to-end
  "investigate → auto-fix" demo — that's the intended limitation, not a
  gap to close later.
- Phase 5's executor is a separate, deterministic code path entirely
  outside agent/LLM control — approving a `RemediationAction` triggers
  `aic.remediation`'s executor (not yet built), never anything the
  Remediation agent itself invokes.
