# System design

```mermaid
flowchart LR
    UI[React + TanStack Query] -->|relative HTTP| V[Vite localhost 5175]
    V -->|/health| A[FastAPI 127.0.0.1 port 8010]
    A -->|readiness| E[Async SQLAlchemy pool]
    E -->|aiosqlite| DB[(Local SQLite WAL)]
    M[Alembic upgrade head] --> DB
```

One Uvicorn worker holds a pool of at most two connections. App lifespan owns the engine and disposes it on graceful shutdown. The PowerShell stop script terminates processes directly. There are no pending jobs in this milestone.

Vite also forwards /api and /ws to the same backend. The /ws proxy upgrades browser connections for authenticated application streams. The application registry uses the Vite HTTP proxy and refreshes independently of the system probes. The direct API has no cross-origin browser allowance.

The page polls in the foreground every 15 seconds, times each fetch including JSON parsing with performance.now and displays the browser's completion time in Asia/Kolkata. Timing includes the proxy and network. The browser keeps the newest 30 pairs in memory. A tab refresh resets them.

Future ingestion should validate API key ownership before accepting events, redact before storage, commit events and outbox records together, then fan out bounded updates. See the [plan](../IMPLEMENTATION_PLAN.md) for the order of work.

## Session lifecycle

```mermaid
sequenceDiagram
    Browser->>API: POST login with origin and custom header
    API->>SQLite: Look up canonical email
    API->>API: Verify Argon2id off the event loop
    API->>SQLite: Commit login, audit and session digest
    API-->>Browser: Profile and HttpOnly cookie
    Browser->>API: GET me with cookie
    API->>SQLite: Match digest, expiry and active account
    API-->>Browser: Profile or 401
```

The frontend refreshes the profile on focus and every 30 seconds while active. Protected backend requests always perform their own validation. Public health probes remain available to startup scripts.

## Heartbeats

```mermaid
sequenceDiagram
    Client->>API: POST heartbeat with X-API-Key
    API->>SQLite: Match digest, lifetime and writable owner
    SQLite-->>API: Authorized application ID
    opt Named service
        API->>SQLite: Update matching service within application
    end
    API->>SQLite: Update application and commit
    API-->>Client: Server UTC receipt
    Browser->>API: Fetch owned application and service metadata
    API-->>Browser: Last seen and computed state
```

Missing services roll back the key-use update. Status ages without a scheduler. No logs, CPU metrics or alerts are synthesized from a heartbeat.

## Durable writes

```mermaid
sequenceDiagram
    Client->>API: Event or batch and application key
    API->>API: Check size, validate, redact
    API->>SQLite: Authorize key and check existing event IDs
    API->>SQLite: Commit fresh rows and pending markers
    API->>Worker: Queue wake-up
    API-->>Client: Counts and new row IDs
    Worker->>SQLite: Read up to 64 pending events
    Worker->>SQLite: Commit derived fields and delete markers
    Browser->>API: Request recent logs with owner session
```

If a response is lost after commit, a replay sees existing event IDs. If the worker exits before its commit, markers remain for another attempt. Only one worker is supported. A future multi-process design would need explicit work claiming.

## Log Explorer

```mermaid
flowchart LR
    L[Sanitized log write] --> T[SQLite message triggers]
    T --> I[FTS5 index]
    B[Browser filters] --> V[Validated criteria]
    V --> O[Owner-scoped SQL]
    I --> O
    O --> P[Sorted page with cursor]
    O --> D[CSV or JSON stream]
    P --> R[Log detail]
    R -->|Trace or request ID| V
```

The first page captures an arrival ID ceiling and a reference time. Each subsequent query uses them along with the last sort value and ID. This avoids pulling later arrivals into a multi-page search. It is not a persistent database snapshot. A deleted anchor requires a fresh search. The server checks ownership on every query, including any cursor boundary lookup.

## Recovery boundary

The subscription takes a high-water mark before replay. REST covers records through that ID. The socket queries strictly greater IDs when the browser finishes replay, including events committed during replay. Duplicate-only inserts generate no signal. Clearing the view preserves the boundary. A lost wakeup delays delivery until the next heartbeat.

## Historical analytics

Convert inclusive IST days to a UTC half-open interval before filtering the indexed timestamp. Restrict application IDs to the signed-in owner in every query. Group by event time and severity. Compute weighted latency from sums and counts. Fill missing intervals with zero log counts and null latency. Preserve gaps in the latency curve. Health is measured at request time. The preceding interval is a calendar comparison, so an unfinished day can have lower counts.

## Sliding windows

A ranking request reconstructs seven overlapping windows from committed event times. Every refresh sees late arrivals and expired rows without maintaining a second durable index. This trades repeated reads for restart safety and a consistent account boundary. Browser data refreshes every 15 seconds while visible. For a timeline of disjoint volumes use Dashboard. For overlapping rolling counts use Top-K rankings.

