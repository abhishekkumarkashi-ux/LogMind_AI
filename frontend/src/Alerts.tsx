import { useState, useEffect } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Bell, Plus, RefreshCw } from "lucide-react";
import { Applications } from "./ExplorerFilters";
import { alertApi, type Notice } from "./AlertNotice";
import { istDate } from "./api/explorer";
import "./dashboard.css";

const metrics = {
  anomaly_count:"Detected anomalies",
  error_count: "Error count",
  error_rate: "Error rate (%)",
  critical_count: "Critical count",
  average_ms: "Mean latency (ms)",
  cpu_percent: "CPU (%)",
  memory_percent: "Memory (%)",
  heartbeat_age: "Heartbeat age (s)",
};
type Metric = keyof typeof metrics;
type Input = {
  rule_name: string;
  application_id: number;
  metric: Metric;
  operator: string;
  threshold: number;
  time_window_seconds: number;
  cooldown_seconds: number;
  severity: string;
  enabled: boolean;
};
type Rule = Input & {
  id: number;
  in_breach: boolean;
  last_triggered_at: string | null;
};
type Alert = {
  id: number;
  application_id: number;
  status: string;
  severity: string;
  message: string;
  triggered_at: string;
  acknowledged_at: string | null;
  resolved_at: string | null;
};
const date = (v: string) => istDate(v).replace("T", " ") + " IST";
const tabs = ["Active", "History", "Rules", "Notifications"] as const;
type Tab = (typeof tabs)[number];
const initial = (app: string): Input => ({
  rule_name: "",
  application_id: Number(app),
  metric: "error_count",
  operator: ">",
  threshold: 0,
  time_window_seconds: 300,
  cooldown_seconds: 300,
  severity: "HIGH",
  enabled: true,
});
function editable(rule: Rule) {
  const {
    rule_name,
    application_id,
    metric,
    operator,
    threshold,
    time_window_seconds,
    cooldown_seconds,
    severity,
    enabled,
  } = rule;
  return {
    rule_name,
    application_id,
    metric,
    operator,
    threshold,
    time_window_seconds,
    cooldown_seconds,
    severity,
    enabled,
  };
}

