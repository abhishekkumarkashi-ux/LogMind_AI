import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  Clock3,
  Layers,
  Logs,
  RefreshCw,
  TriangleAlert,
} from "lucide-react";
import {
  ResponsiveContainer,
  ComposedChart,
  CartesianGrid,
  XAxis,
  YAxis,
  Tooltip,
  Bar,
  Line,
} from "recharts";
import { Applications } from "./ExplorerFilters";
import { istDate } from "./api/explorer";
import { AlertBanner } from "./AlertNotice";
import "./dashboard.css";

type Health = {
  id: number;
  application_id: number;
  name: string;
  environment: string | null;
  status: "connected" | "stale" | "waiting";
  total: number;
  errors: number;
  average_ms: number | null;
};
type Point = {
  time: string;
  total: number;
  errors: number;
  warnings: number;
  samples: number;
  average_ms: number | null;
};
type Report = {
  start: string;
  end: string;
  total: number;
  errors: number;
  error_rate: number | null;
  previous_total: number;
  previous_errors: number;
  active: number;
  levels: Record<string, number>;
  trends: Point[];
  latency: {
    samples: number;
    average_ms: number | null;
    p95_ms: number | null;
  };
  applications: Health[];
  services: Health[];
  top_errors: { fingerprint: string; count: number; message: string }[];
};
const count = (n: number) => n.toLocaleString("en-IN");
const duration = (n: number | null) => (n === null ? "—" : count(n) + " ms");
const colors: Record<string, string> = {
  DEBUG: "#8fa1bf",
  INFO: "#55cedc",
  WARNING: "#ffbe62",
  ERROR: "#fb7d89",
  CRITICAL: "#e74678",
};
async function load(params: string, signal: AbortSignal): Promise<Report> {
  const response = await fetch("/api/v1/analytics/overview?" + params, {
    signal,
    cache: "no-store",
  });
  if (response.status === 401) location.replace("/login");
  if (response.status === 404)
    throw Error("Application unavailable. Select another application.");
  if (response.status === 422)
    throw Error("Choose a valid date range of up to 366 days.");
  if (
    !response.ok ||
    !response.headers.get("content-type")?.includes("application/json")
  )
    throw Error("Analytics unavailable. Check the API and retry.");
  return response.json();
}

