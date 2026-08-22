import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { SystemStatusPage } from "./SystemStatusPage";
import { ApiError, api } from "../api/client";

vi.mock("../api/client", async () => {
  const actual = await vi.importActual<typeof import("../api/client")>("../api/client");
  return {
    ...actual,
    api: { getReady: vi.fn(), getHealth: vi.fn() },
  };
});

describe("SystemStatusPage", () => {
  it("shows the API status once the backend responds", async () => {
    vi.mocked(api.getReady).mockResolvedValue({ status: "ready" });

    render(<SystemStatusPage />);

    expect(screen.getByRole("status")).toHaveTextContent("Checking API");
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("API reachable"));
  });

  it("shows an error when the backend is unreachable", async () => {
    vi.mocked(api.getReady).mockRejectedValue(new ApiError(503, "not_ready"));

    render(<SystemStatusPage />);

    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("not_ready"));
  });
});
