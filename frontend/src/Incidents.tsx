import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  CheckCircle2,
  Link2,
  Plus,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Trash2,
} from "lucide-react";
import { Applications } from "./ExplorerFilters";
import { istDate } from "./api/explorer";
import {
  incidentApi,
  type EvidenceItem,
  type EvidenceKind,
  type IncidentCounts,
  type IncidentDetail,
  type IncidentSummary,
  type Severity,
} from "./api/incidents";
import "./dashboard.css";
import "./incidents.css";

const formatDate = (value: string) => istDate(value).replace("T", " ") + " IST";
const statusTabs = ["ACTIVE", "OPEN", "INVESTIGATING", "MITIGATED", "RESOLVED", "ALL"] as const;
type StatusFilter = (typeof statusTabs)[number];

type Candidate = { id: number; label: string };

async function fetchCandidates(
  kind: EvidenceKind,
  app: string,
  signal: AbortSignal,
): Promise<Candidate[]> {
  if (!app) return [];
  const url =
    kind === "log"
      ? `/api/v1/logs?application_id=${app}&limit=25`
      : kind === "alert"
        ? `/api/v1/alerts?application_id=${app}&history=true`
        : `/api/v1/anomalies?application_id=${app}`;
  const res = await fetch(url, { signal, cache: "no-store" });
  if (!res.ok) return [];
  const rows = await res.json();
  if (!Array.isArray(rows)) return [];
  if (kind === "log") {
    return rows.map((r: { id: number; level: string; message: string }) => ({
      id: r.id,
      label: `#${r.id} · ${r.level} · ${String(r.message).slice(0, 60)}`,
    }));
  }
  if (kind === "alert") {
    return rows.map((r: { id: number; severity: string; message: string }) => ({
      id: r.id,
      label: `#${r.id} · ${r.severity} · ${String(r.message).slice(0, 60)}`,
    }));
  }
  return rows.map((r: { id: number; severity: string; description: string }) => ({
    id: r.id,
    label: `#${r.id} · ${r.severity} · ${String(r.description).slice(0, 60)}`,
  }));
}

