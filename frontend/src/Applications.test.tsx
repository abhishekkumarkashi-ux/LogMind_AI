// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, expect, test, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";
import Applications from "./Applications";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function directory(role: "developer" | "viewer") {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <Applications
          user={{ id: 1, role, email: "test@example.org", full_name: "Test" }}
        />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

test("viewers can read application names as text without write controls", async () => {
  const name = "<img src=x onerror=alert(1)>";
  vi.stubGlobal(
    "fetch",
    vi.fn(async () =>
      Response.json([
        {
          id: 1,
          name,
          environment: "local",
          status: "waiting",
          last_seen_at: null,
        },
      ]),
    ),
  );
  directory("viewer");
  await screen.findByText(name);
  expect(document.querySelector("img")).toBeNull();
  expect(screen.queryByText("Register application")).toBeNull();
  expect(screen.getByRole("link").getAttribute("href")).toBe("/applications/1");
});

test("empty owner directory offers registration", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => Response.json([])),
  );
  directory("developer");
  await screen.findByText("No applications yet");
  expect(
    screen.getByRole("button", { name: "Register application" }),
  ).toBeTruthy();
});
