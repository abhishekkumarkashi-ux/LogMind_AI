// @vitest-environment jsdom
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, expect, test, vi } from "vitest";
import { Highlight } from "./Explorer";
import { Applications } from "./ExplorerFilters";
import { istDate, restored } from "./api/explorer";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("highlighting preserves text without interpreting markup", () => {
  const text = "<img src=x onerror=alert(1)> Payment PAYMENT";
  const { container } = render(<Highlight text={text} words={["payment"]} />);
  expect(container.textContent).toBe(text);
  expect(container.querySelector("img")).toBeNull();
  expect(container.querySelectorAll("mark")).toHaveLength(2);
});

test("saved filters preserve numeric zero and IST date boundaries", () => {
  expect(
    restored({ id: 1, name: "cached", filters: { min_ms: 0, level: null } }),
  ).toEqual({ min_ms: "0" });
  expect(istDate("2026-01-31T20:30:00Z")).toEqual("2026-02-01T02:00:00");
});

test("Applications dropdown marks loading state and retries transient failures", async () => {
  const fetcher = vi
    .fn()
    .mockRejectedValueOnce(new Error("transient"))
    .mockResolvedValueOnce(
      Response.json([
        {
          id: 7,
          name: "ML Demo",
          environment: "local",
          status: "waiting",
          last_seen_at: null,
        },
      ]),
    );
  vi.stubGlobal("fetch", fetcher);
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retryDelay: 0 } } })}
    >
      <Applications user={1} value="" single change={() => {}} />
    </QueryClientProvider>,
  );
  const select = screen.getByRole("combobox", { name: "Application" });
  expect(select.getAttribute("aria-busy")).toBe("true");
  expect((select as HTMLSelectElement).disabled).toBe(true);
  await waitFor(() => {
    expect((select as HTMLSelectElement).disabled).toBe(false);
    expect(select.querySelector('option[value="7"]')?.textContent).toBe(
      "ML Demo · local",
    );
  });
  expect(select.getAttribute("aria-busy")).toBe("false");
  expect(fetcher).toHaveBeenCalledTimes(2);
});
