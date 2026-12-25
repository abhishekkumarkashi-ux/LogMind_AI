export type Severity = "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
export type IncidentStatus = "OPEN" | "INVESTIGATING" | "MITIGATED" | "RESOLVED";
export type EvidenceKind = "log" | "alert" | "anomaly";

export type EvidenceItem = {
  id: number;
  incident_id: number;
  application_id: number;
  kind: EvidenceKind;
  ref_id: number;
  snapshot: Record<string, string | number | null | undefined>;
  note: string;
  added_by_id: number | null;
  created_at: string;
};

export type IncidentEvent = {
  id: number;
  application_id: number;
  incident_id: number;
  kind: string;
  severity: string;
  message: string;
  actor_id: number | null;
  created_at: string;
};

export type IncidentSummary = {
  id: number;
  application_id: number;
  service_id: number | null;
  title: string;
  summary: string;
  severity: Severity;
  status: IncidentStatus;
  root_cause: string | null;
  resolution: string | null;
  solution_verified: boolean;
  verified_by_id: number | null;
  verified_at: string | null;
  created_by_id: number | null;
  created_at: string;
  updated_at: string;
  resolved_at: string | null;
};

export type IncidentDetail = IncidentSummary & {
  service_name: string | null;
  verified_by_name: string | null;
  evidence: EvidenceItem[];
  events: IncidentEvent[];
};

export type IncidentCounts = {
  active: number;
  resolved: number;
  verified: number;
  latest: IncidentEvent | null;
};

export async function incidentApi<T>(
  path: string,
  method = "GET",
  data?: object,
  signal?: AbortSignal,
): Promise<T> {
  const response = await fetch("/api/v1/incidents" + path, {
    method,
    body: data ? JSON.stringify(data) : undefined,
    headers:
      method === "GET"
        ? {}
        : { "Content-Type": "application/json", "X-LogMind-Request": "1" },
    cache: "no-store",
    signal: signal ?? AbortSignal.timeout(12000),
  });
  if (response.status === 401) {
    window.location.replace("/login");
    throw new Error("Session expired.");
  }
  if (response.status === 204) return undefined as T;
  if (!response.headers.get("content-type")?.includes("application/json"))
    throw new Error("Incident service unavailable.");
  const body = await response.json();
  if (!response.ok) throw new Error(body.detail ?? "Incident request failed.");
  return body;
}
