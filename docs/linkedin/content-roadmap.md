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
| 5 | Phase 3: Agent system | The multi-agent graph running end-to-end against the seeded incident: converges on an evidence-backed hypothesis, produces genuinely ranked multi-hypothesis output on request, terminates cleanly on insufficient evidence, and survives a fully-dead LLM without crashing | Two bugs, same shape: a concurrent-write conflict on a non-reducer `token_usage` field, and a fixed test anchor silently drifting from triage's real-wall-clock time window (both explicit "implicit second source of truth" bugs) | A field can be correct in every single-threaded test and still wrong the moment two graph branches touch it in the same step; two clocks that happen to agree are one refactor away from silently not | Graph topology diagram — Triage → Supervisor → 4 parallel investigators → Aggregate → Root Cause → Remediation, with a dashed bounded-retry loop-back (see post) | **ready for review** |
| 6 | Phase 4: Incident workflow | Real incident API, SSE live progress, persistence — and 60 passing tests didn't stop the API from failing on its literal first real request | Duplicated "wire an investigation together" logic — only one of the two copies was under test; a real Postgres concurrency crash from concurrent agents sharing one DB session; integration tests silently wiping the dev database's own migrated schema | Green tests and a working system are related claims, not the same claim — the fix for two implementations silently drifting apart is deleting one, not testing that they still agree | Sequence diagram: client → POST /investigate (202 immediately) → background graph run streaming SSE events → GET endpoints for final persisted state (see post) | **ready for review** |

See `docs/build-journal/2026-08-23-external-feedback-shaping-phase-3-and-5.md`
for the full detail behind post #4's two commitments,
`docs/build-journal/2026-08-23-phase-3-agent-system.md` for post #5's two
bugs, and `docs/build-journal/2026-08-23-phase-4-incident-workflow.md` for
post #6's three. Only entries with real, implemented work get a "ready" or
"published" status — everything past the current phase is a placeholder
topic, not a commitment to a specific story, since the actual story only
exists once the phase is built.
