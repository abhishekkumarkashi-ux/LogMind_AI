import { useQuery } from "@tanstack/react-query";

interface Monitored {
  id: number;
  last_seen_at: string | null;
  status: "waiting" | "connected" | "stale";
}
export interface Application extends Monitored {
  name: string;
  description: string;
  environment: string;
  language: string;
  framework: string;
}
export interface Service extends Monitored {
  service_name: string;
  service_type: string;
  version: string;
}
export interface Key {
  id: number;
  key_name: string;
  key_prefix: string;
  status: "active" | "expired" | "revoked";
  expires_at: string;
  last_used_at: string | null;
}

export async function request<T>(
  path: string,
  method = "GET",
  body?: object,
  signal?: AbortSignal,
): Promise<T> {
  const response = await fetch("/api/v1/applications" + path, {
    method,
    cache: "no-store",
    credentials: "same-origin",
    headers:
      method === "GET"
        ? {}
        : { "Content-Type": "application/json", "X-LogMind-Request": "1" },
    body: body ? JSON.stringify(body) : undefined,
    signal: signal ?? AbortSignal.timeout(10000),
  });
  if (response.status === 401) {
    window.location.replace("/login");
    throw new Error("Session expired.");
  }
  if (response.status === 204) return undefined as T;
  if (!response.headers.get("content-type")?.includes("application/json"))
    throw new Error("Application API unavailable.");
  const result = await response.json();
  if (!response.ok) throw new Error(result.detail ?? "Request failed.");
  return result;
}

export function useRegistry<T>(user: number, path: string) {
  return useQuery({
    queryKey: ["registry", user, path],
    queryFn: ({ signal }) => request<T>(path, "GET", undefined, signal),
    refetchInterval: 15000,
    retry: false,
  });
}
