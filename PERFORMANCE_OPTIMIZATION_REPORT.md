# Local performance changes and verification

26 December 2026 · [Setup](LOW_MEMORY_SETUP.md) · [Memory diagnosis](MEMORY_AUDIT_REPORT.md) · [Load results](LOAD_TEST_RESULTS.md)

## Like-for-like comparison

The same one-account, two-writer, one-read-per-second generator ran against isolated SQLite databases at 5 events/s for 30 seconds before and after the application changes. The original baseline used the new instrumented driver against the old application. It sampled system process growth more often. CPU contention, available RAM and Windows paging varied between runs. Each column represents one trial. Memory is in MiB.

| Metric | Standard baseline | Optimized low_memory |
|---|---:|---:|
| API idle RSS in component probe | 92.96 | 93.39 |
| Backend peak RSS including generator, static host and sampler | 102.17 | 102.55 |
| Shared private peak | 83.34 | 83.61 |
| Standalone HTTPX request builder peak | 37.59 | 37.92 |
| Standalone frontend process during timed interval | 0 | 0 |
| Production preview peak, separate sample | 87.89 | 88.00 |
| Model unloaded → loaded → repeated RSS | 94.21 → 95.80 → 95.82 | 94.65 → 95.91 → 95.95 |
| First model read, traced net bytes | 343,617 | 343,883 |
| System available start / minimum / cooldown end | 1328.5 / 930.5 / 930.5 | 890.4 / 888.1 / 928.3 |
| Shared RSS start → end of cooldown | 95.68 → 101.56 | 95.79 → 102.54 |
| Mean / p95 HTTP latency, ms | 55.68 / 125 | 46.29 / 79 |
| Events/s and HTTP requests/s | 5 and 3 | 5 and 3 |
| Failed requests | 0/90 | 0/90 |
| Accepted / persisted / stored duplicates | 150 / 150 / 0 | 150 / 150 / 0 |
| Deliberate repeat suppressed | 1 | 1 |
| Five minutes, separate trials | Earlier original attempts interrupted | [100 low-memory and 200 standard events/s passed](LOAD_TEST_RESULTS.md) |
| Existing tests passed | 95 | 95 |
| New regression tests passed | — | 3 |

The short sample showed a 9.39 ms lower mean and 46 ms lower p95. Peak shared RSS was **0.38 MiB higher**. These measurements do not establish an overall memory saving or a repeatable HTTP speedup. The changes bound future growth, reduce repeated work and allow a single-process test. The original two-producer workload remains a separate measurement.

## Implementation and file inventory

| Files | Effect |
|---|---|
| `backend/app/core/config.py`, `backend/app/database/connection.py`, `backend/app/main.py`, `backend/app/workers/logs.py` | Validated settings, one lifespan per process, bounded page caches and configurable worker batches. Existing single wakeup signal, durable outbox, retry response and two-connection pool retained. |
| `backend/app/services/ingestion.py`, `backend/app/services/alerts.py` | Reuse request-owned mappings, restore inherited values for retry and page rule IDs. Rule evaluations still require scoped work per rule. |
| `backend/app/api/v1/ml.py`, `backend/app/ml/engine.py` | Explicit training switch, lazy version cache, artifact-change invalidation and shutdown cleanup. Scan latest versions in groups of 64. |
| `frontend/src/LiveLogs.tsx`, `frontend/src/main.tsx`, `frontend/src/useLive.ts`, `frontend/e2e/health.e2e.ts` | Memoize filtering, expire inactive queries after 60 seconds, coalesce paints over 100 ms and sample browser heap on request. Keep immediate acknowledgements, 300 visible rows, at most 300 pending rows and cleanup on disconnect. |
| `scripts/resource_monitor.py`, `scripts/memory_audit.py`, `scripts/profile_components.py`, `scripts/check_resources.ps1` | System and application telemetry, isolated staged HTTP exercise, component profiling and Windows inventory. |
| `backend/scripts/soak.py`, `scripts/observe_soak.py` | Optional telemetry and duplicate checks for the two-process producer test. Original producers and request mix preserved. |
| `backend/requirements-dev.txt`, `backend/constraints.txt`, `backend/tests/test_resources.py` | Pin psutil for diagnostics. Check profile validation, SQLite settings, model reuse and eviction, teardown, incremental telemetry and fixed-size histograms. |
| `scripts/package_review.py`, `docs/REVIEWER_HANDOFF.md` | Include current performance evidence and supersession guidance for local review. |
| `README.md`, `PROJECT_STATUS.md`, `TEST_REPORT.md`, `VALIDATION_REPORT.md`, `KNOWN_ISSUES.md`, `docs/LOCAL_DEPLOYMENT.md`, `CHANGELOG.md` | Update status, reproduction steps and scope. |
| `MEMORY_AUDIT_REPORT.md`, `PERFORMANCE_OPTIMIZATION_REPORT.md`, `LOAD_TEST_RESULTS.md`, `LOW_MEMORY_SETUP.md` | Measurements, method, decisions and operator guide. |

