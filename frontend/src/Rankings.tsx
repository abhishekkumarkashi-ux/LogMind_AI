import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, RefreshCw } from "lucide-react";
import { Applications } from "./ExplorerFilters";
import { istDate } from "./api/explorer";
import "./dashboard.css";
import "./rankings.css";

const metrics = {
  errors: [
    "Frequent errors",
    "ERROR and CRITICAL logs grouped by normalized message and error type. New fingerprints appear after processing.",
  ],
  applications: [
    "Affected applications",
    "ERROR and CRITICAL logs per application.",
  ],
  services: [
    "Affected services",
    "ERROR and CRITICAL logs with a service name, grouped within each application.",
  ],
  endpoints: [
    "Slowest endpoints",
    "Mean response time per application and route. Send response_time_ms and a route template in metadata.endpoint, such as /users/{id}.",
  ],
  http: [
    "HTTP errors",
    "HTTP status codes from 400 to 599 across all log levels.",
  ],
};
type Metric = keyof typeof metrics;
type Result = {
  metric: Metric;
  engine: "sqlite" | "heap";
  start: string;
  end: string;
  total: number;
  windows: { end: string; count: number }[];
  items: {
    label: string;
    key: string;
    application: string | null;
    application_id: number | null;
    count: number;
    average_ms: number | null;
  }[];
};
const date = (s: string) => istDate(s).replace("T", " ");
const number = (n: number) => n.toLocaleString("en-IN");

async function load(query: string, signal: AbortSignal): Promise<Result> {
  const res = await fetch("/api/v1/analytics/rankings?" + query, {
    signal,
    cache: "no-store",
  });
  if (res.status === 401) location.replace("/login");
  if (res.status === 404)
    throw Error("Application unavailable. Choose a different application.");
  if (res.status === 422)
    throw Error("Check the ranking limit and time range.");
  if (!res.ok || !res.headers.get("content-type")?.includes("application/json"))
    throw Error("Rankings unavailable. Check the API and refresh.");
  return res.json();
}

function Results({ data }: { data: Result }) {
  const peak = Math.max(1, ...data.windows.map((w) => w.count));
  const latency = data.metric === "endpoints";
  const best = data.items[0]?.average_ms ?? data.items[0]?.count ?? 0;
  return (
    <>
      <section className="dash-panel rank-overview">
        <div>
          <h2>Matching events</h2>
          <strong>{number(data.total)}</strong>
          <p>
            {date(data.start)} – {date(data.end)} IST
          </p>
          <small>
            {data.engine === "heap" ? "Min heap" : "SQLite aggregation"} ·
            Updates every 15s
          </small>
        </div>
        <div>
          <h2>Rolling event count</h2>
          <p>
            Seven overlapping windows of equal length, from the previous period
            to this one.
          </p>
          <div className="rank-bars">
            {data.windows.map((w) => (
              <div key={w.end} title={"Window ends " + date(w.end) + " IST"}>
                <span>{number(w.count)}</span>
                <i style={{ height: Math.max(1, (w.count * 48) / peak) }} />
              </div>
            ))}
          </div>
        </div>
      </section>
      <section className="dash-panel">
        <h2>{metrics[data.metric][0]}</h2>
        <p>{metrics[data.metric][1]}</p>
        {!data.items.length ? (
          <p role="status">
            No matching events. Try a longer window or a different application.
          </p>
        ) : (
          <ol className="rank-list">
            {data.items.map((item, i) => {
              const score = item.average_ms ?? item.count;
              return (
                <li key={JSON.stringify([item.application_id, item.key])}>
                  <span>{i + 1}</span>
                  <div>
                    <code>{item.label}</code>
                    {item.application && data.metric !== "applications" && (
                      <small>{item.application}</small>
                    )}
                    {data.metric === "errors" && (
                      <small>Fingerprint · {item.key.slice(0, 12)}</small>
                    )}
                    <div className="rank-track">
                      <i
                        style={{
                          width: best ? (score * 100) / best + "%" : "0%",
                        }}
                      />
                    </div>
                  </div>
                  <div>
                    <b>
                      {number(score)}
                      {latency ? " ms" : ""}
                    </b>
                    {latency && <small>{number(item.count)} timed</small>}
                  </div>
                </li>
              );
            })}
          </ol>
        )}
      </section>
    </>
  );
}