## Client delivery

An accepted event is serialized once. Each retry resends the original batch with unchanged IDs. A lost response can therefore be reconciled by the server's application and event ID uniqueness constraint. Failures are visible via client.stats. Retries are bounded. A full queue drops the arriving item and records the loss. No persistence is implied until server acknowledgement. Use flush for a barrier and close on shutdown. Each process needs its own client, created after forking.

## Alert lifecycle

One application rule groups repeated threshold violations into one open episode. Acknowledgement and investigation keep it active. Resolution closes the episode. A separate in_breach flag keeps manual resolution from causing another alert during the same continuous breach. A confirmed healthy reading clears the flag and records recovery, even after a manual resolution. An unresolved episode closes automatically on recovery. A new breach can open after the last trigger's cooldown expires if it still exists at that point.

Missing CPU, memory, rate or latency data is unknown and leaves the preceding state intact. A count over an empty interval is zero. Applications with no heartbeat get a grace period measured from rule creation. No log activity is required to keep a heartbeat healthy. Disable closes an active episode with a DISABLED transition. No recovery is inferred from disabling.

## Anomaly detection pipeline

1. Training (`POST /api/v1/ml/train`) extracts up to 1,440 complete, nonempty one-minute windows from the last 30 days (capped at 50,000 events), ensuring error fingerprints are finalized and datasets are not mixed.
2. It releases the SQLite connection and spawns `ml-venv` (`app.ml.train`) with single-thread environment limits. The trainer splits chronologically 80/20, fits an Isolation Forest (48 trees, `max_samples=min(128, split)`, `contamination=0.05`, `random_state=42`), exports pure JSON trees, asserts `max_export_error <= 1e-10` and scores the holdout against a 3σ baseline.
3. Under the detector lock, the API re-verifies ownership, saves the versioned model with deferred artifact JSON and cursor set to the last training/evaluation window, and writes an audit entry.
4. Every 15 seconds, `Detector` scans each application's newest model for complete minutes strictly after `cursor`, halts before any minute with pending error fingerprints, validates matching dataset identity, runs pure-Python tree traversal in a worker thread, persists anomalies above threshold with top feature deviations, and advances `cursor`.
5. `AlertMonitor` evaluates `anomaly_count` rules against `anomalies.detected_at`, reusing cooldown, grouping, lifecycle and WebSocket notifications from Phase 10.

## Incident resolution flow

1. An operator opens an incident (manually or via **Open incident →** from Alerts / ML) with optional initial evidence (`log`, `alert`, `anomaly`).
2. `resolve_evidence()` verifies each reference exists inside the same `application_id` and stores a redacted snapshot so evidence survives later edits or deletions.
3. The incident moves through explicit transitions (`OPEN` → `INVESTIGATING` → `MITIGATED` → `RESOLVED`). Resolving requires a non-empty resolution summary.
4. A writer explicitly verifies the solution (`POST /verify`), recording verifier ID and timestamp. Editing root cause or resolution, or reopening the incident, resets verification so stale sign-offs never persist.
5. Each commit appends an `incident_events` record and wakes `/ws/incidents` subscribers using the same ticket + cursor protocol as Alerts and Logs.

## Cited TF-IDF assistant

1. Request validation requires explicit `consent=true`, trusted browser write guards, and optional owned `application_id`.
2. If `mode="external"`, the unconfigured provider either fails closed (`503` when `allow_fallback=false`) or degrades gracefully to `offline_fallback` with an explicit warning.
3. The API loads bounded recent slices scoped to `Application.owner_id == user.id` (up to 400 logs, 100 alerts, 100 anomalies, 100 incidents).
4. Pure-Python TF-IDF ranks matching documents, flags adversarial/instruction-like patterns in both query and snippets, redacts all output text, and emits numbered citations (`C1`, `C2`, …) with source links. No retrieved text is ever executed or sent to external providers.

## Reporting & schedule boundaries

1. Incoming requests resolve `daily` (1 day), `weekly` (7 days), `monthly` (30 days), or explicit inclusive IST `start`/`end` dates (at most 366 days) into a UTC half-open window `[start_utc, end_utc)`.
2. `build_report()` queries only applications owned by the authenticated user and combines logs, alerts, anomalies, incidents, and current heartbeat states.
3. Export routes stream bytes directly with `Content-Disposition: attachment`, `X-Content-Type-Options: nosniff`, and `Cache-Control: no-store`.
4. `next_period_start()` computes the next IST midnight (`daily`), Monday 00:00 IST (`weekly`), or 1st-of-month 00:00 IST (`monthly`) boundary as naive UTC.
