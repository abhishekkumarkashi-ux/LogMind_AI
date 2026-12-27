import { useState } from "react";
import {
  useInfiniteQuery,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { Bookmark, Search, SlidersHorizontal, Trash2 } from "lucide-react";
import { request, type Application } from "./api/applications";
import {
  clean,
  defaults,
  explorerApi,
  istDate,
  restored,
  type Saved,
  type Filters,
} from "./api/explorer";

const fields = [
  ["service", "Service"],
  ["environment", "Environment"],
  ["status_code", "HTTP status"],
  ["min_ms", "Min latency (ms)"],
  ["max_ms", "Max latency (ms)"],
  ["request_id", "Request ID"],
  ["trace_id", "Trace ID"],
  ["fingerprint", "Fingerprint"],
];
const windows = [
  ["5", "5 minutes"],
  ["15", "15 minutes"],
  ["60", "1 hour"],
  ["1440", "24 hours"],
  ["10080", "7 days"],
];
type Props = {
  user: number;
  draft: Filters;
  set: (value: Filters) => void;
  apply: (next: Filters) => void;
};

export function Applications({
  single = false,
  refresh = false,
  user,
  value,
  change,
}: {
  user: number;
  value: string;
  single?: boolean;
  refresh?: boolean;
  change: (id: string) => void;
}) {
  const apps = useInfiniteQuery({
    queryKey: ["explorer-apps", user],
    refetchInterval: refresh ? 15000 : false,
    initialPageParam: 0,
    retry: 1,
    queryFn: ({ pageParam, signal }) =>
      request<Application[]>("?offset=" + pageParam, "GET", undefined, signal),
    getNextPageParam: (last, _, offset) =>
      last.length === 20 ? offset + 20 : undefined,
  });
  const list = apps.data?.pages.flat() ?? [];
  const missing = value && !list.some((a) => String(a.id) === value);
  const loading = apps.isPending && !missing;
  const selected = useQuery({
    queryKey: ["explorer-app", user, value],
    enabled: !!missing,
    retry: 1,
    queryFn: ({ signal }) =>
      request<Application>("/" + value, "GET", undefined, signal),
  });
  return (
    <>
      <select
        aria-label="Application"
        aria-busy={loading}
        aria-invalid={apps.isError || undefined}
        disabled={loading}
        value={value}
        onChange={(e) => change(e.target.value)}
      >
        <option value="">
          {loading
            ? "Loading applications…"
            : single
              ? "Select application"
              : "All applications"}
        </option>
        {missing && (
          <option value={value}>
            {selected.data?.name ?? "Application #" + value}
          </option>
        )}
        {list.map((a) => (
          <option key={a.id} value={a.id}>
            {a.name} · {a.environment}
          </option>
        ))}
      </select>
      {apps.hasNextPage && (
        <button
          type="button"
          className="quiet"
          disabled={apps.isFetching}
          onClick={() => void apps.fetchNextPage()}
        >
          Load more apps
        </button>
      )}
      {apps.error && (
        <button
          type="button"
          className="quiet"
          onClick={() => void apps.refetch()}
        >
          Retry applications
        </button>
      )}
    </>
  );
}

export default function ExplorerFilters({ user, draft, set, apply }: Props) {
  const [expanded, expand] = useState(false);
  const [custom, customize] = useState(!!(draft.start || draft.end));
  const [saving, save] = useState(false);
  const [name, rename] = useState("");
  const [note, notify] = useState("");
  const [busy, pending] = useState(false);
  const [selected, select] = useState("");
  const cache = useQueryClient();
  const saved = useQuery({
    queryKey: ["saved", user],
    queryFn: ({ signal }) => explorerApi<Saved[]>("/filters", signal),
    retry: false,
  });
  const update = (field: string, value: string) => {
    set({ ...draft, [field]: value });
    notify("");
    select("");
  };
  const choose = (f: Filters) => {
    set(f);
    customize(!!(f.start || f.end));
    apply(f);
  };
  const params = clean(draft);
  const invalid =
    params.start &&
    params.end &&
    Date.parse(params.start) > Date.parse(params.end)
      ? "Start must precede end."
      : Number(params.min_ms) > Number(params.max_ms)
        ? "Check the latency range."
        : "";
  async function persist(remove = false) {
    pending(true);
    notify("");
    try {
      if (remove) {
        await explorerApi("/filters/" + selected, undefined, "DELETE");
        select("");
        notify("Filter removed.");
      } else {
        const created = await explorerApi<Saved>(
          "/filters",
          undefined,
          "POST",
          { name, filters: params },
        );
        select(String(created.id));
        save(false);
        rename("");
        notify("Filter saved.");
        apply(params);
      }
      await cache.invalidateQueries({ queryKey: ["saved", user] });
    } catch (err) {
      notify(
        err instanceof Error ? err.message : "Could not change saved filters.",
      );
    } finally {
      pending(false);
    }
  }
  return (
    <section className="card xp-filters">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (!invalid) apply(params);
        }}
      >
        <div className="xp-line">
          <div className="xp-input">
            <Search size={17} />
            <input
              type="search"
              aria-label="Search messages"
              placeholder="Search log messages…"
              value={draft.q ?? ""}
              maxLength={200}
              onChange={(e) => update("q", e.target.value)}
            />
          </div>
          <button
            type="button"
            aria-expanded={expanded}
            className="quiet"
            onClick={() => expand(!expanded)}
          >
            <SlidersHorizontal size={16} />
            Filters
          </button>
          <button className="refresh">Search</button>
        </div>
        <div className="xp-line">
          <Applications
            user={user}
            value={draft.application_id ?? ""}
            change={(v) => update("application_id", v)}
          />
          <select
            aria-label="Level"
            value={draft.level ?? ""}
            onChange={(e) => update("level", e.target.value)}
          >
            <option value="">All levels</option>
            {["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"].map((l) => (
              <option key={l}>{l}</option>
            ))}
          </select>
          <select
            aria-label="Time range"
            value={custom ? "custom" : (draft.minutes ?? "")}
            onChange={(e) => {
              const value = e.target.value;
              customize(value === "custom");
              select("");
              set({
                ...draft,
                minutes: value === "custom" ? "" : value,
                start: "",
                end: "",
              });
            }}
          >
            <option value="">All time</option>
            {windows.map(([v, title]) => (
              <option key={v} value={v}>
                Last {title}
              </option>
            ))}
            <option value="custom">Custom range</option>
          </select>
          <button
            type="button"
            className="xp-link"
            onClick={() => {
              select("");
              notify("");
              choose(defaults);
            }}
          >
            Reset
          </button>
        </div>
        {custom && (
          <div className="xp-fields">
            {["start", "end"].map((k) => (
              <label key={k}>
                {k === "start" ? "Start" : "End"} (IST)
                <input
                  type="datetime-local"
                  step={1}
                  min="1970-01-01T05:30"
                  max="9999-12-31T23:59:59"
                  value={istDate(draft[k])}
                  onChange={(e) =>
                    update(
                      k,
                      e.target.value
                        ? new Date(e.target.value + "+05:30").toISOString()
                        : "",
                    )
                  }
                />
              </label>
            ))}
          </div>
        )}
        {expanded && (
          <div className="xp-fields">
            {fields.map(([key, title]) => {
              const number = key === "status_code" || key.endsWith("_ms");
              return (
                <label key={key}>
                  {title}
                  <input
                    type={number ? "number" : "text"}
                    step={key === "status_code" ? 1 : "any"}
                    min={key === "status_code" ? 100 : 0}
                    max={key === "status_code" ? 599 : 86400000}
                    value={draft[key] ?? ""}
                    onChange={(e) => update(key, e.target.value)}
                  />
                </label>
              );
            })}
          </div>
        )}
        {invalid && (
          <p role="alert" className="bad">
            {invalid}
          </p>
        )}
      </form>
      <div className="xp-line xp-saved">
        <Bookmark size={16} />
        <select
          aria-label="Saved filters"
          value={selected}
          onChange={(e) => {
            select(e.target.value);
            notify("");
            const f = saved.data?.find((s) => String(s.id) === e.target.value);
            if (f) choose(restored(f));
          }}
        >
          <option value="">Saved filters ({saved.data?.length ?? 0})</option>
          {saved.data?.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </select>
        {selected && (
          <button
            type="button"
            disabled={busy}
            className="xp-link"
            aria-label="Delete saved filter"
            onClick={() => {
              if (window.confirm("Delete this saved filter?"))
                void persist(true);
            }}
          >
            <Trash2 size={15} />
          </button>
        )}
        {saved.error && (
          <button className="xp-link" onClick={() => void saved.refetch()}>
            Retry saved filters
          </button>
        )}
        {saving ? (
          <form
            className="xp-line"
            onSubmit={(e) => {
              e.preventDefault();
              void persist();
            }}
          >
            <input
              required
              maxLength={80}
              aria-label="Filter name"
              placeholder="Filter name"
              value={name}
              onChange={(e) => rename(e.target.value)}
            />
            <button
              disabled={busy || !!invalid || !name.trim()}
              className="quiet"
            >
              Save
            </button>
            <button
              type="button"
              className="xp-link"
              onClick={() => save(false)}
            >
              Cancel
            </button>
          </form>
        ) : (
          <button className="xp-link" onClick={() => save(true)}>
            Save filter
          </button>
        )}
        {note && <p role="status">{note}</p>}
      </div>
    </section>
  );
}
