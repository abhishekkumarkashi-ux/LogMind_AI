import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, FileText, Play, Plus, RefreshCw, Trash2 } from "lucide-react";
import { Applications } from "./ExplorerFilters";
import { istDate } from "./api/explorer";
import "./dashboard.css";
import "./reports.css";

type Period = "daily" | "weekly" | "monthly";
type ExportFormat = "pdf" | "json" | "csv";

type Report = {
  generated_at: string;
  period: string;
  start: string;
  end: string;
  application_id: number | null;
  scope_label: string;
  logs: {
    total: number;
    errors: number;
    warnings: number;
    critical: number;
    error_rate: number | null;
    average_ms: number | null;
    p95_ms: number | null;
  };
  alerts: { in_period: number; open_now: number; resolved_in_period: number };
  anomalies: { in_period: number; high_severity: number };
  incidents: {
    in_period: number;
    open_now: number;
    resolved_in_period: number;
    verified_solutions: number;
  };
  top_errors: { fingerprint: string; count: number; message: string }[];
  applications: {
    id: number;
    name: string;
    environment: string;
    status: string;
    logs: number;
    errors: number;
  }[];
};

type Schedule = {
  id: number;
  application_id: number | null;
  name: string;
  period: Period;
  format: ExportFormat;
  enabled: boolean;
  created_at: string;
  last_run_at: string | null;
  snapshot_at: string | null;
  next_run_at: string;
};

const formatDate = (value: string) => istDate(value).replace("T", " ") + " IST";

async function reportApi<T>(
  path: string,
  method = "GET",
  data?: object,
  signal?: AbortSignal,
): Promise<T> {
  const res = await fetch("/api/v1/reports" + path, {
    method,
    body: data ? JSON.stringify(data) : undefined,
    headers:
      method === "GET"
        ? {}
        : { "Content-Type": "application/json", "X-LogMind-Request": "1" },
    cache: "no-store",
    signal: signal ?? AbortSignal.timeout(15000),
  });
  if (res.status === 401) {
    window.location.replace("/login");
    throw new Error("Session expired.");
  }
  if (res.status === 204) return undefined as T;
  if (!res.headers.get("content-type")?.includes("application/json"))
    throw new Error("Reports service unavailable.");
  const body = await res.json();
  if (!res.ok) throw new Error(body.detail ?? "Report request failed.");
  return body;
}

