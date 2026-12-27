# Module boundaries

- backend/app/main.py owns the FastAPI application, lifespan and migration head lookup.
- backend/app/core/config.py validates paths and busy timeout settings.
- backend/app/database/connection.py configures pooled, asynchronous SQLite connections.
- backend/app/api/v1/health.py exposes unversioned infrastructure probes. Account endpoints use /api/v1/auth.
- backend/migrations owns the physical schema independently of request handling.
- frontend/src/api/health.ts times requests and normalizes network, HTTP and content-type failures.
- frontend/src/App.tsx renders the latest probes and bounded history. TanStack Query schedules refreshes.
- scripts owns setup, process records, checks and measurements.

See [request flow](SYSTEM_DESIGN.md) and [decisions](../DECISIONS.md).

## Accounts

The Session component gates React routes with a TanStack Query profile check. React Hook Form and Zod validate browser input. FastAPI middleware checks request boundaries before Pydantic validation. app/api/dependencies.py resolves the current account from the server-side session. app/services/auth.py owns credential and transaction logic and app/models/auth.py maps account tables. The operator CLI reuses the role-change service. See [account controls](SECURITY.md).

## Application registry

app/api/v1/applications.py binds browser routes to authenticated ownership and role dependencies. The heartbeat router uses an API-key header and never selects the owner from a session. app/schemas/applications.py separates accepted fields from public metadata. app/services/applications.py controls atomic key changes, audit events and heartbeat writes. app/models/applications.py computes connection state from server timestamps.

Applications.tsx renders the directory and detail pages within the shared shell. RegistryDialog.tsx handles creation, editing, credential display and destructive confirmations. Only metadata goes through TanStack Query. The dialog discards a one-time key on close.

## Log ingestion

backend/app/api/v1/logs.py connects validated HTTP requests to services/ingestion.py. The shared application key authorization checks expiry, revocation, account activity and owner role. services/log_processing.py masks sensitive patterns before storage and derives fingerprints from the sanitized message. workers/logs.py processes pending IDs in batches of up to 64.

The SQLite transaction is the acceptance boundary. A one-slot asyncio queue signals that work exists. Multiple signals may be combined because SQLite records every outstanding row. The backlog defaults to 4,096 entries. Configure LOGMIND_PENDING_LOG_LIMIT from 100 to 100,000. Retries from the worker use exponential delays up to five seconds. Shutdown allows eight seconds to drain before deferring the remainder to the next launch. The Windows launcher checks a process-specific local stop file, allowing Uvicorn to finish active requests and FastAPI to run lifespan cleanup.

RecentLogs.tsx polls ten summaries every 15 seconds while the application page is active. It fetches a single detail only on expansion. The list query skips stack traces and metadata. A log submission does not change heartbeat freshness.

## Phase 5 · Explorer

schemas/explorer.py validates the shared filter contract. services/explorer.py builds one owner-scoped SQL query for result pages and downloads. The router handles browser sessions and saved filters. A page selects summary columns only. The existing log detail route loads metadata and stack traces on demand.

The React Explorer keeps draft controls separate from the applied filters. Search creates a fresh page history. Saved filters persist on the server. The detail drawer pivots to a trace, request or fingerprint inside the current application, clearing unrelated restrictions. Downloads use browser attachment links so the UI does not buffer entire files.

## Real-time monitoring

After a successful insert, ingestion signals the application's listeners in the single API worker. Each listener has one coalescing event. SQLite holds the durable sequence. The socket reads short pages of summaries, releases its database connection, sends the batch and waits for acknowledgement. Idle heartbeat cycles also check for missed signals. The browser uses REST to bridge interruptions and keeps a bounded display buffer.

## Dashboard

The protected /dashboard route loads Recharts on demand. React Query requests one overview every 15 seconds while visible, keyed by account, application and dates. An SQLite savepoint holds one read snapshot across the aggregate queries. The API reduces rows to time buckets, counts and health summaries. UI charts and the accessible data table share this response.

## Ranking engine