function RuleForm({
  app,
  rule,
  save,
  cancel,
  pending,
}: {
  app: string;
  rule?: Rule;
  save: (input: Input) => void;
  cancel: () => void;
  pending: boolean;
}) {
  const [metric, setMetric] = useState<Metric>(rule?.metric ?? "error_count");
  const base = rule ? editable(rule) : initial(app);
  const age = metric === "heartbeat_age";
  const resource = metric === "cpu_percent" || metric === "memory_percent";
  return (
    <form
      className="dash-panel rule-form"
      onSubmit={(e) => {
        e.preventDefault();
        const f = new FormData(e.currentTarget);
        save({
          ...base,
          rule_name: String(f.get("name")).trim(),
          metric,
          operator: String(f.get("op")),
          threshold: Number(f.get("threshold")),
          time_window_seconds: age ? 0 : Number(f.get("window")),
          cooldown_seconds: Number(f.get("cooldown")),
          severity: String(f.get("severity")),
        });
      }}
    >
      <h2>{rule ? "Edit rule" : "New alert rule"}</h2>
      <div className="dash-controls">
        <label>
          Rule name
          <input
            required
            name="name"
            defaultValue={base.rule_name}
            maxLength={100}
            pattern=".*\S.*"
          />
        </label>
        <label>
          Metric
          <select
            value={metric}
            onChange={(e) => setMetric(e.target.value as Metric)}
          >
            {Object.entries(metrics).map(([key, label]) => (
              <option key={key} value={key}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label>
          Operator
          <select name="op" defaultValue={base.operator}>
            <option value=">">Above</option>
            <option value=">=">At least</option>
          </select>
        </label>
        <label>
          Threshold
          <input
            key={metric}
            required
            name="threshold"
            type="number"
            step="any"
            min={age ? 1 : 0}
            max={resource || metric === "error_rate" ? 100 : 86400000}
            defaultValue={
              metric === base.metric
                ? base.threshold
                : age
                  ? 90
                  : resource
                    ? 90
                    : 0
            }
          />
        </label>
        {!age && (
          <label>
            Window (seconds)
            <input
              key={"window" + metric}
              required
              name="window"
              type="number"
              min={resource ? 0 : 5}
              max={86400}
              defaultValue={
                base.metric === metric ? base.time_window_seconds : 300
              }
            />
          </label>
        )}
        <label>
          Cooldown (seconds)
          <input
            required
            name="cooldown"
            type="number"
            min={0}
            max={604800}
            defaultValue={base.cooldown_seconds}
          />
        </label>
        <label>
          Severity
          <select name="severity" defaultValue={base.severity}>
            {["LOW", "MEDIUM", "HIGH", "CRITICAL"].map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        </label>
      </div>
      <p>
        {age
          ? "Uses the last explicit heartbeat. If none has arrived, the clock starts at rule creation."
          : resource
            ? "Uses SDK samples no more than 90 seconds apart. Use 0 seconds for the latest reading."
            : metric==="anomaly_count"?"Counts model detections by detection time. Train a model for this application first.": "Evaluates stored event timestamps. Errors include ERROR and CRITICAL. Error rate divides by all logs."}
      </p>
      <div className="dash-controls">
        <button aria-pressed="true" disabled={pending}>
          {rule ? "Save changes" : "Create rule"}
        </button>
        <button type="button" onClick={cancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}

function useStream(app: string, user: number) {
  const cache = useQueryClient();
  useEffect(() => {
    if (!app) return;
    let stopped = false,
      ws: WebSocket | undefined,
      timer = 0;
    const controller = new AbortController();
    const refresh = () =>
      void cache.invalidateQueries({ queryKey: ["alerts", user] });
    async function connect() {
      try {
        const response = await fetch("/api/v1/streams/ticket", {
          method: "POST",
          signal: controller.signal,
          headers: {
            "Content-Type": "application/json",
            "X-LogMind-Request": "1",
          },
          body: JSON.stringify({
            application_id: Number(app),
            channel: "alerts",
          }),
        });
        if (!response.ok) {
          if ([401, 403, 404].includes(response.status)) return;
          throw Error();
        }
        const token = await response.json();
        if (stopped) return;
        const socket = new WebSocket(
          (location.protocol === "https:" ? "wss://" : "ws://") +
            location.host +
            "/ws/alerts",
        );
        ws = socket;
        socket.onopen = () => socket.send(JSON.stringify(token));
        socket.onclose = () => {
          if (!stopped) timer = window.setTimeout(connect, 5000);
        };
        socket.onmessage = (e) => {
          if (stopped) return;
          const frame = JSON.parse(e.data);
          if (frame.type === "ping") {
            socket.send('{"type":"pong"}');
            return;
          }
          refresh();
          socket.send(
            JSON.stringify(
              frame.type === "ready"
                ? { type: "resume", after_id: frame.through_id }
                : { type: "ack", through_id: frame.through_id },
            ),
          );
        };
      } catch {
        if (!stopped) timer = window.setTimeout(connect, 5000);
      }
    }
    void connect();
    return () => {
      stopped = true;
      controller.abort();
      ws?.close();
      window.clearTimeout(timer);
    };
  }, [app, user, cache]);
}

function Center({
  user,
  app,
  writer,
}: {
  user: number;
  app: string;
  writer: boolean;
}) {
  useStream(app, user);
  const cache = useQueryClient();
  const [tab, select] = useState<Tab>("Active");
  const [editing, edit] = useState<Rule | null | undefined>();
  const [pages, page] = useState<number[]>([]);
  const params = new URLSearchParams();
  if (app) params.set("application_id", app);
  if (pages.length) params.set("before_id", String(pages.at(-1)));
  if (tab === "History") params.set("history", "true");
  const url =
    (tab === "Notifications" ? "/events" : tab === "Rules" ? "/rules" : "") +
    "?" +
    params;
  const { data, error, isFetching, refetch } = useQuery({
    queryKey: ["alerts", user, url],
    enabled: tab !== "Rules" || !!app,
    queryFn: ({ signal }) =>
      alertApi<(Rule | Notice | Alert)[]>(url, "GET", undefined, signal),
    retry: false,
    refetchInterval: 5000,
  });
  const update = useMutation({
    mutationFn: ({
      path,
      body = {},
      method = "PATCH",
    }: {
      path: string;
      body?: object;
      method?: string;
    }) => alertApi(path, method, body),
    onSuccess: () => {
      edit(undefined);
      void cache.invalidateQueries({ queryKey: ["alerts", user] });
    },
  });
  const busy = update.isPending;
  const action = (id: number, name: string) =>
    update.mutate({ path: "/" + id + "/" + name });
  return (
    <>
      <div className="dash-controls alert-tabs">
        {tabs.map((t) => (
          <button
            key={t}
            aria-pressed={tab === t}
            disabled={busy}
            onClick={() => {
              select(t);
              edit(undefined);
              page([]);
              update.reset();
            }}
          >
            {t}
          </button>
        ))}
        {tab === "Rules" && app && writer && editing === undefined && (
          <button onClick={() => edit(null)}>
            <Plus size={15} />
            New rule
          </button>
        )}
        {(tab !== "Rules" || app) && (
          <button
            aria-label="Refresh alerts"
            disabled={isFetching}
            onClick={() => void refetch()}
          >
            <RefreshCw size={16} />
          </button>
        )}
      </div>
      {editing !== undefined && (
        <RuleForm
          key={editing?.id ?? 0}
          app={app}
          rule={editing ?? undefined}
          pending={busy}
          cancel={() => {
            edit(undefined);
            update.reset();
          }}
          save={(body) =>
            update.mutate({
              path: editing ? "/rules/" + editing.id : "/rules",
              method: editing ? "PATCH" : "POST",
              body,
            })
          }
        />
      )}
      {update.error && <p role="alert">{update.error.message}</p>}
      <section className="dash-panel alert-list">
        {tab === "Rules" && !app ? (
          <p>Select an application to view and configure rules.</p>
        ) : error ? (
          <p role="alert">{error.message}</p>
        ) : !data ? (
          <p role="status">Loading alerts…</p>
        ) : !data.length ? (
          <p role="status">
            {tab === "Active" ? "No active alerts." : "No entries yet."}
          </p>
        ) : (
          data.map((item) => {
            if ("rule_name" in item)
              return (
                <article key={item.id}>
                  <div>
                    <strong>{item.rule_name}</strong> · {item.severity} ·{" "}
                    {item.enabled ? "Enabled" : "Disabled"}
                    <p>
                      {metrics[item.metric]} {item.operator} {item.threshold} ·{" "}
                      {item.time_window_seconds
                        ? item.time_window_seconds + "s window"
                        : "Latest"}{" "}
                      · {item.cooldown_seconds}s cooldown
                    </p>
                  </div>
                  {writer && (
                    <div className="dash-controls">
                      <button
                        disabled={busy}
                        onClick={() => {
                          update.reset();
                          edit(item);
                        }}
                      >
                        Edit
                      </button>
                      <button
                        disabled={busy}
                        onClick={() =>
                          update.mutate({
                            path: "/rules/" + item.id,
                            body: { ...editable(item), enabled: !item.enabled },
                          })
                        }
                      >
                        {item.enabled ? "Disable" : "Enable"}
                      </button>
                    </div>
                  )}
                </article>
              );
            const note = "kind" in item;
            return (
              <article key={item.id}>
                <div>
                  <small>
                    <b className={"level-" + item.severity}>{item.severity}</b>{" "}
                    · {note ? item.kind : item.status} · Application #
                    {item.application_id} · Alert #
                    {note ? item.alert_id : item.id}
                  </small>
                  <strong>{item.message}</strong>
                  <p>
                    {date(note ? item.created_at : item.triggered_at)}
                    {!note &&
                      item.acknowledged_at &&
                      " · Acknowledged " + date(item.acknowledged_at)}
                    {!note &&
                      item.resolved_at &&
                      " · Resolved " + date(item.resolved_at)}
                  </p>
                </div>
                {!note && writer && (
                  <div className="dash-controls">
                    {item.status !== "RESOLVED" && (
                      <>
                        {item.status === "OPEN" && (
                          <button
                            disabled={busy}
                            onClick={() => action(item.id, "acknowledge")}
                          >
                            Acknowledge
                          </button>
                        )}
                        {item.status === "ACKNOWLEDGED" && (
                          <button
                            disabled={busy}
                            onClick={() => action(item.id, "investigate")}
                          >
                            Investigate
                          </button>
                        )}
                        <button
                          disabled={busy}
                          onClick={() => action(item.id, "resolve")}
                        >
                          Resolve
                        </button>
                      </>
                    )}
                    <a
                      href={`/incidents?application_id=${item.application_id}&kind=alert&ref_id=${item.id}`}
                    >
                      Open incident →
                    </a>
                  </div>
                )}
              </article>
            );
          })
        )}
        <div className="dash-controls">
          {pages.length > 0 && (
            <button onClick={() => page(pages.slice(0, -1))}>Newer</button>
          )}
          {tab !== "Rules" && data?.length === 50 && (
            <button onClick={() => page([...pages, data[49].id])}>Older</button>
          )}
        </div>
      </section>
    </>
  );
}

export default function Alerts({
  user,
  writer,
}: {
  user: number;
  writer: boolean;
}) {
  const raw = new URLSearchParams(location.search).get("application_id") ?? "";
  const [app, choose] = useState(/^[1-9]\d{0,17}$/.test(raw) ? raw : "");
  return (
    <main className="dash registry alerts">
      <div className="dash-head">
        <h1>
          <Bell size={24} />
          Alerts
        </h1>
        <div className="dash-controls">
          <Applications user={user} value={app} change={choose} refresh />
        </div>
      </div>
      <p>
        Dashboard and in-app notifications are on. External delivery is off.
      </p>
      <Center key={app} user={user} writer={writer} app={app} />
    </main>
  );
}
