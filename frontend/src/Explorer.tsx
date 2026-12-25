import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import {
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  ChevronLeft,
  ChevronRight,
  Download,
  ListFilter,
  SearchX,
} from "lucide-react";
import {
  clean,
  clock,
  defaults,
  explorerApi,
  type Filters,
  type Hit,
  type Page,
} from "./api/explorer";
import ExplorerFilters from "./ExplorerFilters";
import LogDetail from "./LogDetail";
import "./explorer.css";

export function Highlight({ text, words }: { text: string; words: string[] }) {
  if (!words.length) return <>{text}</>;
  const escaped = words
    .map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"))
    .sort((a, b) => b.length - a.length);
  const matches = new RegExp("(" + escaped.join("|") + ")", "giu");
  return (
    <>
      {text
        .split(matches)
        .map((s, i) => (i % 2 ? <mark key={i}>{s}</mark> : s))}
    </>
  );
}

const columns = [
  ["timestamp", "Time (IST)"],
  ["level", "Level"],
  ["service", "Service"],
  ["", "Message"],
  ["status_code", "HTTP"],
  ["response_time_ms", "Latency"],
];
const titles: Record<string, string> = {
  q: "Message",
  application_id: "App ID",
  min_ms: "Min ms",
  max_ms: "Max ms",
  minutes: "Last (min)",
  request_id: "Request",
  trace_id: "Trace",
  status_code: "HTTP",
};
export default function Explorer({ user }: { user: number }) {
  const [url] = useSearchParams();
  const app = url.get("application_id");
  const [filters, set] = useState<Filters>(
    app && /^[1-9]\d{0,17}$/.test(app)
      ? { ...defaults, application_id: app }
      : defaults,
  );
  const [draft, setDraft] = useState(filters);
  const applied = new URLSearchParams(filters);
  const proposed = new URLSearchParams(clean(draft));
  applied.sort();
  proposed.sort();
  const dirty = applied.toString() !== proposed.toString();
  const [version, renew] = useState(0);
  const [form, reset] = useState(0);
  const [history, pages] = useState<string[]>([]);
  const [row, inspect] = useState<Hit | null>(null);
  const cursor = history.at(-1);
  const params = new URLSearchParams(filters);
  const query = useQuery({
    queryKey: ["results", user, version, filters, cursor],
    queryFn: ({ signal }) =>
      explorerApi<Page>(
        "/search?" +
          new URLSearchParams({ ...filters, ...(cursor ? { cursor } : {}) }),
        signal,
      ),
    staleTime: Infinity,
    gcTime: 60000,
    retry: false,
  });
  function apply(next: Filters, resetForm = false) {
    set(next);
    setDraft(next);
    pages([]);
    inspect(null);
    renew((v) => v + 1);
    if (resetForm) reset((v) => v + 1);
  }
  const { data, error } = query;
  const active = Object.entries(filters).filter(
    ([key]) => !["sort", "order"].includes(key),
  );
  return (
    <main className="registry explorer">
      <div className="heading">
        <div>
          <h1>Log Explorer</h1>
          <p>Search stored events and follow a request across services.</p>
        </div>
        <div className="xp-line downloads">
          <Download size={16} />
          Export
          {["csv", "json"].map((format) =>
            data?.items.length && !dirty ? (
              <a
                key={format}
                className="quiet"
                href={"/api/v1/logs/export?" + params + "&format=" + format}
                download
              >
                {format.toUpperCase()}
              </a>
            ) : (
              <button
                key={format}
                className="quiet"
                disabled
                title={
                  dirty
                    ? "Apply filter changes before exporting"
                    : "Run a search with matching logs to export"
                }
              >
                {format.toUpperCase()}
              </button>
            ),
          )}
        </div>
      </div>
      <ExplorerFilters
        key={form}
        draft={draft}
        set={setDraft}
        user={user}
        apply={apply}
      />
      {dirty && (
        <p className="xp-pending" role="status">
          Filters changed. Select Search to update results and enable exports.
        </p>
      )}
      <section className="card xp-results">
        <div className="xp-line xp-top">
          <ListFilter size={17} />
          <strong>Results</strong>
          <span role="status">
            {query.isFetching
              ? "Searching…"
              : data
                ? data.items.length + " on this page"
                : ""}
          </span>
          {data && (
            <span className="xp-engine">
              {data.engine === "fts5" ? "FTS5" : "LIKE fallback"}
            </span>
          )}
          <button
            className="xp-link"
            onClick={() =>
              apply(
                {
                  ...filters,
                  sort: "received_at",
                  order:
                    filters.sort === "received_at" && filters.order === "desc"
                      ? "asc"
                      : "desc",
                },
                true,
              )
            }
          >
            Arrival time{" "}
            {filters.sort === "received_at"
              ? filters.order === "asc"
                ? "↑"
                : "↓"
              : "↕"}
          </button>
        </div>
        {active.length > 0 && (
          <div className="xp-line chips">
            {active.map(([key, value]) => (
              <button
                key={key}
                title={"Remove " + key}
                onClick={() => {
                  const next = { ...filters };
                  delete next[key];
                  apply(next, true);
                }}
              >
                {titles[key] ?? key} · {value} ×
              </button>
            ))}
          </div>
        )}
        {error ? (
          <div className="blank">
            <p role="alert" className="bad">
              {error.message}
            </p>
            <button className="quiet" onClick={() => apply(filters)}>
              Run again
            </button>
          </div>
        ) : data && !data.items.length ? (
          <div className="blank">
            <SearchX size={30} />
            <h3>No matching logs</h3>
            <p>
              {active.length
                ? "Try fewer filters or a wider time range."
                : "Send an event from an application to start exploring."}
            </p>
            {active.length ? (
              <button className="quiet" onClick={() => apply(defaults, true)}>
                Clear filters
              </button>
            ) : (
              <a className="quiet" href="/applications">
                Open applications
              </a>
            )}
          </div>
        ) : (
          data && (
            <>
              <div className="xp-scroll">
                <table aria-label="Matching logs">
                  <thead>
                    <tr>
                      {columns.map(([key, label]) => (
                        <th
                          key={label}
                          aria-sort={
                            key === filters.sort
                              ? filters.order === "asc"
                                ? "ascending"
                                : "descending"
                              : undefined
                          }
                        >
                          {key ? (
                            <button
                              onClick={() =>
                                apply(
                                  {
                                    ...filters,
                                    sort: key,
                                    order:
                                      filters.sort === key &&
                                      filters.order === "desc"
                                        ? "asc"
                                        : "desc",
                                  },
                                  true,
                                )
                              }
                            >
                              {label}
                              {key !== filters.sort ? (
                                <ArrowUpDown />
                              ) : filters.order === "asc" ? (
                                <ArrowUp />
                              ) : (
                                <ArrowDown />
                              )}
                            </button>
                          ) : (
                            label
                          )}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {data.items.map((item) => (
                      <tr key={item.id} onClick={() => inspect(item)}>
                        <td>{clock.format(new Date(item.timestamp))}</td>
                        <td>
                          <strong className={"level-" + item.level}>
                            {item.level}
                          </strong>
                        </td>
                        <td>
                          {item.service || "—"}
                          <div>
                            {item.application_name} · {item.environment}
                          </div>
                        </td>
                        <td>
                          <button
                            className="xp-message"
                            onClick={() => inspect(item)}
                          >
                            <code>
                              <Highlight
                                text={item.message}
                                words={data.keywords}
                              />
                            </code>
                          </button>
                        </td>
                        <td>{item.status_code ?? "—"}</td>
                        <td>
                          {item.response_time_ms == null
                            ? "—"
                            : item.response_time_ms + " ms"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="pager">
                <button
                  disabled={!history.length}
                  onClick={() => pages(history.slice(0, -1))}
                >
                  <ChevronLeft size={15} />
                  Previous
                </button>
                Page {history.length + 1}
                <button
                  disabled={!data.next_cursor}
                  onClick={() => {
                    if (data.next_cursor) pages([...history, data.next_cursor]);
                  }}
                >
                  Next
                  <ChevronRight size={15} />
                </button>
              </div>
            </>
          )
        )}
      </section>
      {row && (
        <LogDetail
          user={user}
          row={row}
          close={() => inspect(null)}
          pivot={(f) =>
            apply(
              {
                application_id: String(row.application_id),
                sort: "timestamp",
                order: "asc",
                ...f,
              },
              true,
            )
          }
        />
      )}
    </main>
  );
}