The dashboard links to /analytics and passes the selected application ID. Ranking requests use a separate owner-scoped read snapshot. The service selects the metric and checks at most 4,097 qualifying rows over two periods. Short rolling queries fetch ordered projections and use the Python ranking engine. Larger or calendar queries use SQL grouping and a bounded ordered result. Labels are retrieved only for winners. No additional background worker or shared per-user cache is required.

## Python SDK

LogMind serializes a redacted snapshot on the caller and admits it to a condition-protected FIFO. A single daemon thread per client drains batches using http.client. The same sender issues explicit heartbeats and optional psutil samples. There is no asynchronous framework requirement in the host. The FastAPI middleware observes ASGI response start messages and uses the matched route template after dispatch. Python logging handlers forward formatted messages and exception information while guarding reentry.

## Alerts

One monitor starts with the FastAPI lifespan and checks enabled rules on startup and three seconds after each pass. It reads stored event timestamps and explicit application heartbeats. Database state holds episode and cooldown information across restarts. A transition and its notification record commit together. The server then signals matching alert sockets. The Alerts page refreshes its current view on socket events and polls every five seconds as a fallback. The dashboard and global notification banner read the same persisted summary.

## Machine learning

`backend/app/ml/features.py` streams projections into complete one-minute buckets without holding full log histories in RAM. `backend/app/ml/train.py` runs inside the isolated Python 3.13 `ml-venv` subprocess (single-threaded BLAS/OpenMP), fits an Isolation Forest on the chronological 80% prefix, exports pure JSON trees and validates scoring parity against scikit-learn. `backend/app/ml/score.py` evaluates those JSON trees without pickle/joblib deserialization inside the API worker. `backend/app/ml/engine.py` starts a background detector loop in FastAPI lifespan that scans each application's latest model every 15 seconds and persists findings to `anomalies`. `backend/app/services/alerts.py` consumes `anomalies` via the `anomaly_count` metric. `frontend/src/MachineLearning.tsx` lazy-loads `/ml` and renders readiness, evaluation comparison, anomaly timeline and training history.

## Incidents

`backend/app/api/v1/incidents.py` handles owner-scoped incident CRUD, evidence attachment, lifecycle transitions, and human solution verification, delegating evidence resolution and redaction to `backend/app/services/incidents.py`. Every committed mutation writes an immutable `incident_events` row and an `AuditLog` entry before waking subscribers via `streams.Hub.incidents(application_id)`. `frontend/src/Incidents.tsx` lazy-loads `/incidents`, streams live updates over `/ws/incidents` with 10-second polling fallback, and accepts pre-filled evidence links from Alerts and Machine learning.

## Assistant

`backend/app/services/assistant.py` provides pure-Python TF-IDF ranking (sublinear TF, smoothed IDF, L2-normalized cosine similarity, mild boost for human-verified incident solutions) plus adversarial-text detection and control-character stripping. `backend/app/api/v1/assistant.py` enforces explicit consent, gathers bounded owner-scoped slices from SQLite, handles offline and external-fallback modes, redacts returned snippets, and logs an `AuditLog` entry without saving raw question text. `frontend/src/Assistant.tsx` lazy-loads `/assistant` and renders citations safely as plain React text.

## Reports

`backend/app/services/reports.py` aggregates owner-scoped log, alert, anomaly, and incident summaries across IST-aligned calendar intervals (up to 366 days) and serializes JSON, formula-safe CSV, and pure-Python PDF 1.4 documents without external rendering libraries. `backend/app/api/v1/reports.py` exposes preview, attachment download, and schedule CRUD/run endpoints backed by `report_schedules`. The local scheduler in `app/workers/reports.py` checks enabled schedules every 30 seconds and stores the latest completed calendar period (revision `0010`). `frontend/src/Reports.tsx` lazy-loads `/reports`.

## Detector policy and load topology

The trainer records per-feature minimum and maximum alongside the original means and scales. Evaluation and inference use one shared hybrid decision function. Artifacts without bounds follow the legacy path. The forest score is preserved so users can distinguish forest evidence from an isolated change outside the training range. See the [decision rules](API.md#hybrid-decisions).

The [separate producer fixture](LOCAL_DEPLOYMENT.md) starts an ephemeral local HTTP service, performs authenticated reads and reconciles two independently submitted event streams. It does not enable multiple API workers.
