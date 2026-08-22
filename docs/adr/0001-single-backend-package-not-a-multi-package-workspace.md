# ADR-001: A single backend package with internal module boundaries, not a multi-package workspace

## Status

Accepted

## Context

The target architecture calls for distinct concerns — domain models, the
tool/provider layer, the LLM abstraction, the agent graph, telemetry,
persistence, the API — each with a clear, narrow interface to the others.
A common way to express "these are separate concerns" in a monorepo is to
make each one an actual installable package: its own `pyproject.toml`, its
own version, published (even if only locally) and depended on by others via
normal package dependencies. The original project brief's suggested layout
(`packages/agents`, `packages/domain`, `packages/tools`, `packages/telemetry`,
`packages/llm`) reads that way.

## Alternatives considered

1. **A real multi-package workspace** (e.g. a `uv` workspace with five+
   member packages, each independently versioned). This is the "obvious"
   reading of the brief's directory sketch.
2. **A single package with internal subpackages**, where the same boundaries
   (domain, tools, llm, agents, telemetry, db, api) exist as Python modules
   under one `aic/` namespace, enforced by code review and import direction
   rather than by installability.

## Decision

Option 2. `apps/api` is one installable package (`aic`), with
`aic.domain`, `aic.tools`, `aic.llm`, `aic.agents`, `aic.telemetry`,
`aic.db`, `aic.api` as its subpackages.

## Rationale

A real multi-package workspace earns its cost when packages are versioned
and consumed independently — different release cadences, different
external consumers, or a genuine need to swap one implementation without
touching the others' installed versions. None of that is true here: every
subpackage moves in lockstep with every other one, all are consumed by
exactly one thing (this API process), and nothing outside this repository
depends on any of them individually. A workspace would add: five
`pyproject.toml`s to keep in sync, cross-package version pinning to get
right, and an extra layer of "which package does this import come from"
indirection — for zero actual decoupling benefit, since they'd all be
installed from local paths into the same virtualenv regardless.

The architectural signal the brief is actually after — "tools don't leak
into agent code," "the LLM abstraction is swappable," "domain models don't
depend on persistence" — comes from import direction and code review, not
from package boundaries. A subpackage under strict `mypy` and a consistent
"inner layers don't import outer layers" convention gets the same
discipline a workspace would, without the workspace's bookkeeping tax. This
mirrors the standard trade-off documented for "modular monolith vs.
microservices" at the service level; the same reasoning applies one level
down, to packages within a single service.

## Consequences

- Adding a genuinely independent consumer of, say, `aic.tools` later (a
  second service, a published SDK) is the trigger to revisit this — at that
  point a real package boundary earns its cost.
- Import-direction discipline is enforced by convention + code review today,
  not by tooling. If that turns out to be insufficient in practice, adding
  `import-linter` (or similar) to CI is a much smaller change than retrofitting
  a workspace.
