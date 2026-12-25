import { useQuery } from "@tanstack/react-query";
import { useState, useEffect, useRef } from "react";
import { Bell, X } from "lucide-react";
import "./alerts.css";

export type Notice = {
  id: number;
  kind: string;
  alert_id: number;
  created_at: string;
  message: string;
  application_id: number;
  severity: string;
};
type Summary = { active: number; latest: Notice | null; degraded: boolean };
export async function alertApi<T>(
  path: string,
  method = "GET",
  data?: object,
  signal?: AbortSignal,
): Promise<T> {
  const response = await fetch("/api/v1/alerts" + path, {
    method,
    body: data ? JSON.stringify(data) : undefined,
    headers: data
      ? { "Content-Type": "application/json", "X-LogMind-Request": "1" }
      : {},
    cache: "no-store",
    signal: signal ?? AbortSignal.timeout(12000),
  });
  if (response.status === 401) window.location.replace("/login");
  if (!response.headers.get("content-type")?.includes("application/json"))
    throw Error("Alert service unavailable.");
  const body = await response.json();
  if (!response.ok) throw Error(body.detail ?? "Alert request failed.");
  return body;
}
function useSummary(user: number, app: string) {
  return useQuery({
    queryKey: ["alerts", user, "summary", app],
    queryFn: ({ signal }) =>
      alertApi<Summary>(
        "/summary" + (app ? "?application_id=" + app : ""),
        "GET",
        undefined,
        signal,
      ),
    refetchInterval: 5000,
    retry: false,
  });
}
export function AlertBanner({ user, app }: { user: number; app: string }) {
  const { data, error } = useSummary(user, app);
  return (
    <a
      className="alert-banner"
      href={"/alerts" + (app ? "?application_id=" + app : "")}
    >
      <Bell size={16} />
      {error ? (
        "Alert service unavailable"
      ) : data ? (
        <>
          <strong>{data.active} active alerts</strong>
          {data.degraded ? (
            "Evaluation delayed"
          ) : data.latest ? (
            <span>
              {data.latest.kind} · {data.latest.message}
            </span>
          ) : null}
        </>
      ) : (
        "Checking alerts…"
      )}
      <b>View alerts →</b>
    </a>
  );
}

export default function AlertNotice({ user }: { user: number }) {
  const { data } = useSummary(user, "");
  const last = useRef<number | null>(null);
  const [notice, show] = useState<Notice>();
  useEffect(() => {
    if (!data) return;
    const item = data.latest;
    const previous = last.current;
    last.current = item?.id ?? 0;
    if (!item || previous === null || item.id <= previous) return;
    show(item);
    const timer = window.setTimeout(() => show(undefined), 8000);
    return () => window.clearTimeout(timer);
  }, [data]);
  return notice ? (
    <div className="alert-toast" role="status">
      <a href={"/alerts?application_id=" + notice.application_id}>
        <strong>
          {notice.kind} · {notice.severity}
        </strong>
        {notice.message}
      </a>
      <button aria-label="Dismiss notification" onClick={() => show(undefined)}>
        <X size={16} />
      </button>
    </div>
  ) : null;
}