export default function Rankings({ user }: { user: number }) {
  const raw = new URLSearchParams(location.search).get("application_id") ?? "";
  const [app, select] = useState(/^[1-9]\d{0,17}$/.test(raw) ? raw : "");
  const [metric, choose] = useState<Metric>("errors");
  const [period, change] = useState("60");
  const [limit, setLimit] = useState("5");
  const [custom, setCustom] = useState("15");
  const today = istDate(new Date().toISOString()).slice(0, 10);
  const [start, from] = useState(today);
  const [end, to] = useState(today);
  const calendar = period === "calendar";
  const k = Number(limit === "custom" ? custom : limit);
  const validK = Number.isInteger(k) && k >= 1 && k <= 100;
  const validRange =
    !calendar ||
    !!(
      start &&
      end &&
      start <= end &&
      Date.parse(end) - Date.parse(start) <= 365 * 86400000
    );
  const params = new URLSearchParams({ metric, k: String(k) });
  if (app) params.set("application_id", app);
  if (calendar) {
    params.set("start", start);
    params.set("end", end);
  } else params.set("minutes", period);
  const query = params.toString();
  const { data, error, refetch, isFetching } = useQuery({
    queryKey: ["rankings", user, query],
    queryFn: ({ signal }) => load(query, signal),
    enabled: validK && validRange,
    refetchInterval: 15000,
    retry: false,
    gcTime: 30000,
  });
  return (
    <main className="dash registry rankings">
      <div className="dash-head">
        <h1>Top-K rankings</h1>
        <a href="/dashboard">
          <ArrowLeft size={15} />
          Dashboard
        </a>
      </div>
      <div className="dash-controls">
        <Applications user={user} refresh value={app} change={select} />
        <select
          aria-label="Rank by"
          value={metric}
          onChange={(e) => choose(e.target.value as Metric)}
        >
          {Object.entries(metrics).map(([key, [name]]) => (
            <option key={key} value={key}>
              {name}
            </option>
          ))}
        </select>
        <select
          aria-label="Ranking window"
          value={period}
          onChange={(e) => change(e.target.value)}
        >
          <option value="5">Last 5 minutes</option>
          <option value="15">Last 15 minutes</option>
          <option value="60">Last hour</option>
          <option value="1440">Last 24 hours</option>
          <option value="10080">Last 7 days</option>
          <option value="calendar">Custom dates</option>
        </select>
        {calendar && (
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
        <select
          aria-label="Ranking limit"
          value={limit}
          onChange={(e) => setLimit(e.target.value)}
        >
          {[5, 10, 25].map((n) => (
            <option value={n} key={n}>
              Top {n}
            </option>
          ))}
          <option value="custom">Custom K</option>
        </select>
        {limit === "custom" && (
          <input
            aria-label="Custom K"
            type="number"
            min={1}
            max={100}
            value={custom}
            onChange={(e) => setCustom(e.target.value)}
          />
        )}
        <button
          aria-label="Refresh rankings"
          title="Refresh rankings"
          disabled={!validK || !validRange || isFetching}
          onClick={() => void refetch()}
        >
          <RefreshCw size={16} />
        </button>
      </div>
      {!validK ? (
        <p role="alert">Enter a whole number from 1 to 100.</p>
      ) : !validRange ? (
        <p role="alert">Choose dates in order within 366 days.</p>
      ) : error ? (
        <p role="alert">{error.message}</p>
      ) : data ? (
        <Results data={data} />
      ) : (
        <p role="status">Loading rankings…</p>
      )}
    </main>
  );
}
