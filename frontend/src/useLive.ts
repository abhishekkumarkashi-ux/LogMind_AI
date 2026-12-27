import { useEffect, useRef, useState } from "react";
import type { Summary } from "./RecentLogs";

export const capacity = 300;
export function useLive(application: number, paused: boolean) {
  const [rows, setRows] = useState<Summary[]>([]);
  const [status, setStatus] = useState("Connecting");
  const pending = useRef<Summary[]>([]);
  const cursor = useRef<number | null>(null);
  useEffect(() => {
    if (paused) return;
    let paint = 0;
    function flush() {
      paint = 0;
      const items = pending.current;
      pending.current = [];
      if (items.length)
        setRows((old) =>
          old
            .slice(Math.max(0, old.length + items.length - capacity))
            .concat(items),
        );
    }
    if (pending.current.length) paint = window.setTimeout(flush, 100);
    let stopped = false,
      attempts = 0,
      timer = 0,
      cancel = () => {};
    function connect() {
      const controller = new AbortController();
      let socket: WebSocket | undefined,
        watchdog = 0;
      const active = () => !stopped && !controller.signal.aborted;
      function cleanup() {
        controller.abort();
        window.clearTimeout(watchdog);
        socket?.close();
      }
      cancel = cleanup;
      function retry() {
        if (!active()) return;
        cleanup();
        setStatus("Reconnecting");
        timer = window.setTimeout(
          connect,
          Math.min(15000, 500 * 2 ** attempts++) + Math.random() * 250,
        );
      }
      function arm(ms = 30000) {
        window.clearTimeout(watchdog);
        watchdog = window.setTimeout(retry, ms);
      }
      async function api<T>(path: string, init?: RequestInit): Promise<T> {
        const res = await fetch("/api/v1/" + path, {
          ...init,
          signal: controller.signal,
          cache: "no-store",
        });
        if (active() && [401, 403, 404].includes(res.status)) {
          cleanup();
          pending.current = [];
          setRows([]);
          setStatus("Access lost");
          if (res.status === 401) window.location.replace("/login");
        }
        if (!res.ok) throw new Error("Stream unavailable");
        return res.json();
      }
      function append(batch: Summary[], id: number) {
        cursor.current = id;
        if (!batch.length) return;
        pending.current.push(...batch);
        if (pending.current.length > capacity)
          pending.current.splice(0, pending.current.length - capacity);
        if (!paint) paint = window.setTimeout(flush, 100);
      }
      async function recover(end: number) {
        setStatus("Syncing");
        if (!end || (cursor.current ?? 0) > end) {
          pending.current = [];
          setRows([]);
          cursor.current = 0;
        }
        const path =
          "logs?application_id=" + application + "&through_id=" + end;
        if (cursor.current === null) {
          const latest = await api<Summary[]>(path + "&limit=50");
          if (active()) append(latest.reverse(), end);
        } else {
          while (active() && cursor.current < end) {
            const page = await api<Summary[]>(
              path + "&limit=100&after_id=" + cursor.current,
            );
            if (!active()) return;
            append(page, page.at(-1)?.id ?? end);
          }
        }
      }
      async function open() {
        arm(10000);
        const token = await api<{ ticket: string }>("streams/ticket", {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-LogMind-Request": "1",
          },
          body: JSON.stringify({
            application_id: application,
            channel: "logs",
          }),
        });
        if (!active()) return;
        setStatus("Connecting");
        const ws = new WebSocket(
          (location.protocol === "https:" ? "wss://" : "ws://") +
            location.host +
            "/ws/logs",
        );
        socket = ws;
        ws.onopen = () => {
          if (active()) ws.send(JSON.stringify(token));
        };
        ws.onclose = retry;
        ws.onerror = retry;
        ws.onmessage = async (event) => {
          if (!active()) return;
          try {
            arm();
            const frame = JSON.parse(event.data);
            if (frame.type === "ready") {
              arm(55000);
              await recover(frame.through_id);
              if (!active()) return;
              arm();
              ws.send(
                JSON.stringify({ type: "resume", after_id: frame.through_id }),
              );
              setStatus("Live");
              attempts = 0;
            } else if (frame.type === "ping")
              ws.send(JSON.stringify({ type: "pong" }));
            else if (frame.type === "logs") {
              append(frame.items, frame.through_id);
              ws.send(
                JSON.stringify({ type: "ack", through_id: frame.through_id }),
              );
            }
          } catch {
            retry();
          }
        };
      }
      void open().catch(retry);
    }
    connect();
    return () => {
      stopped = true;
      window.clearTimeout(paint);
      window.clearTimeout(timer);
      cancel();
    };
  }, [application, paused]);
  return {
    rows,
    status: paused ? "Paused" : status,
    clear: () => {
      pending.current = [];
      setRows([]);
    },
  };
}
