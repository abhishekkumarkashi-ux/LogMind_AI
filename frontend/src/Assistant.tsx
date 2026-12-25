import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { ShieldAlert, Sparkles } from "lucide-react";
import { Applications } from "./ExplorerFilters";
import { istDate } from "./api/explorer";
import "./dashboard.css";
import "./assistant.css";

type Citation = {
  citation_id: string;
  kind: "log" | "incident" | "alert" | "anomaly";
  ref_id: number;
  application_id: number;
  title: string;
  snippet: string;
  timestamp: string;
  score: number;
  verified: boolean;
  flagged: boolean;
  url: string;
};

type AssistantReply = {
  mode: "offline" | "offline_fallback";
  provider_status: "local_only" | "unavailable";
  answer: string;
  warnings: string[];
  corpus_size: number;
  citations: Citation[];
};

const formatDate = (value: string) => istDate(value).replace("T", " ") + " IST";
const presets = [
  "Why are database timeouts happening?",
  "Any human-verified incident solutions?",
  "Recent checkout error spikes",
];

async function runQuery(payload: {
  question: string;
  application_id: number | null;
  consent: boolean;
  mode: "offline" | "external";
}): Promise<AssistantReply> {
  const res = await fetch("/api/v1/assistant/query", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-LogMind-Request": "1",
    },
    body: JSON.stringify({ ...payload, allow_fallback: true }),
    cache: "no-store",
    signal: AbortSignal.timeout(15000),
  });
  if (res.status === 401) {
    window.location.replace("/login");
    throw new Error("Session expired.");
  }
  if (!res.headers.get("content-type")?.includes("application/json"))
    throw new Error("Assistant service unavailable.");
  const body = await res.json();
  if (!res.ok) throw new Error(body.detail ?? "Assistant query failed.");
  return body;
}

export default function Assistant({ user }: { user: number }) {
  const raw = new URLSearchParams(location.search).get("application_id") ?? "";
  const [app, setApp] = useState(/^[1-9]\d{0,17}$/.test(raw) ? raw : "");
  const [question, setQuestion] = useState("");
  const [consent, setConsent] = useState(false);
  const [mode, setMode] = useState<"offline" | "external">("offline");

  const ask = useMutation({
    mutationFn: () =>
      runQuery({
        question,
        application_id: app ? Number(app) : null,
        consent,
        mode,
      }),
  });

  return (
    <main className="dash registry assistant">
      <div className="dash-head">
        <h1>
          <Sparkles size={24} /> Assistant
        </h1>
        <div className="dash-controls">
          <Applications user={user} value={app} change={setApp} refresh />
        </div>
      </div>

      <section className="dash-panel">
        <p style={{ marginTop: 0 }}>
          Retrieve matching evidence across your owned logs, alerts, anomalies,
          and incidents using local TF-IDF ranking. Nothing leaves this machine.
        </p>

        <form
          className="assistant-form"
          onSubmit={(e) => {
            e.preventDefault();
            ask.mutate();
          }}
        >
          <div className="assistant-chips">
            {presets.map((text) => (
              <button
                key={text}
                type="button"
                onClick={() => setQuestion(text)}
              >
                {text}
              </button>
            ))}
          </div>

          <label>
            Question
            <textarea
              required
              minLength={2}
              maxLength={500}
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="Ask about errors, timeouts, anomalies, or verified fixes…"
            />
          </label>

          <div className="assistant-grid-2">
            <label>
              Provider mode
              <select
                value={mode}
                onChange={(e) =>
                  setMode(e.target.value as "offline" | "external")
                }
              >
                <option value="offline">Offline TF-IDF (local only)</option>
                <option value="external">
                  External provider (fallback test)
                </option>
              </select>
            </label>
          </div>

          <label className="assistant-consent">
            <input
              type="checkbox"
              checked={consent}
              onChange={(e) => setConsent(e.target.checked)}
            />
            <span>
              I consent to searching my scoped logs, alerts, anomalies, and
              incidents to answer this question with citations.
            </span>
          </label>

          {ask.error && <p role="alert">{ask.error.message}</p>}

          <div className="dash-controls">
            <button aria-pressed="true" disabled={ask.isPending}>
              {ask.isPending ? "Searching…" : "Retrieve evidence"}
            </button>
          </div>
        </form>
      </section>

      {ask.data && (
        <section className="dash-panel">
          <div className="dash-head">
            <h2>Cited findings</h2>
            <small>
              Mode:{" "}
              <strong>
                {ask.data.mode === "offline"
                  ? "Offline TF-IDF"
                  : "Offline fallback"}
              </strong>{" "}
              · Searched {ask.data.corpus_size} records
            </small>
          </div>

          {ask.data.warnings.map((w, i) => (
            <p className="assistant-warn" role="status" key={i}>
              <ShieldAlert
                size={14}
                style={{ verticalAlign: "text-bottom", marginRight: 6 }}
              />
              {w}
            </p>
          ))}

          <pre className="assistant-answer">{ask.data.answer}</pre>

          {ask.data.citations.length > 0 && (
            <div style={{ marginTop: 16 }}>
              <h3>Evidence citations ({ask.data.citations.length})</h3>
              {ask.data.citations.map((c) => (
                <article className="citation-card" key={c.citation_id}>
                  <div className="citation-head">
                    <div className="citation-badges">
                      <span className="citation-id">{c.citation_id}</span>
                      <span className="citation-kind">
                        {c.kind} #{c.ref_id}
                      </span>
                      {c.verified && (
                        <span className="citation-verified">
                          Human-verified
                        </span>
                      )}
                      {c.flagged && (
                        <span className="citation-flagged">
                          Untrusted text flagged
                        </span>
                      )}
                    </div>
                    <small>Score {c.score.toFixed(4)}</small>
                  </div>
                  <strong>{c.title}</strong>
                  <p>{c.snippet}</p>
                  <div className="dash-controls" style={{ justifyContent: "space-between" }}>
                    <small>
                      App #{c.application_id} · {formatDate(c.timestamp)}
                    </small>
                    <div className="dash-controls">
                      <a href={c.url}>Open source →</a>
                      {c.kind !== "incident" && (
                        <a
                          href={`/incidents?application_id=${c.application_id}&kind=${c.kind}&ref_id=${c.ref_id}`}
                        >
                          Open incident →
                        </a>
                      )}
                    </div>
                  </div>
                </article>
              ))}
            </div>
          )}
        </section>
      )}
    </main>
  );
}
