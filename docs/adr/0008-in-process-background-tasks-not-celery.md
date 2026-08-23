# ADR-0008: In-process background tasks for investigations, not Celery

## Status

Accepted

## Context

An investigation takes longer than an HTTP request should block for —
several tool calls and LLM calls across multiple agents. `POST
/api/v1/incidents/{id}/investigate` has to return quickly and let the
investigation continue after the response, with live progress delivered
separately (SSE — ADR-0002's graph streamed via `astream`).

## Alternatives considered

1. **Celery + Redis as a task queue.** The standard answer to "a request
   shouldn't block on slow work" — a broker, worker processes, retries,
   the works.
2. **FastAPI's `BackgroundTasks`**, running the investigation as a plain
   `asyncio` coroutine within the same process, after the response is
   sent.

## Decision

Option 2. `aic.orchestration.InvestigationRunner.run` is scheduled via
`background_tasks.add_task(runner.run, incident_id, investigation_id)` in
the `/investigate` route. No Celery dependency exists in this project.

## Rationale

A task queue earns its cost when work needs to survive the API process
dying, be retried by a separate worker fleet, or be distributed across
machines. None of that is true here yet: one API process, investigations
that complete in seconds to a couple of minutes at most (bounded by
`max_investigation_iterations`), and no requirement that an investigation
survive a process restart mid-run — if the process restarts, an
in-progress investigation is lost and would need to be re-triggered, which
is an acceptable v1 trade-off given nothing yet depends on investigations
surviving deploys.

`asyncio.create_task` (unmanaged, no lifecycle hook) was also considered
and rejected in favor of `BackgroundTasks` specifically: Starlette runs
`BackgroundTasks` to completion as part of finishing the ASGI response
cycle, which is what makes `tests/e2e` able to assert on results
immediately after a synchronous `TestClient.post(...)/investigate` call
returns, with no polling or sleeping — a real, if secondary, benefit of
picking the framework-native mechanism over a bare `create_task` that
would detach from the request/response lifecycle entirely.

## Consequences

- No investigation-level retry, dead-letter queue, or cross-process
  distribution — an investigation that crashes the process it's running in
  is simply lost (still ends up correctly `FAILED` in the DB if the
  failure happens *inside* `InvestigationRunner.run`'s own try/except;
  only a full process crash loses it).
- Revisit once a specific, real trigger exists — investigations taking
  long enough to threaten request-worker exhaustion, or a genuine need for
  investigations to survive a redeploy — not preemptively.
