# ADR-0003: Specialized agents, not one general-purpose investigator

## Status

Accepted

## Context

The most direct way to build "an AI investigates the incident" is one
agent with every tool available, given a system prompt that says
"investigate thoroughly" and left to decide what to check and in what
order. That's also the design this project's own intro post explicitly
argued against — see the published "Introducing the project" post.

## Alternatives considered

1. **One general-purpose agent** with all six tools (`search_logs`,
   `query_metrics`, `inspect_trace`, `get_deployments`,
   `get_service_topology`, `retrieve_runbook`) available, deciding its own
   investigation strategy per incident.
2. **Seven specialized agents**, each with a narrow role and a narrow tool
   allowlist enforced by `ToolRegistry` (Supervisor, Triage, Logs, Metrics,
   Trace, Deployment, Root Cause, Remediation — see `aic.agents.nodes` and
   ADR-0006's permission matrix).

## Decision

Option 2, implemented exactly as designed: `aic.tools.factory.
build_demo_registry` grants each `AgentName` only the tools its role needs
— the Supervisor gets none at all (it only routes); Logs gets only
`search_logs`; Root Cause gets only `retrieve_runbook`; and so on. This
isn't a documentation convention an agent could ignore — `ToolRegistry.
execute` raises `ToolPermissionError` if an agent asks for a tool outside
its allowlist, checked in tests (`TestDemoRegistryPermissions`).

## Rationale

**Least privilege is enforceable, not just intended.** A single agent with
every tool has no boundary to check — "did it only use the tools relevant
to its actual question" is unauditable after the fact. Seven agents with
disjoint allowlists make "which agent touched which system" a fact the
registry can answer, not a inference from reading transcripts.

**Each agent's prompt stays small and role-specific.** The Root Cause
agent's prompt (`aic.agents.prompts.root_cause`) is entirely about
correlating evidence into ranked hypotheses; it never has to also carry
instructions about how to query traces or what a log level means. A single
general-purpose agent's prompt would need all of that simultaneously,
making every individual instruction easier to dilute or contradict as the
prompt grows.

**Concurrency falls out for free.** Because Logs/Metrics/Trace/Deployment
are separate agents with disjoint responsibilities, they can run as
genuinely concurrent graph branches (ADR-0002) — a single agent
investigating "thoroughly" is inherently sequential, one tool call after
another, with no natural parallelism boundary.

**Failure isolates.** `aic.agents.nodes.investigators` catches an LLM
failure per-agent and degrades to a generic summary without losing that
agent's already-collected evidence (see `tests/agents/
test_llm_failure_handling.py`). A single agent has no such isolation — one
bad tool call or malformed response affects the entire investigation's
context, not one slice of it.

## Consequences

- More upfront structure than one agent: seven prompts, seven node
  functions, a permission matrix to maintain, versus one prompt and one
  loop.
- Cross-cutting reasoning that doesn't fit neatly into one agent's role
  (e.g. "is this actually two separate incidents") has nowhere obvious to
  live yet — not needed for the scenarios this project targets today, but
  a real limitation of a fixed seven-role decomposition versus a single
  agent that could in principle notice anything.
