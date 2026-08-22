# LinkedIn content roadmap

Tracks actual engineering milestones against candidate/published posts.
Follows the work — never the other way around. See `docs/build-journal/`
for the full technical detail behind each entry.

| # | Milestone | Main story | Problem/challenge | Technical lesson | Suggested visual | Status |
|---|---|---|---|---|---|---|
| 1 | Introducing the project | Specialized agents investigate incidents; agents reason, tools execute | — | — | — | published (prior session) |
| 2 | Architecture principle | Separating AI reasoning from deterministic control | — | — | — | published (prior session) |
| 3 | Phase 1: Foundation | A Docker multi-stage build silently broke every installed console script via a stale shebang path | `alembic: not found` despite correct permissions and PATH | `uv`/Python console scripts bake an absolute interpreter path at generation time — copying a venv across directories doesn't rewrite it; multi-stage builds aren't free if the stages don't actually differ | Before/after diagram of the two Dockerfile shapes (see post) | ready for review |
| 4 | Phase 2: Tool/provider layer | Why agents don't get direct infrastructure access — the tool boundary | No real debugging story this phase (mypy caught the one real gap — a loosely-typed dict passed into a Pydantic constructor — before runtime) | Not every tool failure should be handled the same way: unknown-tool/permission/bad-arguments are caller mistakes (raise); timeout/unavailable/unexpected-exception are normal operational outcomes (become a result) | Diagram of ToolRegistry.execute's raise-vs-result branching | folded into a later post — not enough on its own |
| 5 | Phase 3: Agent architecture | Why specialized agents instead of one general-purpose agent | TBD | TBD | TBD | planned |

Phase 2 landed clean — real work (31 passing tests, ADR-0006, a genuine
least-privilege permission matrix), but no story with enough tension to
carry its own post on its own; the "tool boundary" theme is stronger paired
with Phase 3's agent-permission story once agents actually exist to
enforce it against. Only entries with real, implemented work get a "ready"
or "published" status — everything past the current phase is a placeholder
topic, not a commitment to a specific story, since the actual story only
exists once the phase is built.
