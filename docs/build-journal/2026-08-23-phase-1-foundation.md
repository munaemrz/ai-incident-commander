# Phase 1: Foundation

**Date:** 2026-08-23
**Milestone:** Repo scaffold, domain models, FastAPI, Postgres, Docker, basic React app, CI

## Objective

Stand up a real, runnable skeleton: a FastAPI backend backed by Postgres,
the core domain schema (incidents, evidence, hypotheses, remediation
actions, audit events) as both Pydantic and SQLAlchemy models, a minimal
React+TS frontend proving actual connectivity (not a static mock), and CI
that runs all of it. No agent logic yet — this phase is about the
foundation everything else sits on.

## What was implemented

- `apps/api`: FastAPI app factory (`aic.api.app`), `/health` + `/ready`,
  structured logging (`structlog`), settings via `pydantic-settings`, a
  domain exception taxonomy mapped to HTTP responses in one place
  (`aic.api.errors`), OpenTelemetry tracing hook.
- `aic.domain`: `Incident`, `Evidence` (immutable), `RootCauseHypothesis`
  (with a validator rejecting zero cited evidence — see ADR-0004),
  `RemediationAction`, `AuditEvent`, and `InvestigationState` — the
  LangGraph state schema that Phase 3 will actually drive, with
  `Annotated[..., operator.add]` reducer fields for concurrent
  investigation branches.
- `aic.db`: SQLAlchemy 2.x models mirroring the domain, a fixed
  constraint-naming convention, enums stored as `VARCHAR` + `CHECK`
  (`native_enum=False`) rather than Postgres native enums, specifically so
  the same schema works against SQLite for fast unit tests and Postgres for
  everything else. Alembic wired to the app's own `Settings` rather than a
  static URL in `alembic.ini`.
- `apps/web`: Vite + React + TypeScript, ESLint (flat config) +
  TypeScript-strict + Prettier + Vitest + React Testing Library. A
  `SystemStatusPage` that actually calls the backend's `/ready` and renders
  the real result — deliberately not a static placeholder.
- `docker-compose.yml`: Postgres, Redis, API, web — builds and runs
  end-to-end; verified in-browser that the frontend renders "API reachable
  — status: ready" from a real cross-origin call to the containerized
  backend.
- CI (`.github/workflows/ci.yml`): backend lint/format/typecheck/unit-test
  job (no infra needed) plus a separate integration job against a real
  Postgres service container; frontend lint/typecheck/test/build job.

## Architectural decisions

- **ADR-0001**: the backend is one installable package (`aic`) with
  internal module boundaries (`aic.domain`, `aic.tools`, `aic.llm`,
  `aic.agents`, …), not a multi-package workspace, even though the original
  brief's directory sketch (`packages/domain`, `packages/tools`, …) reads
  like the latter. Nothing here has an independent consumer or release
  cadence yet — a real package boundary would be pure bookkeeping tax
  today. Written up with the alternatives actually considered.
- **ADR-0004**: `Evidence` is a first-class, immutable, identified domain
  object, and `RootCauseHypothesis.evidence_ids` is validated non-empty.
  This makes "a hypothesis with zero real evidence" a state the type system
  refuses to construct, not a state good prompting merely discourages.

## Problems encountered (all real, all fixed)

1. **Postgres port collision, twice over.** `docker-compose.yml` originally
   mapped Postgres to the standard `5432:5432`. A native Postgres already
   running on the host machine (bound to `127.0.0.1:5432`) silently won
   over Docker's port mapping — connections landed on the wrong server
   entirely (`role "aic" does not exist`, since the native instance had
   different roles). Remapped to `5433:5432` — which then collided with a
   *second*, unrelated project's own compose stack already using 5433 on
   the same machine. Settled on `5434:5432`. Lesson: "just use the default
   port" is not a safe assumption in a dev environment with other projects
   running; the fix is documented inline in `docker-compose.yml` so the
   next port conflict doesn't require re-deriving this.

