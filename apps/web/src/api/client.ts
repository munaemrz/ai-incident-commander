/**
 * Thin fetch wrapper for the AIC API. Deliberately not a generated OpenAPI
 * client yet — the API surface is still small and changing fast in early
 * phases; typed request/response models are added per-endpoint as
 * `apps/api`'s incident/evidence/hypothesis/action routes land (see
 * docs/build-journal/).
 */

const API_BASE_URL: string = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
    this.name = "ApiError";
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });

  if (!response.ok) {
    const body = await response.text();
    throw new ApiError(response.status, body || response.statusText);
  }

  return (await response.json()) as T;
}

export interface HealthStatus {
  status: string;
}

export interface ReadyStatus {
  status: string;
  reason?: string;
}

export const api = {
  getHealth: () => request<HealthStatus>("/health"),
  getReady: () => request<ReadyStatus>("/ready"),
};
