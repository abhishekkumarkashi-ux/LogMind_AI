import { useEffect, useRef } from "react";
import { useQuery } from "@tanstack/react-query";
import { X, Waypoints } from "lucide-react";
import {
  clock,
  explorerApi,
  type Hit,
  type Detail,
  type Filters,
} from "./api/explorer";

export default function LogDetail({
  row,
  close,
  pivot,
  user,
}: {
  row: Hit;
  close: () => void;
  pivot: (f: Filters) => void;
  user: number;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    ref.current?.showModal();
  }, []);
  const { data, error, refetch } = useQuery({
    queryKey: ["explorer-detail", user, row.id],
    queryFn: ({ signal }) => explorerApi<Detail>("/" + row.id, signal),
    gcTime: 0,
    retry: false,
    refetchInterval: (q) => (q.state.data?.fingerprint === null ? 3000 : false),
  });
  return (
    <dialog
      ref={ref}
      className="event-detail"
      aria-labelledby="event-title"
      onCancel={close}
    >
      <h2 id="event-title">
        Log details
        <button onClick={close} aria-label="Close details">
          <X />
        </button>
      </h2>
      <article>
        <div className="xp-line">
          <strong className={"level-" + row.level}>{row.level}</strong>
          {clock.format(new Date(row.timestamp))} IST
        </div>
        <pre>{row.message}</pre>
        {error ? (
          <>
            <p role="alert" className="bad">
              {error.message}
            </p>
            <button onClick={() => void refetch()}>Retry</button>
          </>
        ) : !data ? (
          <p role="status">Loading details…</p>
        ) : (
          <>
            <dl>
              {Object.entries({
                Application: row.application_name,
                Environment: row.environment,
                Service: row.service,
                Source: data.source,
                "Event ID": data.event_id,
                "Received (IST)": clock.format(new Date(data.received_at)),
                "HTTP status": data.status_code,
                Latency:
                  data.response_time_ms == null
                    ? null
                    : data.response_time_ms + " ms",
                "Error type": data.error_type,
                "Trace ID": data.trace_id,
                "Request ID": data.request_id,
                "Span ID": data.span_id,
                Fingerprint: data.fingerprint,
              }).map(
                ([key, value]) =>
                  value != null && (
                    <div key={key}>
                      <dt>{key}</dt>
                      <dd>{value}</dd>
                    </div>
                  ),
              )}
            </dl>
            <div className="xp-line">
              {data.trace_id && (
                <button
                  className="quiet"
                  onClick={() => pivot({ trace_id: data.trace_id! })}
                >
                  <Waypoints size={15} />
                  View trace
                </button>
              )}
              {data.request_id && (
                <button
                  className="quiet"
                  onClick={() => pivot({ request_id: data.request_id! })}
                >
                  View request
                </button>
              )}
              {data.fingerprint && (
                <button
                  className="quiet"
                  onClick={() => pivot({ fingerprint: data.fingerprint! })}
                >
                  Same fingerprint
                </button>
              )}
            </div>
            <h3>Normalized message</h3>
            <pre>{data.normalized_message ?? "Processing…"}</pre>
            <h3>Metadata</h3>
            <pre>{JSON.stringify(data.metadata, null, 2)}</pre>
            <h3>Stack trace</h3>
            <pre>{data.stack_trace || "No stack trace recorded."}</pre>
          </>
        )}
      </article>
    </dialog>
  );
}
