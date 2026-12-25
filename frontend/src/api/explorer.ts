export type Filters = Record<string, string>;
export interface Saved {
  id: number;
  name: string;
  filters: Record<string, string | number | null>;
}
export interface Hit {
  id: number;
  application_id: number;
  application_name: string;
  environment: string;
  service: string | null;
  event_id: string;
  level: string;
  timestamp: string;
  received_at: string;
  message: string;
  fingerprint: string | null;
  response_time_ms: number | null;
  status_code: number | null;
  trace_id: string | null;
  request_id: string | null;
}
export interface Page {
  items: Hit[];
  next_cursor: string | null;
  keywords: string[];
  engine: "fts5" | "like";
}
export interface Detail extends Hit {
  metadata: Record<string, unknown>;
  normalized_message: string | null;
  source: string | null;
  stack_trace: string | null;
  error_type: string | null;
  span_id: string | null;
}

export async function explorerApi<T>(
  path: string,
  signal?: AbortSignal,
  method = "GET",
  body?: object,
): Promise<T> {
  const response = await fetch("/api/v1/logs" + path, {
    method,
    signal: signal ?? AbortSignal.timeout(15000),
    cache: "no-store",
    headers:
      method === "GET"
        ? {}
        : { "Content-Type": "application/json", "X-LogMind-Request": "1" },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (response.status === 401) {
    window.location.replace("/login");
    throw new Error("Session expired.");
  }
  if (response.status === 204) return undefined as T;
  if (!response.headers.get("content-type")?.includes("application/json"))
    throw new Error("The log service is unavailable.");
  const value = await response.json();
  if (response.status === 422 && value.errors)
    throw new Error(
      "Check your filters. Use 1–12 search words, valid IDs and ordered ranges.",
    );
  if (!response.ok) throw new Error(value.detail || "Unable to load logs.");
  return value;
}

export function clean(filters: Filters) {
  return Object.fromEntries(
    Object.entries(filters)
      .filter(([, v]) => v.trim())
      .map(([key, v]) => [key, v.trim()]),
  ) as Filters;
}
export function restored(saved: Saved): Filters {
  return Object.fromEntries(
    Object.entries(saved.filters)
      .filter(([, v]) => v !== null)
      .map(([k, v]) => [k, String(v)]),
  );
}
export function istDate(value: string) {
  return value
    ? new Date(new Date(value).getTime() + 330 * 60000)
        .toISOString()
        .slice(0, 19)
    : "";
}
export const clock = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Asia/Kolkata",
  dateStyle: "medium",
  timeStyle: "medium",
});
export const defaults: Filters = { sort: "timestamp", order: "desc" };