2. **Alembic autogenerate connected to the wrong database silently.**
   `alembic/env.py` was wired to read `Settings().database_url`, but
   `pydantic-settings`'s `env_file=".env"` resolves relative to the
   *current working directory at process start*, not the project root —
   so running `alembic` from `apps/api` without a local `.env` there
   silently fell back to the class-default URL (still pointing at the
   now-wrong port). Fixed by symlinking `apps/api/.env -> ../../.env`
   rather than trying to make `pydantic-settings` search multiple
   candidate paths — simpler, and makes the "one root `.env`" mental model
   actually true for host-side tooling.

3. **The real one: a multi-stage Docker build broke every installed
   console script.** The original `Dockerfile` built the venv in a `/build`
   stage and copied `.venv` into a slimmer final stage at `/app`. The
   container ran, but `alembic upgrade head` failed with `alembic: not
   found` — despite the binary existing, being executable, and being on
   `PATH`. Root cause: `uv`-managed console-script shims (`.venv/bin/
   alembic`, etc.) have a shebang line baked to the *absolute path of the
   venv at the moment they were generated* — `#!/build/.venv/bin/python`.
   Copying `.venv` to a new location (`/app`) doesn't rewrite that shebang,
   so the script's own interpreter line pointed at a path that no longer
   existed in the final image — `sh` reports that as "not found," which
   reads exactly like a `PATH` problem and initially sent debugging in the
   wrong direction (checked permissions and `PATH` first; both were fine).
   Fixed by building directly at `/app` in a single stage — there was no
   real size/layer benefit from the split anyway, since both stages were
   already the same slim base image. Verified by inspecting the shebang
   line directly (`head -1 .venv/bin/alembic`) once the "permissions and
   PATH are both fine but it still doesn't run" symptom pointed at
   something odder than a normal packaging miss.

4. **`npm create vite@latest` scaffolded Vite 8, which doesn't work in this
   environment.** Vite 8 defaults to `rolldown-vite` (a Rust-based bundler
   replacing Rollup), and `vitest run` failed at startup with `Cannot find
   native binding … @rolldown/binding-wasm32-wasi` — a known npm
   optional-dependency resolution bug where the wrong platform binary gets
   resolved. Rather than fight a brand-new major version's native-binary
   packaging issues in this sandbox, downgraded to Vite 7.3.6 (stable,
   Rollup-based) and `@vitejs/plugin-react@5.2.0` (the last major
   compatible with Vite 7) and upgraded `vitest` to `4.1.11` to match. This
   is a case where "use the newest scaffold" was the wrong call for a
   project meant to just work for anyone cloning it.

## Trade-offs

- OpenTelemetry tracing is wired into the FastAPI app from day one (per the
  brief's "instrument early" guidance) even though no collector exists yet
  until Phase 6 — it degrades gracefully (logged export retries, no crash),
  which is itself a legitimate design point but does mean local logs are
  noisy with connection-refused retries until then. Documented in the
  README's Limitations section rather than silenced, since silencing it
  would hide a real signal once a collector is actually running.
- The frontend's Phase-1 page is intentionally minimal (a connectivity
  check, not a dashboard) — building UI ahead of the API surface it would
  display would mean building against a contract that doesn't exist yet.

## Tests / results

- Backend: 11 tests passing (9 unit against SQLite, 2 integration against
  real Postgres), `ruff check`, `ruff format --check`, and `mypy --strict`
  all clean.
- Frontend: 2 Vitest tests passing, ESLint clean, `tsc -b --noEmit` clean,
  production build succeeds.
- Full docker-compose stack verified end-to-end in-browser: the React app
  renders a real "API reachable — status: ready" from a live cross-origin
  call to the containerized backend, which itself round-trips through
  containerized Postgres.

## Possible LinkedIn story

The Docker multi-stage shebang bug (#3 above) is a good, concrete
"convincing red herring" debugging story: the symptom (`alembic: not
found`) pointed straight at `PATH` or permissions, both of which checked
out fine, and the actual cause was one directory-name assumption baked
into a generated file at build time. Good pairing with the "why multi-stage
Docker builds aren't free" angle — the split was providing zero actual
benefit here, so the fix was to remove complexity, not add a workaround.
