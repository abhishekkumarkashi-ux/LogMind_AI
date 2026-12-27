# Engineering decisions

- Use a modular monolith with FastAPI routers, typed settings and a database module. Add domain services and replaceable adapters when the first consumer exists. Separate services would multiply memory and deployment overhead.
- Choose SQLite with WAL and short transactions for one local writer. Keep the active file and Python environment under the user profile outside OneDrive. Migrations run explicitly before startup so a stale schema can be detected. Future PostgreSQL work must replace SQLite PRAGMAs and FTS triggers.
- Use Vite's same-origin proxy. The browser receives public health facts only. No secrets in Vite configuration.
- Install dependencies by phase. Delay ML imports, queues, auth, charting and routing until their use cases exist.

## Phase 2

Use revocable database sessions with a 12-hour default. Assign Developer on registration. A local operator grants roles explicitly. Keep the one-worker limiter shared across the local instance. Restrict the current admin audit view to the caller's events. Keep machine health checks public for startup and gate the browser workspace behind sign-in.

## Phase 3

Choose explicit service registration to prevent spelling mistakes creating records. Compute waiting, connected and stale from server receipt time with a 90-second freshness window. The recommended 30-second interval tolerates short delays. Key lifetimes default to 90 days and allow 1–365 days. Rotation revokes the prior key immediately. Use a second key for a staged handoff. Enforce ownership even for Admin accounts.

## Phase 4

Persist redacted records before acknowledgment. Use a separate pending ID table for derived fields with a coalesced asyncio wake-up. Duplicate IDs keep the first stored payload. Retain a service-name snapshot when a service is removed. Keep log arrival independent of heartbeat freshness. The recent panel uses owner-only reads and polling until the streaming phase. The Windows development launcher accepts a process-specific filesystem shutdown request to drain the backend without exposing a network shutdown API.

## Phase 5

Use FTS5 external content for message word prefixes and a parameterized LIKE fallback on small installations. Retain exact-match structured filters. Use 25-row pages in the browser, stable sort ties by log ID and a frozen time reference for relative windows. Save personal views in SQLite, including relative windows rather than their last resolved dates. Re-evaluate matching rows when the user starts an export. Highlight using React text nodes. Keep CSV and JSON downloads streamed.

## Phase 6

Use single-use tickets to keep the session cookie scoped to /api. Keep log IDs as the common sequence across REST and WebSockets. One asyncio.Event per connection compresses bursts of notifications. Read committed rows in order and allow one outstanding batch. Limit browser retention to 300 summary rows. Keep the small recent panel on its existing polling schedule.

## Phase 7

Use the current SQLite schema and one read snapshot for each overview. Use IST calendar windows to match Log Explorer. Compare equal-length adjacent date ranges. Count ERROR and CRITICAL in the error rate. Use nearest-rank P95. Use 15-second foreground refresh so arriving logs, delayed fingerprint enrichment and heartbeat expiry are reflected together. Keep system health on the existing home route and expose analytics at /dashboard.

## Phase 8

Keep the dashboard's historical examples intact and expose the ranking engine under /analytics. Bound K at 100. Rebuild the sliding map from ordered projections when at most 4,096 qualifying events cover the current and previous periods. Use SQL aggregation for larger histories and explicit date ranges. Use existing normalized fingerprints and stored service names. Rank endpoint means from metadata.endpoint templates rather than deriving routes from unstructured messages. Report sample counts alongside means.

## Phase 9

Ship a local Python package with no mandatory runtime dependency. Use a single background thread per client, a bounded deque, retry jitter, immutable serialized IDs and a flush barrier. Integrate with Python logging and ASGI without reading raw requests. Keep metrics and periodic heartbeats opt-in. Use separate standalone examples for the two project-inspired scenarios. No publication or changes to personal projects.

## Phase 10

Use a single periodic monitor with SQLite-backed rule and episode state. Group by application and rule. Serialize lifecycle transitions and protect them with a partial unique index. Treat missing measurements as unknown. Store durable in-app notifications before waking subscribers. Keep external delivery disabled. ML-driven triggers require a trained producer in Phase 11.

