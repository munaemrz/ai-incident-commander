# LinkedIn content roadmap

Tracks actual engineering milestones against candidate/published posts.
Follows the work — never the other way around. See `docs/build-journal/`
for the full technical detail behind each entry.

| # | Milestone | Main story | Problem/challenge | Technical lesson | Suggested visual | Status |
|---|---|---|---|---|---|---|
| 1 | Introducing the project | Specialized agents investigate incidents; agents reason, tools execute | — | — | — | published (prior session) |
| 2 | Architecture principle | Separating AI reasoning from deterministic control | — | — | — | published (prior session) |
| 3 | Phase 1: Foundation | A Docker multi-stage build silently broke every installed console script via a stale shebang path | `alembic: not found` despite correct permissions and PATH | `uv`/Python console scripts bake an absolute interpreter path at generation time — copying a venv across directories doesn't rewrite it; multi-stage builds aren't free if the stages don't actually differ | Before/after diagram of the two Dockerfile shapes (see post) | ready for review |
| 4 | Phase 2: Tool/provider layer | Why agents don't get direct infrastructure access — the tool boundary | TBD, written after Phase 2 lands | TBD | TBD | planned |
| 5 | Phase 3: Agent architecture | Why specialized agents instead of one general-purpose agent | TBD | TBD | TBD | planned |

Only entries with real, implemented work get a "ready" or "published"
status — everything past the current phase is a placeholder topic, not a
commitment to a specific story, since the actual story only exists once
the phase is built.
