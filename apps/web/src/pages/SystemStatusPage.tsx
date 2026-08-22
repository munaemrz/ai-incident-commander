import { useEffect, useState } from "react";
import { api, ApiError, type ReadyStatus } from "../api/client";

type LoadState =
  { kind: "loading" } | { kind: "ready"; data: ReadyStatus } | { kind: "error"; message: string };

/**
 * Phase-1 placeholder: proves the frontend can actually reach the backend
 * (via `/ready`, which itself round-trips through Postgres) rather than
 * shipping a static page with no wiring behind it. The real incident
 * dashboard replaces this in a later phase — see docs/build-journal/.
 */
export function SystemStatusPage(): React.JSX.Element {
  const [state, setState] = useState<LoadState>({ kind: "loading" });

  useEffect(() => {
    let cancelled = false;

    api
      .getReady()
      .then((data) => {
        if (!cancelled) setState({ kind: "ready", data });
      })
      .catch((error: unknown) => {
        if (cancelled) return;
        const message = error instanceof ApiError ? error.message : "Network error";
        setState({ kind: "error", message });
      });

    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <main className="status-page">
      <h1>AI Incident Commander</h1>
      <p className="tagline">
        Specialized agents investigate incidents across logs, metrics, traces and deployments —
        evidence-backed hypotheses, human-approved remediation.
      </p>

      <section aria-label="backend connectivity" className="status-card">
        <h2>Backend connectivity</h2>
        {state.kind === "loading" && <p role="status">Checking API…</p>}
        {state.kind === "ready" && (
          <p role="status" className="status-ok">
            API reachable — status: <strong>{state.data.status}</strong>
          </p>
        )}
        {state.kind === "error" && (
          <p role="alert" className="status-error">
            Cannot reach the API: {state.message}
          </p>
        )}
      </section>
    </main>
  );
}
