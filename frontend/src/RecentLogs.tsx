import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ChevronRight, Logs, RefreshCw } from "lucide-react";
import "./logs.css";

export interface Summary {
  id: number;
  event_id: string;
  timestamp: string;
  received_at: string;
  level: string;
  service: string | null;
  message: string;
}

const date = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Asia/Kolkata",
  dateStyle: "medium",
  timeStyle: "medium",
});

async function load<T>(url: string, signal: AbortSignal): Promise<T> {
  const response = await fetch("/api/v1/logs" + url, {
    signal,
    cache: "no-store",
  });
  if (response.status === 401) window.location.replace("/login");
  if (
    !response.ok ||
    !response.headers.get("content-type")?.includes("application/json")
  ) {
    throw new Error("Could not load logs. Check your connection and access.");
  }
  return response.json();
}

export function Detail({ id, user }: { id: number; user: number }) {
  const { data, error, isPending, refetch } = useQuery({
    queryKey: ["log-detail", user, id],
    queryFn: ({ signal }) => load<Record<string, unknown>>("/" + id, signal),
    gcTime: 0,
    retry: false,
    refetchInterval: (q) => (q.state.data?.fingerprint === null ? 3000 : false),
  });
  if (error)
    return (
      <button className="quiet" onClick={() => void refetch()}>
        Retry loading details
      </button>
    );
  if (isPending) return <p>Loading details…</p>;
  return <pre>{JSON.stringify(data, null, 2)}</pre>;
}

export default function RecentLogs({
  application,
  user,
}: {
  application: number;
  user: number;
}) {
  const [expanded, setExpanded] = useState<number | null>(null);
  const { data, error, isFetching, refetch } = useQuery({
    queryKey: ["recent-logs", user, application],
    queryFn: ({ signal }) =>
      load<Summary[]>("?application_id=" + application + "&limit=10", signal),
    refetchInterval: 15000,
    gcTime: 0,
    retry: false,
  });
  return (
    <section className="card collection recent">
      <h2>
        <Logs />
        Recent logs
        <a
          className="explore-link"
          href={"/live?application_id=" + application}
        >
          Live
        </a>
        <a
          className="explore-link"
          href={"/logs?application_id=" + application}
        >
          Explore
        </a>
        <button
          className="quiet"
          disabled={isFetching}
          onClick={() => void refetch()}
        >
          <RefreshCw />
          Refresh logs
        </button>
      </h2>
      {error ? (
        <p role="alert" className="bad">
          {error.message}
        </p>
      ) : !data ? (
        <p role="status">Loading logs…</p>
      ) : !data.length ? (
        <p>
          No logs received yet. Send your first event with an application key.
        </p>
      ) : (
        <>
          <div className="log-caption">
            Latest 10 by arrival · Event times in IST · Refreshes every 15s
          </div>
          {data.map((log) => (
            <div className="event" key={log.id}>
              <button
                aria-expanded={expanded === log.id}
                onClick={() => setExpanded(expanded === log.id ? null : log.id)}
              >
                <ChevronRight size={15} />
                <time dateTime={log.timestamp}>
                  {date.format(new Date(log.timestamp))}
                </time>
                <strong className={"level level-" + log.level}>
                  {log.level}
                </strong>
                <span>{log.service ?? "Application"}</span>
                <code>{log.message}</code>
              </button>
              {expanded === log.id && <Detail id={log.id} user={user} />}
            </div>
          ))}
        </>
      )}
      <details>
        <summary>Send logs with the Python SDK</summary>
        <p>
          From the repository root, install the local package in your Python
          environment. Set LOGMIND_API_KEY in the client environment using a key
          for this application.
        </p>
        <pre>python -m pip install ./sdk/python</pre>
        <pre>{`import os
from logmind_sdk import LogMind

with LogMind(api_key=os.environ["LOGMIND_API_KEY"]) as client:
    client.heartbeat()
    client.info("Python client connected", source="python")

print(client.stats)`}</pre>
        <p>
          Run the Python snippet and check that sent and heartbeats are both 1.
          Refresh recent logs to see the new event.
        </p>
      </details>
      <details>
        <summary>Send a log with PowerShell</summary>
        <p>
          Set LOGMIND_API_KEY in your client environment. This writes a real
          event to this application. Retry the same request with the same event
          ID to avoid duplicates.
        </p>
        <pre>{`$event = @{
  event_id = [guid]::NewGuid().ToString()
  timestamp = [DateTime]::UtcNow.ToString('o')
  level = 'INFO'
  message = 'Client connected'
} | ConvertTo-Json
$headers = @{ 'X-API-Key' = $env:LOGMIND_API_KEY }
Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8010/api/v1/logs' \`
  -Headers $headers -ContentType 'application/json' -Body $event`}</pre>
      </details>
    </section>
  );
}