## Query and lifecycle review

EXPLAIN QUERY PLAN on the controlled fixtures selected ix_logs_recent for recent rows, ix_logs_app_level for level aggregation, ix_logs_time for ML windows, ix_logs_app_response_time_ms for latency and sqlite_autoindex_logs_1 for idempotency. Pending work scans the bounded pending table and looks up log primary keys. The model and rule scans now release each ID page before processing the next. Existing exports stream, feature extraction streams 256 projected rows at a time with a 50,000-event bound and historical totals use SQL. No new index, retention deletion, synchronous downgrade or forced checkpoint was justified. At stage 4 the database reached 4,837,376 bytes and the WAL 4,556,752 bytes. A WAL file can retain allocated space while pages are reused.

## ML and browser evidence

| Synthetic evaluation | Before | After |
|---|---:|---:|
| Seed 42 hybrid precision / recall / F1 | 0.923 / 1.000 / 0.960 | 0.923 / 1.000 / 0.960 |
| Episodes / mean delay | 6 of 6 / 60 s | 6 of 6 / 60 s |
| Forest cutoff | 0.6022003361538624 | 0.6022003361538624 |
| Repeated lookup plus one-window prediction, median / p95 ms | 3.748 / 4.494 | 0.093 / 0.109 |
| Model JSON bytes | 83,508 | 83,508 |

Each probe used 120 training minutes and 30 held-out minutes. The 50 timed calls followed one cold read. The improvement comes from avoiding repeated SQL and JSON decoding. This timing excludes feature extraction, training, scheduling and end-to-end incident delivery. A new version or eviction requires another read. The cache assumes the application's immutable saved models and one worker. In-process ORM artifact updates invalidate the relevant entry. Restart the worker after offline database maintenance.

Across the five rerun synthetic holdouts, pooled precision stayed at 90.9%, recall at 100%, F1 at 0.952 and episode coverage at 30/30. See [per-seed comparisons](VALIDATION_REPORT.md). The scoring algorithm, input precision, hybrid decision rule and old artifact compatibility were preserved. Existing bounded windows, single-job CPU trainer and separate interpreter already limit the training working set.

The Edge development test sampled used JavaScript heap at 20,812,335 bytes idle, 29,603,284 bytes with 300 rows and 30,170,042 bytes after 410 events. Reserved heap reached 76,561,590 bytes. The visible list remained capped and pause, recovery and clearing were tested. These three samples cannot establish a long-term browser memory trend. Historical pagination, server-side chart aggregation and existing route splitting remain in place. A virtualized list was unnecessary for the tested limit.

The 98 checks comprise 61 backend, 16 SDK, 8 frontend unit and 13 Edge scenarios. They include authentication, owner isolation, retry and restart recovery, WebSocket streaming, Top-K, alerts, ML and reports. The release frontend build and project lint passed. See [test history](TEST_REPORT.md) in the working tree.
