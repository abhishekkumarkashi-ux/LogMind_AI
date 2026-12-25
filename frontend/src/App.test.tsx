// @vitest-environment jsdom
import { afterEach, expect, test, vi } from "vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import App from "./App";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
function mount() {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <App />
    </QueryClientProvider>,
  );
}

test("probes both paths and retains manual check results", async () => {
  const fetcher = vi.fn(async (path: string) =>
    Response.json(
      path === "/health"
        ? { status: "ok" }
        : { status: "ready", revision: "0001", journal: "wal" },
    ),
  );
  vi.stubGlobal("fetch", fetcher);
  mount();
  expect(screen.getByText("Waiting for results…")).toBeTruthy();
  await screen.findByText("Operational");
  expect(screen.getByText("WAL")).toBeTruthy();
  fireEvent.click(screen.getByText("Run checks"));
  await waitFor(() => expect(screen.getAllByText("Passed")).toHaveLength(4));
  expect(fetcher.mock.calls.map((c) => c[0])).toEqual([
    "/health",
    "/health/ready",
    "/health",
    "/health/ready",
  ]);
});

test("reports a failed migration and rejects HTML fallback", async () => {
  vi.stubGlobal(
    "fetch",
    vi
      .fn()
      .mockResolvedValueOnce(new Response("<html>"))
      .mockResolvedValueOnce(
        Response.json({ status: "unavailable" }, { status: 503 }),
      ),
  );
  mount();
  await screen.findByText("Degraded");
  expect(screen.getByText(/Expected JSON/)).toBeTruthy();
  expect(screen.getByText("503")).toBeTruthy();
});