function useIncidentStream(app: string, user: number) {
  const cache = useQueryClient();
  useEffect(() => {
    if (!app) return;
    let stopped = false,
      ws: WebSocket | undefined,
      timer = 0;
    const controller = new AbortController();
    const refresh = () =>
      void cache.invalidateQueries({ queryKey: ["incidents", user] });
    async function connect() {
      try {
        const res = await fetch("/api/v1/streams/ticket", {
          method: "POST",
          signal: controller.signal,
          headers: {
            "Content-Type": "application/json",
            "X-LogMind-Request": "1",
          },
          body: JSON.stringify({
            application_id: Number(app),
            channel: "incidents",
          }),
        });
        if (!res.ok) {
          if ([401, 403, 404].includes(res.status)) return;
          throw Error();
        }
        const token = await res.json();
        if (stopped) return;
        const socket = new WebSocket(
          (location.protocol === "https:" ? "wss://" : "ws://") +
            location.host +
            "/ws/incidents",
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

function evidenceLink(item: EvidenceItem): string {
  if (item.kind === "log") return `/logs?application_id=${item.application_id}`;
  if (item.kind === "alert")
    return `/alerts?application_id=${item.application_id}`;
  return `/ml?application_id=${item.application_id}`;
}

function evidenceSummary(item: EvidenceItem): string {
  const s = item.snapshot;
  if (typeof s.message === "string") return s.message;
  if (typeof s.description === "string") return s.description;
  return `${item.kind} #${item.ref_id}`;
}

function CreateForm({
  app,
  initialKind,
  initialRef,
  onCreated,
  onCancel,
}: {
  app: string;
  initialKind?: EvidenceKind;
  initialRef?: string;
  onCreated: (detail: IncidentDetail) => void;
  onCancel: () => void;
}) {
  const [title, setTitle] = useState("");
  const [summary, setSummary] = useState("");
  const [severity, setSeverity] = useState<Severity>("HIGH");
  const [kind, setKind] = useState<EvidenceKind>(initialKind ?? "log");
  const [refId, setRefId] = useState(initialRef ?? "");
  const [note, setNote] = useState("");

  const create = useMutation({
    mutationFn: () => {
      const evidence =
        refId && /^[1-9]\d{0,17}$/.test(refId)
          ? [{ kind, ref_id: Number(refId), note }]
          : [];
      return incidentApi<IncidentDetail>("", "POST", {
        application_id: Number(app),
        title,
        summary,
        severity,
        evidence,
      });
    },
    onSuccess: onCreated,
  });

  return (
    <form
      className="dash-panel incident-form"
      onSubmit={(e) => {
        e.preventDefault();
        create.mutate();
      }}
    >
      <h2>New incident</h2>
      <div className="incident-grid-2">
        <label>
          Incident title
          <input
            required
            maxLength={160}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="e.g. Payment gateway timeouts"
          />
        </label>
        <label>
          Severity
          <select
            value={severity}
            onChange={(e) => setSeverity(e.target.value as Severity)}
          >
            {(["LOW", "MEDIUM", "HIGH", "CRITICAL"] as const).map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        </label>
      </div>
      <label>
        Summary
        <textarea
          maxLength={2000}
          value={summary}
          onChange={(e) => setSummary(e.target.value)}
          placeholder="What impact is observed and when did it start?"
        />
      </label>
      <div className="incident-grid-2">
        <label>
          Initial evidence type
          <select
            value={kind}
            onChange={(e) => setKind(e.target.value as EvidenceKind)}
          >
            <option value="log">Log</option>
            <option value="alert">Alert</option>
            <option value="anomaly">ML Anomaly</option>
          </select>
        </label>
        <label>
          Evidence ID (optional)
          <input
            inputMode="numeric"
            value={refId}
            onChange={(e) => setRefId(e.target.value.trim())}
            placeholder="e.g. 42"
          />
        </label>
      </div>
      {refId && (
        <label>
          Evidence note
          <input
            maxLength={500}
            value={note}
            onChange={(e) => setNote(e.target.value)}
            placeholder="Why this item is linked"
          />
        </label>
      )}
      {create.error && <p role="alert">{create.error.message}</p>}
      <div className="dash-controls">
        <button aria-pressed="true" disabled={create.isPending}>
          {create.isPending ? "Creating…" : "Create incident"}
        </button>
        <button type="button" onClick={onCancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}

function DetailPane({
  user,
  incidentId,
  writer,
}: {
  user: number;
  incidentId: number;
  writer: boolean;
}) {
  const cache = useQueryClient();
  const [rootCause, setRootCause] = useState("");
  const [resolution, setResolution] = useState("");
  const [evKind, setEvKind] = useState<EvidenceKind>("log");
  const [evRef, setEvRef] = useState("");
  const [evNote, setEvNote] = useState("");

  const { data, error, refetch } = useQuery({
    queryKey: ["incidents", user, "detail", incidentId],
    queryFn: ({ signal }) =>
      incidentApi<IncidentDetail>(`/${incidentId}`, "GET", undefined, signal),
    retry: false,
    refetchInterval: 10000,
  });

  useEffect(() => {
    if (!data) return;
    setRootCause(data.root_cause ?? "");
    setResolution(data.resolution ?? "");
  }, [data?.id, data?.root_cause, data?.resolution]);

  const appId = data ? String(data.application_id) : "";
  const candidates = useQuery({
    queryKey: ["incidents", user, "candidates", appId, evKind],
    enabled: !!appId && writer,
    queryFn: ({ signal }) => fetchCandidates(evKind, appId, signal),
    retry: false,
  });

  const invalidate = () => {
    void cache.invalidateQueries({ queryKey: ["incidents", user] });
    void refetch();
  };

  const save = useMutation({
    mutationFn: () =>
      incidentApi<IncidentDetail>(`/${incidentId}`, "PATCH", {
        root_cause: rootCause,
        resolution,
      }),
    onSuccess: invalidate,
  });

  const transition = useMutation({
    mutationFn: (action: "investigate" | "mitigate" | "resolve" | "reopen") =>
      incidentApi<IncidentDetail>(`/${incidentId}/transition`, "PATCH", {
        action,
        root_cause: rootCause,
        resolution,
      }),
    onSuccess: invalidate,
  });

  const verify = useMutation({
    mutationFn: () =>
      incidentApi<IncidentDetail>(`/${incidentId}/verify`, "POST", {
        root_cause: rootCause,
        resolution,
      }),
    onSuccess: invalidate,
  });

  const attach = useMutation({
    mutationFn: () =>
      incidentApi<EvidenceItem>(`/${incidentId}/evidence`, "POST", {
        kind: evKind,
        ref_id: Number(evRef),
        note: evNote,
      }),
    onSuccess: () => {
      setEvRef("");
      setEvNote("");
      invalidate();
    },
  });

  const remove = useMutation({
    mutationFn: (evidenceId: number) =>
      incidentApi<void>(`/${incidentId}/evidence/${evidenceId}`, "DELETE"),
    onSuccess: invalidate,
  });

  const busy =
    save.isPending ||
    transition.isPending ||
    verify.isPending ||
    attach.isPending ||
    remove.isPending;
  const mutError =
    save.error ?? transition.error ?? verify.error ?? attach.error ?? remove.error;

  if (error) return <section className="dash-panel"><p role="alert">{error.message}</p></section>;
  if (!data) return <section className="dash-panel"><p role="status">Loading incident…</p></section>;

  return (
    <section className="dash-panel">
      <div className="dash-head">
        <div>
          <small style={{ color: "#8ea1bf" }}>
            Incident #{data.id} · Application #{data.application_id}
            {data.service_name ? ` · ${data.service_name}` : ""}
          </small>
          <h2 style={{ marginTop: 4 }}>{data.title}</h2>
        </div>
        <div className="dash-controls">
          <span className={`inc-badge sev-${data.severity}`}>{data.severity}</span>
          <span className={`inc-badge status-${data.status}`}>{data.status}</span>
          {data.solution_verified ? (
            <span className="inc-verified">
              <ShieldCheck size={14} /> Human-verified solution
            </span>
          ) : data.status === "RESOLVED" ? (
            <span className="inc-unverified">Pending human verification</span>
          ) : null}
        </div>
      </div>

      {data.summary && <p style={{ marginTop: 10, lineHeight: 1.5 }}>{data.summary}</p>}
      <p style={{ fontSize: 12, color: "#8ea1bf" }}>
        Opened {formatDate(data.created_at)}
        {data.resolved_at ? ` · Resolved ${formatDate(data.resolved_at)}` : ""}
        {data.verified_at
          ? ` · Verified ${formatDate(data.verified_at)}${
              data.verified_by_name ? ` by ${data.verified_by_name}` : ""
            }`
          : ""}
      </p>

      {mutError && <p role="alert">{mutError.message}</p>}

      {writer && (
        <div className="dash-controls" style={{ marginTop: 12 }}>
          {(data.status === "OPEN" || data.status === "MITIGATED") && (
            <button
              disabled={busy}
              onClick={() => transition.mutate("investigate")}
            >
              Investigate
            </button>
          )}
          {(data.status === "OPEN" || data.status === "INVESTIGATING") && (
            <button
              disabled={busy}
              onClick={() => transition.mutate("mitigate")}
            >
              Mitigate
            </button>
          )}
          {data.status !== "RESOLVED" && (
            <button
              disabled={busy}
              onClick={() => transition.mutate("resolve")}
            >
              Resolve
            </button>
          )}
          {data.status === "RESOLVED" && (
            <button disabled={busy} onClick={() => transition.mutate("reopen")}>
              Reopen
            </button>
          )}
          {data.status === "RESOLVED" && !data.solution_verified && (
            <button
              aria-pressed="true"
              disabled={busy}
              onClick={() => verify.mutate()}
            >
              <CheckCircle2 size={15} /> Verify solution
            </button>
          )}
        </div>
      )}

      <div className="incident-section">
        <h3>Root cause & resolution</h3>
        <div className="incident-form">
          <label>
            Root cause
            <textarea
              maxLength={2000}
              readOnly={!writer}
              value={rootCause}
              onChange={(e) => setRootCause(e.target.value)}
              placeholder="Document the verified root cause"
            />
          </label>
          <label>
            Resolution
            <textarea
              maxLength={2000}
              readOnly={!writer}
              value={resolution}
              onChange={(e) => setResolution(e.target.value)}
              placeholder="Describe the fix applied (required before resolving or verifying)"
            />
          </label>
          {writer && (
            <div className="dash-controls">
              <button disabled={busy} onClick={() => save.mutate()}>
                Save analysis
              </button>
            </div>
          )}
        </div>
      </div>

      <div className="incident-section">
        <h3>
          <Link2 size={15} /> Scoped evidence ({data.evidence.length})
        </h3>
        {!data.evidence.length ? (
          <p>No evidence attached yet.</p>
        ) : (
          data.evidence.map((ev) => (
            <article className="evidence-item" key={ev.id}>
              <div className="evidence-head">
                <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
                  <span className="evidence-kind">{ev.kind}</span>
                  <strong>#{ev.ref_id}</strong>
                  <a href={evidenceLink(ev)}>Open source →</a>
                </div>
                {writer && (
                  <button
                    aria-label={`Remove ${ev.kind} ${ev.ref_id}`}
                    disabled={busy}
                    onClick={() => remove.mutate(ev.id)}
                  >
                    <Trash2 size={14} />
                  </button>
                )}
              </div>
              <p>{evidenceSummary(ev)}</p>
              {ev.note && <small>Note · {ev.note}</small>}
              <small>Linked {formatDate(ev.created_at)}</small>
            </article>
          ))
        )}

        {writer && (
          <form
            className="incident-form"
            style={{ marginTop: 12 }}
            onSubmit={(e) => {
              e.preventDefault();
              if (/^[1-9]\d{0,17}$/.test(evRef)) attach.mutate();
            }}
          >
            <div className="incident-grid-2">
              <label>
                Evidence type
                <select
                  value={evKind}
                  onChange={(e) => {
                    setEvKind(e.target.value as EvidenceKind);
                    setEvRef("");
                  }}
                >
                  <option value="log">Log</option>
                  <option value="alert">Alert</option>
                  <option value="anomaly">ML Anomaly</option>
                </select>
              </label>
              <label>
                Select recent item
                <select
                  value={evRef}
                  onChange={(e) => setEvRef(e.target.value)}
                >
                  <option value="">Choose item…</option>
                  {candidates.data?.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.label}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <div className="incident-grid-2">
              <label>
                Or enter ID
                <input
                  required
                  inputMode="numeric"
                  value={evRef}
                  onChange={(e) => setEvRef(e.target.value.trim())}
                  placeholder="Evidence ID"
                />
              </label>
              <label>
                Note (optional)
                <input
                  maxLength={500}
                  value={evNote}
                  onChange={(e) => setEvNote(e.target.value)}
                  placeholder="Context for reviewers"
                />
              </label>
            </div>
            <div className="dash-controls">
              <button disabled={busy || !/^[1-9]\d{0,17}$/.test(evRef)}>
                Attach evidence
              </button>
            </div>
          </form>
        )}
      </div>

      <div className="incident-section">
        <h3>Timeline ({data.events.length})</h3>
        <ul className="incident-timeline">
          {data.events.map((ev) => (
            <li key={ev.id}>
              <strong>{ev.kind.replaceAll("_", " ")}</strong> · {ev.message}
              <small>{formatDate(ev.created_at)}</small>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

export default function Incidents({
  user,
  writer,
}: {
  user: number;
  writer: boolean;
}) {
  const params = new URLSearchParams(location.search);
  const rawApp = params.get("application_id") ?? "";
  const rawKind = params.get("kind");
  const rawRef = params.get("ref_id") ?? "";
  const initialKind: EvidenceKind | undefined =
    rawKind === "log" || rawKind === "alert" || rawKind === "anomaly"
      ? rawKind
      : undefined;
  const hasPrefill =
    /^[1-9]\d{0,17}$/.test(rawApp) &&
    !!initialKind &&
    /^[1-9]\d{0,17}$/.test(rawRef);

  const [app, setApp] = useState(/^[1-9]\d{0,17}$/.test(rawApp) ? rawApp : "");
  const [status, setStatus] = useState<StatusFilter>("ACTIVE");
  const [verifiedOnly, setVerifiedOnly] = useState(false);
  const [creating, setCreating] = useState(hasPrefill && writer);
  const [selected, setSelected] = useState<number | null>(null);
  const cache = useQueryClient();

  useIncidentStream(app, user);

  const summary = useQuery({
    queryKey: ["incidents", user, "summary", app],
    queryFn: ({ signal }) =>
      incidentApi<IncidentCounts>(
        "/summary" + (app ? "?application_id=" + app : ""),
        "GET",
        undefined,
        signal,
      ),
    retry: false,
    refetchInterval: 10000,
  });

  const query = new URLSearchParams({ status });
  if (app) query.set("application_id", app);
  if (verifiedOnly) query.set("verified_only", "true");
  const list = useQuery({
    queryKey: ["incidents", user, "list", query.toString()],
    queryFn: ({ signal }) =>
      incidentApi<IncidentSummary[]>(
        "?" + query.toString(),
        "GET",
        undefined,
        signal,
      ),
    retry: false,
    refetchInterval: 10000,
  });

  const activeId = selected ?? list.data?.[0]?.id ?? null;

  return (
    <main className="dash registry incidents">
      <div className="dash-head">
        <h1>
          <ShieldAlert size={24} /> Incidents
        </h1>
        <div className="dash-controls">
          <Applications
            user={user}
            value={app}
            change={(v) => {
              setApp(v);
              setSelected(null);
            }}
            refresh
          />
          {writer && app && (
            <button onClick={() => setCreating(!creating)}>
              <Plus size={15} /> New incident
            </button>
          )}
          <button
            aria-label="Refresh incidents"
            disabled={list.isFetching}
            onClick={() => void cache.invalidateQueries({ queryKey: ["incidents", user] })}
          >
            <RefreshCw size={16} />
          </button>
        </div>
      </div>

      <div className="incident-stats">
        <article>
          <small>Active incidents</small>
          <strong>{summary.data?.active ?? "—"}</strong>
        </article>
        <article>
          <small>Resolved</small>
          <strong>{summary.data?.resolved ?? "—"}</strong>
        </article>
        <article>
          <small>Human-verified solutions</small>
          <strong>{summary.data?.verified ?? "—"}</strong>
        </article>
      </div>

      {creating && app && (
        <CreateForm
          app={app}
          initialKind={hasPrefill ? initialKind : undefined}
          initialRef={hasPrefill ? rawRef : undefined}
          onCancel={() => setCreating(false)}
          onCreated={(detail) => {
            setCreating(false);
            setSelected(detail.id);
            void cache.invalidateQueries({ queryKey: ["incidents", user] });
          }}
        />
      )}

      <div className="dash-controls incident-tabs">
        {statusTabs.map((t) => (
          <button
            key={t}
            aria-pressed={status === t}
            onClick={() => {
              setStatus(t);
              setSelected(null);
            }}
          >
            {t.charAt(0) + t.slice(1).toLowerCase()}
          </button>
        ))}
        <label style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: 13 }}>
          <input
            type="checkbox"
            checked={verifiedOnly}
            onChange={(e) => {
              setVerifiedOnly(e.target.checked);
              setSelected(null);
            }}
          />
          Verified only
        </label>
      </div>

      <div className="incident-layout">
        <section className="dash-panel">
          {list.error ? (
            <p role="alert">{list.error.message}</p>
          ) : !list.data ? (
            <p role="status">Loading incidents…</p>
          ) : !list.data.length ? (
            <p>
              No incidents match these filters.
              {!app && " Select an application to open a new incident."}
            </p>
          ) : (
            list.data.map((item) => (
              <button
                key={item.id}
                className="incident-card"
                aria-current={item.id === activeId}
                onClick={() => setSelected(item.id)}
              >
                <small>
                  <span className={`inc-badge sev-${item.severity}`}>
                    {item.severity}
                  </span>
                  <span className={`inc-badge status-${item.status}`}>
                    {item.status}
                  </span>
                  {item.solution_verified && (
                    <span className="inc-verified">Verified</span>
                  )}
                </small>
                <strong>{item.title}</strong>
                <p>
                  #{item.id} · App #{item.application_id} ·{" "}
                  {formatDate(item.updated_at)}
                </p>
              </button>
            ))
          )}
        </section>

        {activeId ? (
          <DetailPane key={activeId} user={user} incidentId={activeId} writer={writer} />
        ) : (
          <section className="dash-panel">
            <h2>Select an incident</h2>
            <p>
              Link logs, alerts, and ML anomalies to track root cause, resolution,
              and human-verified solutions.
            </p>
          </section>
        )}
      </div>
    </main>
  );
}
