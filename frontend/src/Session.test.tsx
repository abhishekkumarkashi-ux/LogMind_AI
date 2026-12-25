// @vitest-environment jsdom
import { afterEach, expect, test, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import Session from "./Session";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
function mount() {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={["/account"]}>
        <Session />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}
test("unauthenticated requests redirect before displaying account data", async () => {
  const fetcher = vi.fn(async () =>
    Response.json({ detail: "Sign in" }, { status: 401 }),
  );
  vi.stubGlobal("fetch", fetcher);
  mount();
  expect(screen.getByRole("status")).toBeTruthy();
  await screen.findByText("Welcome back");
  expect(screen.queryByText("Account security")).toBeNull();
  fireEvent.click(screen.getByText("Create account"));
  fireEvent.click(
    await screen.findByRole("button", { name: "Create account" }),
  );
  await screen.findByText("Use at least 15 characters.");
  expect(fetcher).toHaveBeenCalledTimes(1);
});
test("network errors offer a retry without rendering protected content", async () => {
  vi.stubGlobal(
    "fetch",
    vi
      .fn()
      .mockRejectedValueOnce(new Error("offline"))
      .mockResolvedValueOnce(
        Response.json({
          id: 1,
          full_name: "Local user",
          email: "test@example.org",
          role: "viewer",
        }),
      ),
  );
  mount();
  fireEvent.click(await screen.findByText("Retry"));
  await screen.findByText("viewer");
  expect(screen.getByText("Local user")).toBeTruthy();
});
