# LinkedIn content roadmap

Tracks actual engineering milestones against candidate/published posts.
Follows the work — never the other way around. See `docs/build-journal/`
for the full technical detail behind each entry.

| # | Milestone | Main story | Problem/challenge | Technical lesson | Suggested visual | Status |
|---|---|---|---|---|---|---|
| 1 | Introducing the project | Specialized agents (Triage/Logs/Metrics/Trace/Deployment/Root-Cause/Remediation) investigate incidents; agents reason, tools execute | — | — | — | **published** — got a substantive comment on Root Cause ranking and approval scoping, see #4 |
| 2 | Architecture principle | Separating AI reasoning from deterministic control | — | — | — | published (prior session) |
| 3 | Phase 1: Foundation (Docker bug deep-dive) | A Docker multi-stage build silently broke every installed console script via a stale shebang path | `alembic: not found` despite correct permissions and PATH | `uv`/Python console scripts bake an absolute interpreter path at generation time — copying a venv across directories doesn't rewrite it; multi-stage builds aren't free if the stages don't actually differ | Before/after diagram of the two Dockerfile shapes (see post) | on hold — superseded by #4 for now, keep for a future narrow technical post |
| 4 | Phases 1+2 update, responding to the comment on #1 | Two concrete design commitments made *before* building them, in direct response to a comment: (a) every ranked hypothesis — not just the top one — must carry its own verifiable evidence; (b) approval scope keyed to action class, never incident severity | A commenter correctly named a real failure mode (ranked lists that look evidence-backed but aren't) before Phase 3 existed to have the bug | Writing the constraint down before the easier-but-wrong default gets built is cheaper than reworking it after | The investigation-to-approval pipeline flowchart (rendered earlier this session — gray/purple/coral/amber/teal) | **ready for review** |
| 5 | Phase 3: Agent architecture | Why specialized agents instead of one general-purpose agent, built against the two commitments from #4 | TBD | TBD | TBD | planned |

See `docs/build-journal/2026-08-23-external-feedback-shaping-phase-3-and-5.md`
for the full detail behind post #4's two commitments. Only entries with
real, implemented work get a "ready" or "published" status — everything
past the current phase is a placeholder topic, not a commitment to a
specific story, since the actual story only exists once the phase is
built.
