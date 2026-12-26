import { useMemo, useState, useRef, useLayoutEffect } from "react";
import { ChevronRight, Copy, Pause, Play, Radio, Trash2 } from "lucide-react";
import { Applications } from "./ExplorerFilters";
import { Detail } from "./RecentLogs";
import { capacity, useLive } from "./useLive";
import "./live.css";

const time = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Asia/Kolkata",
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
  fractionalSecondDigits: 3,
});
function Terminal({
  application,
  user,
}: {
  application: number;
  user: number;
}) {
  const [paused, pause] = useState(false);
  const [auto, scroll] = useState(true);
  const [query, search] = useState("");
  const [level, filter] = useState("");
  const [expanded, expand] = useState<number>();
  const [notice, notify] = useState("");
  const { rows, status, clear } = useLive(application, paused);
  const pane = useRef<HTMLDivElement>(null);
  const visible = useMemo(() => {
    if (!query && !level) return rows;
    const term = query.toLowerCase();
    return rows.filter(
      (r) =>
        (!level || r.level === level) &&
        (!query ||
          [r.message, r.service, r.event_id].some((v) =>
            v?.toLowerCase().includes(term),
          )),
    );
  }, [rows, query, level]);
  useLayoutEffect(() => {
    if (auto && pane.current)
      pane.current.scrollTop = pane.current.scrollHeight;
  }, [rows, auto, query, level]);
  async function copy(message: string) {
    try {
      await navigator.clipboard.writeText(message);
      notify("Copied");
    } catch {
      notify("Copy failed. Select the message manually.");
    }
  }
  return (
    <>
      <div className="live-tools">
        <select
          aria-label="Log level"
          value={level}
          onChange={(e) => filter(e.target.value)}
        >
          <option value="">All levels</option>
          {["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"].map((l) => (
            <option key={l}>{l}</option>
          ))}
        </select>
        <input
          type="search"
          aria-label="Search visible logs"
          placeholder="Search messages, services or event IDs"
          value={query}
          onChange={(e) => search(e.target.value)}
        />
        <label>
          <input
            type="checkbox"
            checked={auto}
            onChange={() => scroll(!auto)}
          />{" "}
          Auto-scroll
        </label>
        <button className="quiet" onClick={() => pause(!paused)}>
          {paused ? <Play /> : <Pause />}
          {paused ? "Resume" : "Pause"}
        </button>
        <button
          className="quiet"
          title="Clear visible logs only"
          onClick={() => {
            clear();
            expand(undefined);
            notify("");
          }}
        >
          <Trash2 />
          Clear
        </button>
      </div>
      <div className="live-strip">
        <strong data-state={status} role="status">
          <Radio />
          {status}
        </strong>
        <span>{notice}</span>
        <span>
          {visible.length} visible · {rows.length}/{capacity} retained · IST
        </span>
      </div>
      <div ref={pane} className="terminal" tabIndex={0} aria-label="Log output">
        {!visible.length && (
          <p>
            {status === "Access lost"
              ? "Application unavailable. Select another application."
              : rows.length
                ? "No matching logs."
                : paused
                  ? "Stream paused."
                  : "Waiting for logs…"}
          </p>
        )}
        {visible.map((r) => (
          <article key={r.id}>
            <div className="live-line">
              <button
                className="live-entry"
                aria-expanded={expanded === r.id}
                onClick={() => {
                  if (expanded !== r.id) scroll(false);
                  expand(expanded === r.id ? undefined : r.id);
                }}
              >
                <ChevronRight />
                <time title={r.timestamp}>
                  {time.format(new Date(r.timestamp))}
                </time>
                <b className={"level-" + r.level}>{r.level}</b>
                <code>
                  {r.service && <em>[{r.service}] </em>}
                  {r.message}
                </code>
              </button>
              <button
                title="Copy message"
                aria-label="Copy message"
                onClick={() => void copy(r.message)}
              >
                <Copy />
              </button>
            </div>
            {expanded === r.id && <Detail user={user} id={r.id} />}
          </article>
        ))}
      </div>
    </>
  );
}

export default function LiveLogs({ user }: { user: number }) {
  const raw = new URLSearchParams(location.search).get("application_id") ?? "";
  const [id, select] = useState(/^[1-9]\d*$/.test(raw) ? raw : "");
  return (
    <main className="registry live">
      <h1>Live Logs</h1>
      <div className="live-tools">
        <Applications user={user} value={id} change={select} single />
        {id && (
          <a className="explore-link" href={"/logs?application_id=" + id}>
            Open in Explorer
          </a>
        )}
      </div>
      {id ? (
        <Terminal key={id} application={Number(id)} user={user} />
      ) : (
        <div className="terminal live-empty">
          <Radio />
          <h2>Choose an application to follow</h2>
          <p>Start with the latest 50 logs and watch new events arrive.</p>
          <a href="/applications">Manage applications</a>
        </div>
      )}
    </main>
  );
}