function Timeline({
  points,
  latency = false,
}: {
  points: Point[];
  latency?: boolean;
}) {
  return (
    <div className="dash-plot">
      <ResponsiveContainer width="100%" height="100%" minWidth={0}>
        <ComposedChart
          data={points}
          margin={{ top: 10, right: 16, left: 0, bottom: 0 }}
        >
          <CartesianGrid
            vertical={false}
            stroke="#25334a"
            strokeDasharray="3 4"
          />
          <XAxis
            dataKey="time"
            tickFormatter={(s: string) =>
              s.length > 10 ? s.slice(11) : s.slice(5)
            }
            minTickGap={24}
            tickLine={false}
            axisLine={false}
            stroke="#96a7c1"
            fontSize={11}
          />
          <YAxis
            allowDecimals={latency}
            width={48}
            tickLine={false}
            axisLine={false}
            stroke="#96a7c1"
            fontSize={11}
            tickFormatter={(n) =>
              Intl.NumberFormat("en", { notation: "compact" }).format(n)
            }
          />
          <Tooltip
            cursor={{ fill: "#23314a", opacity: 0.4 }}
            contentStyle={{
              background: "#0b1220",
              border: "1px solid #374764",
              borderRadius: 8,
            }}
          />
          {latency ? (
            <Line
              type="linear"
              dataKey="average_ms"
              name="Mean"
              unit=" ms"
              stroke="#57d7ce"
              strokeWidth={2}
              dot={{ r: 3 }}
              isAnimationActive={false}
            />
          ) : (
            <>
              <Bar
                dataKey="total"
                name="Logs"
                fill="#8387fb"
                maxBarSize={48}
                radius={[4, 4, 0, 0]}
                isAnimationActive={false}
              />
              <Line
                dataKey="errors"
                name="Errors"
                stroke="#ff848e"
                strokeWidth={2}
                dot={{ r: 2 }}
                isAnimationActive={false}
              />
            </>
          )}
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}

function HealthTable({ data }: { data: Report }) {
  const [services, toggle] = useState(false);
  const rows = services ? data.services : data.applications;
  const names = new Map(
    data.applications.map((a) => [a.id, a.name + " · " + a.environment]),
  );
  return (
    <section className="dash-panel">
      <div className="dash-head">
        <h2>Current health</h2>
        <div className="dash-controls">
          {["Applications", "Services"].map((label, i) => (
            <button
              key={label}
              aria-pressed={services === !!i}
              onClick={() => toggle(!!i)}
            >
              {label} ({i ? data.services.length : data.applications.length})
            </button>
          ))}
        </div>
      </div>
      <p>
        Connected means a heartbeat arrived within 90 seconds. Log counts cover
        the selected dates.
      </p>
      {rows.length ? (
        <>
          <div className="health-bar" aria-label="Heartbeat distribution">
            {(["connected", "stale", "waiting"] as const).map((status) => {
              const n = rows.filter((r) => r.status === status).length;
              return n ? (
                <span
                  key={status}
                  className={status}
                  style={{ flex: n }}
                  title={n + " " + status}
                />
              ) : null;
            })}
          </div>
          <div className="dash-scroll" tabIndex={0}>
            <table>
              <thead>
                <tr>
                  <th>{services ? "Service" : "Application"}</th>
                  <th>Heartbeat</th>
                  <th>Logs</th>
                  <th>Errors</th>
                  <th>Mean latency</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.id}>
                    <td>
                      <a href={"/applications/" + r.application_id}>
                        {services ? r.name : names.get(r.id)}
                      </a>
                      {services && <small>{names.get(r.application_id)}</small>}
                    </td>
                    <td>
                      <span className={r.status}>● {r.status}</span>
                    </td>
                    <td>{count(r.total)}</td>
                    <td>{count(r.errors)}</td>
                    <td>{duration(r.average_ms)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      ) : (
        <p>No registered services for this selection.</p>
      )}
    </section>
  );
}

function Summary({ data: d }: { data: Report }) {
  const metrics = [
    {
      icon: Layers,
      title: "Active applications",
      value: d.active + " / " + d.applications.length,
      hint: "Current heartbeats",
    },
    {
      icon: Logs,
      title: "Total logs",
      value: count(d.total),
      hint: count(d.previous_total) + " previous period",
    },
    {
      icon: TriangleAlert,
      title: "Errors",
      value: count(d.errors),
      hint: count(d.previous_errors) + " previous period",
    },
    {
      icon: Activity,
      title: "Error rate",
      value: d.error_rate === null ? "—" : count(d.error_rate) + "%",
      hint: "Error + critical / all logs",
    },
    {
      icon: Clock3,
      title: "Average latency",
      value: duration(d.latency.average_ms),
      hint: "P95 · " + duration(d.latency.p95_ms),
    },
  ];
  return (
    <>
      <div className="dash-metrics">
        {metrics.map((m) => (
          <article key={m.title}>
            <div>
              <m.icon size={16} />
              {m.title}
            </div>
            <strong>{m.value}</strong>
            <small>{m.hint}</small>
          </article>
        ))}
      </div>
      {!d.total ? (
        <div className="dash-panel">
          <h2>No logs in this period</h2>
          <p>
            Choose another date range or{" "}
            <a href="/applications">send a log from an application</a>.
          </p>
        </div>
      ) : (
        <div className="dash-grid">
          <section className="dash-panel">
            <div className="dash-head">
              <h2>Volume and errors</h2>
              <small>
                <span style={{ color: "#999cff" }}>■ Logs</span>　
                <span style={{ color: "#ff848e" }}>● Errors</span>
              </small>
            </div>
            <Timeline points={d.trends} />
          </section>
          <section className="dash-panel">
            <h2>Log levels</h2>
            {Object.entries(d.levels).map(([level, n]) => (
              <div key={level} className="dash-level">
                <span>{level}</span>
                <div>
                  <i
                    style={{
                      background: colors[level],
                      width: (100 * n) / d.total + "%",
                    }}
                  />
                </div>
                <b>{count(n)}</b>
              </div>
            ))}
          </section>
          <section className="dash-panel">
            <h2>Response time</h2>
            <p>Mean in ms · {count(d.latency.samples)} timed events</p>
            {d.latency.samples ? (
              <Timeline points={d.trends} latency />
            ) : (
              <p>No recorded response times.</p>
            )}
          </section>
          <section className="dash-panel">
            <h2>Top errors</h2>
            <p>Latest example per fingerprint</p>
            {d.top_errors.map((e) => (
              <div className="dash-error" key={e.fingerprint}>
                <code title={e.fingerprint}>{e.message}</code>
                <b>{count(e.count)}</b>
              </div>
            ))}
            {!d.top_errors.length && (
              <p>
                {d.errors
                  ? "Waiting for fingerprint processing."
                  : "No errors in this period."}
              </p>
            )}
          </section>
        </div>
      )}
      <HealthTable data={d} />
      {d.total > 0 && (
        <details className="dash-panel">
          <summary>View chart data in IST</summary>
          <div className="dash-scroll" tabIndex={0}>
            <table>
              <thead>
                <tr>
                  <th>Period</th>
                  <th>Logs</th>
                  <th>Errors</th>
                  <th>Warnings</th>
                  <th>Mean latency</th>
                </tr>
              </thead>
              <tbody>
                {d.trends.map((p) => (
                  <tr key={p.time}>
                    <td>{p.time}</td>
                    <td>{p.total}</td>
                    <td>{p.errors}</td>
                    <td>{p.warnings}</td>
                    <td>{duration(p.average_ms)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      )}
    </>
  );
}

export default function Dashboard({ user }: { user: number }) {
  const client = useQueryClient();
  const [application, select] = useState("");
  const [period, choose] = useState("7");
  const today = istDate(new Date().toISOString()).slice(0, 10);
  const [start, from] = useState(today);
  const [end, to] = useState(today);
  const custom = period === "custom";
  const valid =
    !custom ||
    !!(
      start &&
      end &&
      start <= end &&
      Date.parse(end) - Date.parse(start) <= 365 * 86400000
    );
  const params = new URLSearchParams(
    custom ? { start, end } : { days: period },
  );
  if (application) params.set("application_id", application);
  const { data, error, isFetching, refetch, dataUpdatedAt } = useQuery({
    queryKey: ["dashboard", user, params.toString()],
    queryFn: ({ signal }) => load(params.toString(), signal),
    enabled: valid,
    refetchInterval: 15000,
    retry: false,
    gcTime: 60000,
  });
  return (
    <main className="dash registry">
      <div className="dash-head">
        <h1>Dashboard</h1>
        <a
          href={
            application ? "/incidents?application_id=" + application : "/incidents"
          }
          className="rank-link"
        >
          Incidents →
        </a>
        <a href={application?"/ml?application_id="+application:"/ml"} className="rank-link">ML models →</a>
        <a
          className="rank-link"
          href={
            application
              ? "/analytics?application_id=" + application
              : "/analytics"
          }
        >
          Top-K rankings →
        </a>
        <div className="dash-controls">
          <Applications
            refresh
            user={user}
            value={application}
            change={select}
          />
          <select
            aria-label="Period"
            value={period}
            onChange={(e) => choose(e.target.value)}
          >
            <option value="1">Today</option>
            <option value="7">Last 7 days</option>
            <option value="30">Last 30 days</option>
            <option value="custom">Custom dates</option>
          </select>
          {custom && (
            <>
              <label>
                From{" "}
                <input
                  type="date"
                  value={start}
                  onChange={(e) => from(e.target.value)}
                />
              </label>
              <label>
                To{" "}
                <input
                  type="date"
                  value={end}
                  onChange={(e) => to(e.target.value)}
                />
              </label>
            </>
          )}
          <button
            disabled={isFetching || !valid}
            onClick={() => {
              void client.invalidateQueries({
                queryKey: ["explorer-apps", user],
              });
              void refetch();
            }}
            aria-label="Refresh dashboard"
            title="Refresh dashboard"
          >
            <RefreshCw size={16} />
          </button>
        </div>
      </div>
      {!valid ? (
        <p role="alert">Choose dates in order within 366 days.</p>
      ) : error ? (
        <p role="alert">{error.message}</p>
      ) : !data ? (
        <p role="status">Loading analytics…</p>
      ) : (
        <>
          <p className="dash-caption">
            {data.start} – {data.end} IST · Updates every 15s · Last updated{" "}
            {istDate(new Date(dataUpdatedAt).toISOString()).slice(11)} IST
          </p>
          <AlertBanner user={user} app={application} />
          {data.applications.length ? (
            <Summary data={data} />
          ) : (
            <div className="dash-panel">
              <h2>No applications yet</h2>
              <p>
                <a href="/applications">Register an application</a> to monitor
                logs and heartbeats.
              </p>
            </div>
          )}
        </>
      )}
    </main>
  );
}