## Phase 11

Isolate scikit-learn inside a dedicated Python 3.13 virtual environment (`ml-venv`) and run training in a single-use CPU subprocess with thread limits set to 1 so the main FastAPI process stays lean. Export Isolation Forest trees to data-only JSON (format 1) for deterministic, deserialization-free inference inside the API worker and verify exact parity (`max_export_error < 1e-10`). Use chronological 80/20 splits on complete, nonempty one-minute windows, compare against a 3σ baseline, and refuse mixing live and synthetic datasets. Trigger alerts via the existing `anomaly_count` metric on persisted anomaly rows rather than coupling the detector directly to alert sockets.

## Phase 12

Store incidents, redacted point-in-time evidence snapshots (`log`, `alert`, `anomaly`), and immutable `incident_events` in SQLite (revision `0008`). Verify every attached evidence reference belongs to the incident's own application before storing. Require a non-empty resolution before transitioning to `RESOLVED`, require `RESOLVED` before marking a solution human-verified, and automatically reset verification if root cause or resolution text is edited or the incident is reopened. Reuse the existing `/ws/incidents` ticket-authenticated socket protocol keyed by `incident_events.id`.

## Phase 13

Implement the assistant with pure-Python TF-IDF retrieval over bounded, owner-scoped slices of logs, alerts, anomalies, and incidents (no extra ML dependencies, no external LLM calls, no schema migration). Require explicit per-request `consent=true`, support graceful fallback when `mode="external"` is requested while no provider is configured, flag prompt-injection/instruction-like patterns as untrusted data without executing them, redact all returned snippets, and record an `AuditLog` entry without persisting raw query text.

## Phase 14

Generate PDF 1.4 reports in pure Python using built-in Type1 Helvetica fonts rather than adding ReportLab or WeasyPrint dependencies, keeping memory and installation footprint minimal. Align scheduled periods (`daily`, `weekly`, `monthly`) to IST midnight boundaries stored as naive UTC in `report_schedules` (revision `0009`). Escape CSV formula prefixes (`=`, `+`, `-`, `@`, `\t`, `\r`) and send `X-Content-Type-Options: nosniff` on every export. Keep scheduled report execution manual/local with no external email or cloud delivery.

## Phase 15

Use a single in-process client and serial batches of 100 events to measure ingestion through the normal API and processing worker. Check memory with Windows GlobalMemoryStatusEx before importing the application and throughout the run. Stop at 90% physical memory load or below 768 MiB available, with a separate 1 GiB free disk floor. These are conservative local defaults. Share the SQL nearest-rank p95 query across dashboards and reports to avoid materializing a Python list of all latency samples. SQLite may still sort the matching rows.

## Audit remediation

Revision 0010 supersedes the Phase 14 manual-only execution decision. Run one scheduler in the existing API worker, retain one owner-scoped snapshot per schedule and coalesce missed periods. Manual generation remains available. The PDF paginates all applications and uses explicit Unicode escapes for glyphs outside WinAnsi. Use the JSON or CSV representation when the original script is required.

Keep the 768 MiB reserve and 90% memory stop. Repeat each benchmark query three times and report the median alongside individual timings. A guard stop is incomplete evidence for the current stage.

Use SQLite's backup API and verify integrity and foreign keys in a fresh destination. The release verifier extracts committed sources into temporary storage to catch missing tracked dependencies.

## Local validation follow-up

The active detector for newly trained models combines range and standard-deviation evidence with a multivariate forest rule. Training bounds and statistics use the chronological prefix only. Preserve the raw forest scores and the original baseline to keep comparisons interpretable. Use the same decision function during evaluation and live inference. Historical artifacts without bounds keep their original cutoff. Verify additional scenarios and labels before changing operational thresholds.

Keep tests local. Two producers use real HTTP while the API remains a single worker. No worker replication, external source submission or production traffic is authorized by the local test plan. See [deployment checks](docs/LOCAL_DEPLOYMENT.md).
