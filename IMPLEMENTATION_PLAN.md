# LogMind AI implementation plan

Use this directory as the repository root. Each phase requires a runnable check, an updated status report, and an explicit list of unverified behavior. Keep the development system on one CPU worker. No external AI or containers by default.

| Phase | Acceptance gate |
|---|---|
| 0 Planning | Inventory tools, existing code and constraints. Record architecture and milestones. |
| 1 Foundation | Fresh and repeat migrations succeed outside OneDrive. A React page reads live and ready JSON through Vite. A missing schema returns 503. Build, test, measure, verify stop and restart. |
| 2 Authentication | Registration, login, expiry, logout and password change work with Argon2id, server sessions, CSRF controls, role checks and protected routes. |
| 3 Applications | Two users cannot read each other's apps. Keys rotate and expire. Heartbeats update service status. |
| 4 Ingestion | Redacted, validated events survive restart. Unique app/event pairs, bounded queue and transactional outbox pass overload tests. |
| 5 Explorer | FTS5 matches indexed filters, cursors and safe exports. Test fallback and index synchronization. |
| 6 Streaming | Authorized sockets resume via REST without gaps. Bound slow clients and browser history. |
| 7 Analytics | Charts reconcile with stored counts, latency and health by period and app. |
| 8 Ranking | Compare normalized heap rankings and sliding windows against sorted reference counts. |
| 9 SDK | Install locally and ingest through logging and FastAPI middleware with bounded retries. |
| 10 Alerts | Test rule thresholds, cooldown, acknowledgement, resolution and notification failures. |
| 11 ML | Label opt-in simulator scenarios, evaluate time-split CPU models, persist versions and explain real anomalies. |
| 12 Incidents | Trace scoped evidence to resolution and a human-verified solution. |
| 13 Assistant | Retrieve scoped TF-IDF matches and cite evidence. Test offline, provider failure, consent and adversarial text. |
| 14 Reports | Validate scheduled periods and scoped PDF, JSON and CSV downloads. |
| 15 Optimization | Benchmark 1k through 100k events in guarded stages. Stop on memory pressure. |
| 16 Audit | Exercise security, recovery, concurrency, browser flows and clean installation. |
| 17 Documentation | Reproduce setup, demo, backup and recovery from written instructions. |
| 18 Optional | Only after local acceptance, evaluate PostgreSQL and distributed adapters separately. |

Core sign-off requires an end-to-end run from registration through SDK ingestion, restart, live search, analytics, alert, trained anomaly, incident, cited retrieval and report download, with tenant isolation, documented measurements and no paid dependency.
