import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Radio,
  Activity,
  ArrowUpRight,
  BookOpen,
  Boxes,
  Layers,
  Search,
  UserRound,
  ChevronRight,
  CircleCheck,
  CircleX,
  Clock3,
  Database,
  History,
  Bell,
  BrainCircuit,
  FileText,
  ShieldAlert,
  Sparkles,
  LayoutDashboard,
  Monitor,
  PanelLeft,
  RefreshCw,
  Server,
  Waypoints,
  type LucideIcon,
} from "lucide-react";
import { checkHealth, type Sample } from "./api/health";

const clock = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Asia/Kolkata",
  timeStyle: "medium",
});
const docs = "http://127.0.0.1:8010/docs";

function Node({
  icon: Icon,
  title,
  detail,
  state,
}: {
  icon: LucideIcon;
  title: string;
  detail: string;
  state?: boolean;
}) {
  return (
    <div className="node">
      <div className="glyph">
        <Icon size={25} />
        <i className={tone(state)} />
      </div>
      <div>
        <strong>{title}</strong>
        <code>{detail}</code>
      </div>
    </div>
  );
}

function tone(ok?: boolean) {
  return ok === undefined ? "pending" : ok ? "good" : "bad";
}

function Checks({ sample }: { sample?: Sample }) {
  const db = sample?.db;
  const flag = (value?: boolean) =>
    value == null ? "—" : value ? "Enabled" : "Disabled";
  const items = [
    ["Schema revision", db?.revision ?? "—"],
    ["Journal mode", db?.journal?.toUpperCase() ?? "—"],
    ["Foreign keys", flag(db?.foreign_keys)],
    ["FTS5 search", flag(db?.fts5)],
  ];
  return (
    <section className="card">
      <h2>
        <Database />
        Database
      </h2>
      <dl>
        {items.map(([key, value]) => (
          <div key={key}>
            <dt>{key}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

export default function App({
  children,
  reports = false,
  assistant = false,
  incidents = false,
  ml = false,
  alerts = false,
  dashboard = false,
  live = false,
  explorer = false,
}: {
  children?: React.ReactNode;
  reports?: boolean;
  assistant?: boolean;
  incidents?: boolean;
  ml?: boolean;
  alerts?: boolean;
  dashboard?: boolean;
  live?: boolean;
  explorer?: boolean;
}) {
  const [collapsed, setCollapsed] = useState(false);
  return (
    <div className={collapsed ? "shell collapsed" : "shell"}>
      <aside>
        <a href="/#overview" className="brand" aria-label="LogMind AI">
          <span className="logo">
            <Activity size={23} />
          </span>
          <span>
            LogMind <b>AI</b>
          </span>
        </a>
        <nav aria-label="Workspace">
          <small>MONITOR</small>
          <a
            href="/dashboard"
            aria-label="Dashboard"
            title="Dashboard"
            className={dashboard ? "active" : ""}
          >
            <LayoutDashboard />
            <span>Dashboard</span>
          </a>
          <a
            href="/#overview"
            title="System health"
            className={children ? "" : "active"}
          >
            <Activity />
            <span>System health</span>
          </a>
          <a href="/#history" title="Check history">
            <History />
            <span>Check history</span>
          </a>
          <a
            href="/applications"
            title="Applications"
            aria-label="Applications"
            className={
              children &&
                !reports &&
                !assistant &&
                !incidents &&
                !ml &&
                !alerts &&
                !dashboard &&
                !live &&
                !explorer
                ? "active"
                : ""
            }
          >
            <Layers />
            <span>Applications</span>
          </a>
          <a
            href="/logs"
            title="Log Explorer"
            aria-label="Log Explorer"
            className={explorer ? "active" : ""}
          >
            <Search />
            <span>Log Explorer</span>
          </a>
          <a
            href="/live"
            title="Live Logs"
            aria-label="Live Logs"
            className={live ? "active" : ""}
          >
            <Radio />
            <span>Live Logs</span>
          </a>
          <a
            href="/alerts"
            title="Alerts"
            aria-label="Alerts"
            className={alerts ? "active" : ""}
          >
            <Bell />
            <span>Alerts</span></a><a href="/incidents" aria-label="Incidents" title="Incidents" className={incidents ? "active" : ""}><ShieldAlert /><span>Incidents</span></a><a href="/ml" aria-label="Machine learning" title="Machine learning" className={ml ? "active" : ""}><BrainCircuit /><span>Machine learning</span></a><a href="/assistant" aria-label="Assistant" title="Assistant" className={assistant ? "active" : ""}><Sparkles /><span>Assistant</span></a><a href="/reports" aria-label="Reports" title="Reports" className={reports ? "active" : ""}><FileText /><span>Reports</span>
          </a>
          <a href="/account" title="Account" aria-label="Account">
            <UserRound />
            <span>Account</span>
          </a>
          <small>RESOURCES</small>
          <a
            href={docs}
            title="API documentation"
            target="_blank"
            rel="noreferrer"
          >
            <BookOpen />
            <span>API docs</span>
            <ArrowUpRight />
          </a>
        </nav>
        <footer>
          <Boxes />
          <span>
            Local instance<code>v0.14.0</code>
          </span>
        </footer>
      </aside>
      <div className="min-w-0">
        <header>
          <button
            className="toggle"
            aria-label="Toggle navigation"
            aria-expanded={!collapsed}
            onClick={() => setCollapsed(!collapsed)}
          >
            <PanelLeft />
          </button>
          <span>Workspace</span>
          <ChevronRight />
          <strong>
            {reports
              ? "Reports"
              : assistant
                ? "Assistant"
                : incidents
                  ? "Incidents"
                  : ml ? "Machine learning" : alerts
                    ? "Alerts"
                    : dashboard
                      ? "Dashboard"
                      : live
                        ? "Live Logs"
                        : explorer
                          ? "Log Explorer"
                          : children
                            ? "Applications"
                            : "System health"}
          </strong>
          <code className="local">localhost</code>
        </header>
        {children ?? <HealthDashboard />}
      </div>
    </div>
  );
}

function HealthDashboard() {
  const [history, setHistory] = useState<Sample[]>([]);
  const { data, isFetching, refetch } = useQuery({
    queryKey: ["health"],
    refetchInterval: 15000,
    retry: false,
    queryFn: async () => {
      const sample = await checkHealth();
      setHistory((previous) => [sample, ...previous].slice(0, 30));
      return sample;
    },
  });
  const ok = data && data.api.ok && data.db.ok;
  return (
    <main id="overview">
      <div className="heading">
        <div>
          <h1>System health</h1>
          <p>
            Live connectivity and database readiness for your local instance.
          </p>
        </div>
        <button
          className="refresh"
          onClick={() => void refetch()}
          disabled={isFetching}
        >
          <RefreshCw
            size={16}
            className={isFetching ? "motion-safe:animate-spin" : ""}
          />
          {isFetching ? "Checking…" : "Run checks"}
        </button>
      </div>
      <div className="summary">
        <section className="card topology">
          <h2>
            <Waypoints />
            Connection path
            <span role="status" className={"pill " + tone(ok)}>
              <i />
              {ok === undefined ? "Checking" : ok ? "Operational" : "Degraded"}
            </span>
          </h2>
          <div className="diagram">
            <Node icon={Monitor} title="Vite" detail=":5175" state={true} />
            <div className={"wire " + tone(data?.api.ok)} />
            <Node
              icon={Server}
              title="FastAPI"
              detail=":8010"
              state={data?.api.ok}
            />
            <div className={"wire " + tone(data?.db.ok)} />
            <Node
              icon={Database}
              title="SQLite"
              detail={
                data?.db.ok ? "Ready" : data?.api.ok ? "Not ready" : "Unknown"
              }
              state={data?.api.ok ? data.db.ok : undefined}
            />
          </div>
          <div className="caption">
            <Clock3 />
            Every 15s
            <span>
              {data
                ? "Last checked " + clock.format(data.time) + " IST"
                : "Waiting for first check"}
            </span>
          </div>
        </section>
        <Checks sample={data} />
      </div>
      <section className="card" id="history">
        <h2>
          <History />
          Check history<span className="session">Current session</span>
        </h2>
        {!history.length ? (
          <p className="p-6">Waiting for results…</p>
        ) : (
          <div className="overflow-x-auto">
            <table>
              <thead>
                <tr>
                  {["Time (IST)", "Endpoint", "Result", "HTTP", "Duration"].map(
                    (x) => (
                      <th key={x}>{x}</th>
                    ),
                  )}
                </tr>
              </thead>
              <tbody>
                {history.flatMap(({ api, db, time }) =>
                  [api, db].map((p) => (
                    <tr key={time + p.path}>
                      <td>{clock.format(time)}</td>
                      <td>
                        <code>{p.path}</code>
                        {p.error && <p className="error">{p.error}</p>}
                      </td>
                      <td>
                        <span className={tone(p.ok)}>
                          {p.ok ? <CircleCheck /> : <CircleX />}
                          {p.ok ? "Passed" : "Failed"}
                        </span>
                      </td>
                      <td>{p.code ?? "—"}</td>
                      <td>{p.elapsed} ms</td>
                    </tr>
                  )),
                )}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </main>
  );
}
