// @vitest-environment jsdom
import { render } from "@testing-library/react";
import { expect, test } from "vitest";
import { Highlight } from "./Explorer";
import { istDate, restored } from "./api/explorer";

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