export default function Reports({
  user,
  writer,
}: {
  user: number;
  writer: boolean;
}) {
  const cache = useQueryClient();
  const [app, setApp] = useState("");
  const [mode, setMode] = useState<Period | "custom">("weekly");
  const today = istDate(new Date().toISOString()).slice(0, 10);
  const [start, setStart] = useState(today);
  const [end, setEnd] = useState(today);
  const [schedName, setSchedName] = useState("");
  const [schedPeriod, setSchedPeriod] = useState<Period>("weekly");
  const [schedFormat, setSchedFormat] = useState<ExportFormat>("pdf");
  const [runMessage, setRunMessage] = useState("");

  const custom = mode === "custom";
  const validRange =
    !custom ||
    !!(
      start &&
      end &&
      start <= end &&
      Date.parse(end) - Date.parse(start) <= 365 * 86400000
    );

  const params = new URLSearchParams(
    custom ? { start, end } : { period: mode },
  );
  if (app) params.set("application_id", app);

  const preview = useQuery({
    queryKey: ["reports", user, "preview", params.toString()],
    enabled: validRange,
    queryFn: ({ signal }) =>
      reportApi<Report>("/preview?" + params.toString(), "GET", undefined, signal),
    retry: false,
  });

  const schedules = useQuery({
    queryKey: ["reports", user, "schedules"],
    refetchInterval: 30000,
    queryFn: ({ signal }) =>
      reportApi<Schedule[]>("/schedules", "GET", undefined, signal),
    retry: false,
  });

  const invalidate = () =>
    void cache.invalidateQueries({ queryKey: ["reports", user] });

  const create = useMutation({
    mutationFn: () =>
      reportApi<Schedule>("/schedules", "POST", {
        name: schedName,
        application_id: app ? Number(app) : null,
        period: schedPeriod,
        format: schedFormat,
        enabled: true,
      }),
    onSuccess: () => {
      setSchedName("");
      invalidate();
    },
  });

  const toggle = useMutation({
    mutationFn: (s: Schedule) =>
      reportApi<Schedule>(`/schedules/${s.id}`, "PATCH", {
        name: s.name,
        application_id: s.application_id,
        period: s.period,
        format: s.format,
        enabled: !s.enabled,
      }),
    onSuccess: invalidate,
  });

  const remove = useMutation({
    mutationFn: (id: number) => reportApi<void>(`/schedules/${id}`, "DELETE"),
    onSuccess: invalidate,
  });

  const run = useMutation({
    mutationFn: (id: number) =>
      reportApi<{ schedule: Schedule; report: Report }>(
        `/schedules/${id}/run`,
        "POST",
        {},
      ),
    onSuccess: (res) => {
      setRunMessage(
        `Generated "${res.schedule.name}" (${res.report.start} to ${res.report.end} IST).${res.schedule.enabled ? " Next run " + formatDate(res.schedule.next_run_at) + "." : " Automatic runs disabled."}`,
      );
      invalidate();
    },
  });

  const downloadUrl = (fmt: ExportFormat, extra?: URLSearchParams) => {
    const q = new URLSearchParams(extra ?? params);
    q.set("format", fmt);
    return "/api/v1/reports/export?" + q.toString();
  };

  const r = preview.data;

  return (
    <main className="dash registry reports">
      <div className="dash-head">
        <h1>
          <FileText size={24} /> Reports
        </h1>
        <div className="dash-controls">
          <Applications user={user} value={app} change={setApp} refresh />
          <select
            aria-label="Report period"
            value={mode}
            onChange={(e) => setMode(e.target.value as Period | "custom")}
          >
            <option value="daily">Daily (Today IST)</option>
            <option value="weekly">Weekly (7 days)</option>
            <option value="monthly">Monthly (30 days)</option>
            <option value="custom">Custom dates</option>
          </select>
          {custom && (
            <>
              <label>
                From{" "}
                <input
                  type="date"
                  value={start}
                  onChange={(e) => setStart(e.target.value)}
                />
              </label>
              <label>
                To{" "}
                <input
                  type="date"
                  value={end}
                  onChange={(e) => setEnd(e.target.value)}
                />
              </label>
            </>
          )}
          <button
            aria-label="Refresh report"
            disabled={preview.isFetching || !validRange}
            onClick={() => void preview.refetch()}
          >
            <RefreshCw size={16} />
          </button>
        </div>
      </div>

      {!validRange ? (
        <p role="alert">Choose valid dates in order within 366 days.</p>
      ) : preview.error ? (
        <p role="alert">{preview.error.message}</p>
      ) : !r ? (
        <p role="status">Building report preview…</p>
      ) : (
        <>
          <section className="dash-panel">
            <div className="dash-head">
              <div>
                <h2>{r.scope_label}</h2>
                <small>
                  {r.start} to {r.end} IST · Generated {formatDate(r.generated_at)}
                </small>
              </div>
              <div className="reports-downloads">
                {(["pdf", "json", "csv"] as const).map((fmt) => (
                  <a key={fmt} href={downloadUrl(fmt)} download>
                    <Download size={14} /> {fmt.toUpperCase()}
                  </a>
                ))}
              </div>
            </div>
          </section>

          <div className="reports-metrics">
            <article>
              <small>Logs</small>
              <strong>{r.logs.total}</strong>
              <span>
                {r.logs.errors} errors ·{" "}
                {r.logs.error_rate === null ? "—" : `${r.logs.error_rate}%`}
              </span>
            </article>
            <article>
              <small>Alerts</small>
              <strong>{r.alerts.in_period}</strong>
              <span>
                {r.alerts.open_now} open now · {r.alerts.resolved_in_period} resolved
              </span>
            </article>
            <article>
              <small>ML Anomalies</small>
              <strong>{r.anomalies.in_period}</strong>
              <span>{r.anomalies.high_severity} high severity</span>
            </article>
            <article>
              <small>Incidents</small>
              <strong>{r.incidents.in_period}</strong>
              <span>
                {r.incidents.open_now} open · {r.incidents.verified_solutions} verified in period
              </span>
            </article>
          </div>

          <div className="dash-grid">
            <section className="dash-panel">
              <h2>Applications</h2>
              {!r.applications.length ? (
                <p>No applications in selected scope.</p>
              ) : (
                <div className="dash-scroll" tabIndex={0}>
                  <table>
                    <thead>
                      <tr>
                        <th>Application</th>
                        <th>Status</th>
                        <th>Logs</th>
                        <th>Errors</th>
                      </tr>
                    </thead>
                    <tbody>
                      {r.applications.map((a) => (
                        <tr key={a.id}>
                          <td>
                            {a.name} · {a.environment}
                          </td>
                          <td>{a.status}</td>
                          <td>{a.logs}</td>
                          <td>{a.errors}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>

            <section className="dash-panel">
              <h2>Top errors</h2>
              {!r.top_errors.length ? (
                <p>No errors recorded in this period.</p>
              ) : (
                r.top_errors.map((err) => (
                  <div className="dash-error" key={err.fingerprint}>
                    <code title={err.fingerprint}>{err.message}</code>
                    <b>{err.count}</b>
                  </div>
                ))
              )}
            </section>
          </div>
        </>
      )}

      <section className="dash-panel">
        <h2>Scheduled reports</h2>
        <p>
          Automatic runs save the last complete IST day, Monday–Sunday week or
          calendar month. After downtime, only the latest period is saved.
          Run now replaces the saved copy using today, 7 days or 30 days.
          Downloads stay local.
        </p>

        {runMessage && <p role="status">{runMessage}</p>}
        {(create.error || toggle.error || remove.error || run.error) && (
          <p role="alert">
            {(create.error ?? toggle.error ?? remove.error ?? run.error)?.message}
          </p>
        )}

        {writer && (
          <form
            className="reports-form"
            onSubmit={(e) => {
              e.preventDefault();
              create.mutate();
            }}
          >
            <label>
              Schedule name
              <input
                required
                maxLength={80}
                value={schedName}
                onChange={(e) => setSchedName(e.target.value)}
                placeholder="e.g. Weekly SRE summary"
              />
            </label>
            <label>
              Period
              <select
                value={schedPeriod}
                onChange={(e) => setSchedPeriod(e.target.value as Period)}
              >
                <option value="daily">Daily</option>
                <option value="weekly">Weekly</option>
                <option value="monthly">Monthly</option>
              </select>
            </label>
            <label>
              Format
              <select
                value={schedFormat}
                onChange={(e) =>
                  setSchedFormat(e.target.value as ExportFormat)
                }
              >
                <option value="pdf">PDF</option>
                <option value="json">JSON</option>
                <option value="csv">CSV</option>
              </select>
            </label>
            <button aria-pressed="true" disabled={create.isPending}>
              <Plus size={15} /> Create schedule
            </button>
          </form>
        )}

        {schedules.error ? (
          <p role="alert">{schedules.error.message}</p>
        ) : !schedules.data ? (
          <p role="status">Loading schedules…</p>
        ) : !schedules.data.length ? (
          <p>No scheduled reports configured yet.</p>
        ) : (
          schedules.data.map((s) => {
            const q = new URLSearchParams({ period: s.period });
            if (s.application_id !== null)
              q.set("application_id", String(s.application_id));
            return (
              <article className="schedule-row" key={s.id}>
                <div>
                  <strong>{s.name}</strong> · {s.period} ·{" "}
                  {s.format.toUpperCase()} ·{" "}
                  {s.enabled ? "Enabled" : "Disabled"}
                  <small>
                    {s.application_id
                      ? `App #${s.application_id}`
                      : "All applications"}{" "}
                    {s.enabled && `· Next run ${formatDate(s.next_run_at)}`}
                    {s.last_run_at
                      ? ` · Last run ${formatDate(s.last_run_at)}`
                      : ""}
                  </small>
                </div>
                <div className="dash-controls">
                  {s.snapshot_at && (
                    <a href={`/api/v1/reports/schedules/${s.id}/latest`} download>
                      <Download size={14} /> Saved {s.format.toUpperCase()}
                    </a>
                  )}
                  <a href={downloadUrl(s.format, q)} download>
                    <Download size={14} /> Current {s.format.toUpperCase()}
                  </a>
                  {writer && (
                    <>
                      <button
                        disabled={run.isPending}
                        onClick={() => run.mutate(s.id)}
                      >
                        <Play size={14} /> Run now
                      </button>
                      <button
                        disabled={toggle.isPending}
                        onClick={() => toggle.mutate(s)}
                      >
                        {s.enabled ? "Disable" : "Enable"}
                      </button>
                      <button
                        aria-label={`Delete schedule ${s.name}`}
                        disabled={remove.isPending}
                        onClick={() => remove.mutate(s.id)}
                      >
                        <Trash2 size={14} />
                      </button>
                    </>
                  )}
                </div>
              </article>
            );
          })
        )}
      </section>
    </main>
  );
}
