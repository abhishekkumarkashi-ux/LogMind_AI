# LogMind AI · 26 December 2026

Local Phases 0-17 have passed their documented checks. See the [remediation report](REMEDIATION_REPORT.md) for remaining limitations. Phase 18 is optional.

## Phase 25 hosted release checks | 27 December 2026

The [verification branch workflow](.github/workflows/ci.yml) now checks migration and point-in-time recovery from the commit archive. Use the Actions results for the exact commit to verify hosted execution. Weekly scheduling still requires the workflow on the default branch.

## Phase 24 continuous integration | 27 December 2026

The [workflow](docs/DEVELOPMENT.md#continuous-integration) passed actionlint and a local rehearsal with fresh environments. All 158 tests passed. The live OSV check returned no findings. The workflow has not been pushed or run on hosted runners. Merge requirements remain unchanged.

## Phase 23 dependency updates | 27 December 2026

The [updated locks](docs/SECURITY.md#phase-23-dependency-updates) passed the offline consistency check and returned no OSV matches across 425 package versions. The Phase 21 archive remains blocked. Independent review and a second Windows installation remain open.

## Phase 22 dependency checks | 27 December 2026

The [advisory gate](docs/SECURITY.md#phase-22-advisory-checks) blocked the Phase 21 archive on 24 records across five dependencies. The earlier audit score predates these findings.

## Phase 21 release verification | 27 December 2026

The [fresh installation and recovery check](TEST_REPORT.md#phase-21-release-verification-on-27-december-2026) passed on the development machine with 133 tests. The verifier now accepts trusted review manifests. The second Windows machine and independent review remain open.

## Phase 20 offline assistant quality | 27 December 2026

The [synthetic retrieval evaluation](docs/ASSISTANT_EVALUATION.md) recorded 16/16 relevant citations and 6/6 correct abstentions after filtering common query words. Field accuracy remains unknown. The Phase 19 review draft predates this work.

## Phase 19 security hardening

The [security guide](docs/SECURITY.md) covers account-wide session revocation, masked key display, request guards and offline dependency checks. Phase 22 added online advisory checks.

## Kaggle endurance verification

[Version 2 passed the one-hour workload](KAGGLE_VALIDATION.md) with 360,000 unique persisted events and no failed requests. The current audit is 93/100. A second Windows installation and independent security review remain open.

## Local resource audit

Working tree based on `bd0fc96` on 26 December 2026. The [current audit](CURRENT_AUDIT.md) records 137 passing tests across four suites and a passing build. Earlier results below refer to their respective snapshots. Read [load results](LOAD_TEST_RESULTS.md) and [low-memory setup](LOW_MEMORY_SETUP.md) before repeating a workload. Independent review and distributed deployment remain open.

## Phase 0

**PHASE NUMBER:** 0  
**PHASE NAME:** Planning and environment  
**STATUS:** Complete

**IMPLEMENTED FEATURES:** Inspected empty workspace and Windows toolchain, initialized Git on main, selected a modular monolith and defined phase gates.

**FILES CREATED:** .gitignore, IMPLEMENTATION_PLAN.md, DECISIONS.md, docs/DEVELOPMENT.md and project tracking documents.

**FILES MODIFIED:** No existing project files. No database or API changes.

**TESTS EXECUTED:** Workspace inventory, Git and runtime checks, npm registry compatibility check.

**TEST RESULTS:** Git 2.52, Python 3.12.10, Node 24.12.0, npm 11.6.2 and PowerShell 5.1 available in the user environment.

**KNOWN ISSUES:** The working directory is synchronized. Use local profile storage for the active database.

**HOW TO RUN:** Read the implementation plan and decisions.

**HOW TO VERIFY:** Compare py -0p, node -v and git status with the inventory.

**CONCEPTS IMPLEMENTED:** Local resource budget, incremental delivery, architectural boundaries.

**NEXT PHASE:** 1, foundation.

## Phase 1

**PHASE NUMBER:** 1  
**PHASE NAME:** Project foundation  
**STATUS:** Complete

**IMPLEMENTED FEATURES:** FastAPI liveness and database readiness, async SQLite with WAL, Alembic revision 0001, Vite proxy, responsive React dashboard with real timed requests and bounded history, PowerShell lifecycle and measurement scripts.

**FILES CREATED:** backend/app, backend/migrations, backend/tests, backend dependency and configuration files, frontend/src, frontend/e2e, frontend build and test configuration, package files, scripts, README.md, docs/API.md, docs/ARCHITECTURE.md, docs/DATABASE.md, docs/SYSTEM_DESIGN.md, docs/LEARNING_GUIDE.md and docs/INTERVIEW_QUESTIONS.md.

**FILES MODIFIED:** Project tracking documents and the new implementation during verification. No pre-existing user code changed.

**DATABASE CHANGES:** Added alembic_version and installation in the local profile database. No domain tables yet.

**API CHANGES:** GET /health, GET /health/ready, /docs and /openapi.json.

**TESTS EXECUTED:** Ruff, pytest, ESLint, Vitest, strict TypeScript, Vite build, Playwright, startup conflict, stop, repeat setup and restart.

**TEST RESULTS:** 7 tests passed, 0 skipped. Lint and build passed. One post-browser sample totaled 284.6 MiB of process working sets. Main SQLite file measured 16 KiB.

**KNOWN ISSUES:** Local diagnostics only. No domain workflows. See [limits](KNOWN_ISSUES.md).

**HOW TO RUN:** Follow [README.md](README.md) for setup, start, test and stop commands.

**HOW TO VERIFY:** Open [System health](http://localhost:5175), run checks and compare revision with [readiness](http://127.0.0.1:8010/health/ready).

**CONCEPTS IMPLEMENTED:** Dependency readiness, migrations, asynchronous connection pooling, same-origin proxy, bounded history and isolated tests.

**NEXT PHASE:** 2, authentication and authorization.

## Phase 2

**PHASE NUMBER:** 2  
**PHASE NAME:** Authentication and authorization  
**STATUS:** Complete for local development

**IMPLEMENTED FEATURES:** Local accounts, password validation and visibility controls, Argon2id, expiring database sessions, sign-out, password change, role enforcement, operator role assignment, scoped audit events, request guards and protected React routes.

**FILES CREATED:** backend/app/api/dependencies.py, api/v1/auth.py, core/security.py, models/auth.py, schemas/auth.py, services/auth.py and manage.py under backend/app. Added migration 0002_accounts.py, tests/test_auth.py, frontend/src/api/auth.ts, Session.tsx, Session.test.tsx, session.css, scripts/e2e.ps1 and docs/SECURITY.md.

**FILES MODIFIED:** Backend settings, entry point, environment example, requirements, constraints and health tests. Frontend entry point, App, index, package files and Edge suite. PowerShell setup, start and common lifecycle helpers. README, design, learning, interview and tracking documents.

**DATABASE CHANGES:** Migrated the existing installation to 0002. Added users, sessions and audit_logs. Original installation timestamp preserved. Integrity check returned ok and regular account count was zero.

**API CHANGES:** Under /api/v1/auth added POST register, login, logout and change-password, GET me and admin-only GET audit.

**TESTS EXECUTED:** Ruff, pytest, ESLint, Vitest, TypeScript, Vite build, desktop and mobile Edge, isolated browser setup, migration, stop and restart. See [test report](TEST_REPORT.md).

**TEST RESULTS:** 7 backend, 4 component and 3 browser tests passed. Fixed a stale process record and npm file lock during verification. Repeated setup and lifecycle checks passed. Immediate post-restart working set totaled 189.7 MiB. SQLite main file was 48 KiB.

**KNOWN ISSUES:** Loopback HTTP only. The login limiter is shared by the single process. No email verification or recovery. Application ownership is a Phase 3 gate.

**HOW TO RUN:** Follow [README.md](README.md). The normal development servers were left running.

**HOW TO VERIFY:** [Create an account](http://localhost:5175/register), refresh the dashboard, open Account, change your password and sign in with the new one. Sign out and verify that /account redirects to /login.

**CONCEPTS IMPLEMENTED:** Authentication versus authorization, session revocation, transaction boundaries, hashed credentials, CSRF guards, rate limiting and ownership by authenticated identity.

**NEXT PHASE:** 3, application and service management, API keys and heartbeat support.

## Phase 3

**PHASE NUMBER:** 3  
**PHASE NAME:** Application management  
**STATUS:** Complete for local development

**IMPLEMENTED FEATURES:** Owner-only application and service management, read-only Viewer access, expiring one-time API keys, revocation, atomic rotation, audit history, explicit heartbeats and connection status.

**FILES CREATED:** applications.py in backend/app/api/v1, models, schemas and services. Added 0003_applications.py and test_applications.py. Added frontend/src/Applications.tsx, Applications.test.tsx, RegistryDialog.tsx, api/applications.ts and applications.css.

**FILES MODIFIED:** Backend main and health tests, frontend App and Session, package metadata, Edge suite, README, technical and learning guides, decisions and tracking documents.

**DATABASE CHANGES:** Revision 0003 added applications, services and api_keys. Original installation timestamp preserved. Integrity ok, zero foreign key violations.

**API CHANGES:** Application, service and key routes under /api/v1/applications plus POST /api/v1/heartbeat. See [API guide](docs/API.md).

**TESTS EXECUTED:** Ruff, pytest, ESLint, Vitest, strict TypeScript, Vite build, Edge, migration, readiness, database integrity and OpenAPI checks.

**TEST RESULTS:** 11 backend, 6 component and 4 browser tests passed. Startup working sets totaled 189.2 MiB. SQLite main file measured 80 KiB. See [test report](TEST_REPORT.md).

**KNOWN ISSUES:** Local development only. Connection status measures recent heartbeats. No log ingestion or SDK yet. See [limitations](KNOWN_ISSUES.md).

**HOW TO RUN:** Both servers are running. Use the [README](README.md) for restart instructions.

**HOW TO VERIFY:** Open [Applications](http://localhost:5175/applications), register an application, generate a key and send the displayed heartbeat. Refresh with Check now. Rotate the key and verify the old credential receives 401.

**CONCEPTS IMPLEMENTED:** Scoped queries, indexed credential digests, conditional writes, transactions, heartbeat freshness and pagination.

**NEXT PHASE:** 4, durable single and bulk log ingestion.

## Phase 4

**PHASE NUMBER:** 4  
**PHASE NAME:** Log ingestion engine  
**STATUS:** Complete for local development

**IMPLEMENTED FEATURES:** Application-key authenticated single and bulk writes, size and field validation, redaction, per-application deduplication, durable pending work, bounded processing, retries, graceful shutdown, scoped history and recent log details.

**FILES CREATED:** backend/app/api/v1/logs.py, models/logs.py, schemas/logs.py, services/ingestion.py, services/log_processing.py, workers/logs.py and serve.py under backend/app. Migration 0004_logs.py, test_ingestion.py, frontend/src/RecentLogs.tsx, logs.css and scripts/verify_ingestion.py.

**FILES MODIFIED:** Backend entry point, settings, env example, application service, database engine and migration tests. Frontend application page, removal confirmation, version metadata and browser tests. Windows launch and stop helpers. README, guides, phase tracking and decisions.

**DATABASE CHANGES:** Revision 0004 adds logs, pending_logs, application-scoped uniqueness and time, service, arrival and fingerprint indexes. Normal database integrity verified.

**API CHANGES:** POST /api/v1/logs and /api/v1/logs/bulk. Owner-only GET /api/v1/logs and /api/v1/logs/{log_id}. See [API guide](docs/API.md).

**TESTS EXECUTED:** Backend, component, Edge, lint, build, lock, worker failure, restart, SQLite integrity and readiness checks.

**TEST RESULTS:** 27 tests passed. Verified 1,000 stored events after a real restart with 100 duplicate replays. Immediate startup sample 190.3 MiB. Main database 116 KiB. See [test report](TEST_REPORT.md).

**KNOWN ISSUES:** Redaction is best effort. No automatic retention. The recent panel polls and derived fields can be briefly pending. Search and exports belong to Phase 5.

**HOW TO RUN:** Regular servers are running. Follow the [README](README.md) to restart.

**HOW TO VERIFY:** Open [Applications](http://localhost:5175/applications), select a registered app, send the PowerShell example from Recent logs and refresh. Replay the same body to confirm deduplication.

**CONCEPTS IMPLEMENTED:** Idempotency, atomic commit, pending-work recovery, bounded backpressure and fingerprint grouping.

**NEXT PHASE:** 5, Log Explorer.

## Phase 5

**PHASE NUMBER:** 5  
**PHASE NAME:** Log Explorer  
**STATUS:** Complete for local development

**IMPLEMENTED FEATURES:** Full-text message search, structured filters, time presets and custom IST dates, six sortable fields, cursor navigation, safe highlighting, personal saved filters, metadata and stack inspection, trace and request correlation, fingerprint grouping and streamed CSV/JSON exports.

**FILES CREATED:** backend/app/api/v1/explorer.py, backend/app/schemas/explorer.py, backend/app/services/explorer.py, backend/migrations/versions/0005_explorer.py and backend/tests/test_explorer.py. Frontend added Explorer.tsx, ExplorerFilters.tsx, LogDetail.tsx, Explorer.test.tsx, explorer.css and api/explorer.ts under frontend/src.

**FILES MODIFIED:** Backend entry point, launcher, log mappings and migration tests. React shell, routes, recent logs, version metadata, browser tests and isolated verification script. README, architecture, API, database, security, learning, interview and tracking documents.

**DATABASE CHANGES:** Revision 0005 added saved_filters, seven composite indexes, FTS5 log_messages with backfill and insert, update and delete triggers. Regular database integrity verified.

**API CHANGES:** GET search, GET export, GET and POST filters, DELETE filters/{filter_id} under /api/v1/logs. See [API guide](docs/API.md).

**TESTS EXECUTED:** Ruff, pytest, ESLint, Vitest, strict TypeScript, Vite build, desktop/mobile Edge, isolated restart, 1,000-event search and export comparison, database integrity and readiness.

**TEST RESULTS:** 21 backend, 8 component and 5 browser tests passed. Both exports preserved all 1,000 IDs in order. First-page sample 20.1 ms. Regular startup sample 193.1 MiB. [Test report](TEST_REPORT.md).

**KNOWN ISSUES:** Fallback behavior was simulated. Downloads evaluate current matches and use a connection for their duration. See [limitations](KNOWN_ISSUES.md).

**HOW TO RUN:** Regular servers are running. See [README](README.md) for startup commands.

**HOW TO VERIFY:** [Open Log Explorer](http://localhost:5175/logs), search stored messages, save a filter, open a row and download matching records. Send an event through Applications first if the database is empty.

**CONCEPTS IMPLEMENTED:** Inverted indexes, synchronization triggers, stable ordering, keyset pagination, tenant filtering and streaming serialization.

**NEXT PHASE:** 6, real-time monitoring.

## Phase 6

**PHASE NUMBER:** 6  
**PHASE NAME:** Real-time monitoring  
**STATUS:** Complete for local development

**IMPLEMENTED FEATURES:** Live Logs follows one application with a 50-row initial view, bounded 300-row history, pause, resume, reconnect, replay, level filter, text search, auto-scroll, expandable JSON, message copy and local clear. Application streams use expiring tickets, heartbeats and acknowledged batches.

**FILES CREATED:** backend/app/api/v1/streams.py, backend/tests/test_live.py, frontend/src/LiveLogs.tsx, frontend/src/useLive.ts and frontend/src/live.css.

**FILES MODIFIED:** Backend main.py, serve.py and logs.py. Frontend App.tsx, Session.tsx, ExplorerFilters.tsx, RecentLogs.tsx, package metadata and health.e2e.ts. Updated README, tracking files and API, security, architecture, system design, learning and interview guides.

**DATABASE CHANGES:** No migration. Revision 0005 already indexes application_id and id.

**API CHANGES:** POST /api/v1/streams/ticket, log replay using after_id and through_id, and WebSocket channels under /ws. See [protocol](docs/API.md).

**TESTS EXECUTED:** Ruff, pytest, ESLint, Vitest, TypeScript, Vite production build, isolated Edge desktop/mobile, readiness and SQLite checks.

**TEST RESULTS:** 24 backend, 8 frontend and 6 browser tests passed. [Test report](TEST_REPORT.md).

**KNOWN ISSUES:** Single-worker service with 32 concurrent socket slots. Metrics report incoming batches. Alert and incident channels support the connection protocol only until later phases implement producers.

**HOW TO RUN:** Use the regular servers or follow the [Windows startup instructions](README.md).

**HOW TO VERIFY:** Select an application in [Live Logs](http://localhost:5175/live), pause, send an event and resume. Clear the view and confirm the same record remains in Log Explorer.

**CONCEPTS IMPLEMENTED:** WebSocket authentication, backpressure, ordered cursor replay, event coalescing and bounded UI state.

**NEXT PHASE:** 7, dashboard and analytics.

## Phase 7

**PHASE NUMBER:** 7  
**PHASE NAME:** Dashboard and analytics  
**STATUS:** Complete for local development

**IMPLEMENTED FEATURES:** A protected dashboard with 15-second refresh, application selector, IST calendar windows, current heartbeat status, volume, errors, warning and critical counts, previous-period totals, mean and P95 latency, common fingerprints, service health, interactive charts and an accessible data table.

**FILES CREATED:** backend/app/api/v1/analytics.py, backend/app/services/analytics.py, backend/tests/test_analytics.py, frontend/src/Dashboard.tsx and frontend/src/dashboard.css.

**FILES MODIFIED:** Backend main.py, frontend App.tsx, Session.tsx, ExplorerFilters.tsx, style.css, package and lock files, health.e2e.ts, scripts/verify_ingestion.py, README, project trackers and architecture, API, database, security, system design, learning and interview guides.

**DATABASE CHANGES:** No migration. Aggregates use existing indexed log, application and service records.

**API CHANGES:** Added GET overview, top-errors, trends, latency and services under /api/v1/analytics. See [analytics parameters](docs/API.md).

**TESTS EXECUTED:** Ruff, pytest, ESLint, Vitest, TypeScript, production build, Edge, 1,000-event restart and integrity checks.

**TEST RESULTS:** 26 backend, 8 frontend and 7 Edge tests passed. The isolated overview returned the expected counts, mean and P95 after restart. [Test report](TEST_REPORT.md).

**KNOWN ISSUES:** Current heartbeat status is independent of the historical selection. The top five groups depend on completed fingerprint processing. Incident, alert and anomaly counts require later phases.

**HOW TO RUN:** Regular servers are running. For a restart use [Windows setup and startup](README.md).

**HOW TO VERIFY:** [Open Dashboard](http://localhost:5175/dashboard), select an application, send timed logs and refresh. Compare the chart data table against stored events with matching event dates. Check service status with an explicit heartbeat.

**CONCEPTS IMPLEMENTED:** Read snapshots, calendar bucketing, weighted averages, nearest-rank percentiles, query caching and lazy chart loading.

**NEXT PHASE:** 8, DSA engine for error ranking.

## Phase 8

**PHASE NUMBER:** 8  
**PHASE NAME:** DSA engine and Top-K rankings  
**STATUS:** Complete for local development

**IMPLEMENTED FEATURES:** Normalized error, application, service, endpoint and HTTP rankings. Five rolling durations, IST calendar ranges, bounded K, deterministic ties, overlapping count history and SQL fallback.

**FILES CREATED:** backend/app/services/ranking.py, backend/app/services/ranking_queries.py, backend/tests/test_ranking.py, frontend/src/Rankings.tsx and frontend/src/rankings.css.

**FILES MODIFIED:** Backend analytics API and main.py, dashboard and route components, dashboard styles, package metadata, Edge suite, restart verification, README, tracking and engineering guides.

**DATABASE CHANGES:** No migration. Existing normalized fingerprints, event dates, service snapshots, metadata and timed measurements supply the rankings.

**API CHANGES:** GET /api/v1/analytics/rankings. See [API documentation](docs/API.md).

**TESTS EXECUTED:** Sorted reference checks, expiry, SQL parity, owner isolation, full regression suite, Edge, production build, isolated restart and database readiness.

**TEST RESULTS:** 34 backend, 8 frontend and 8 Edge cases passed. Restart ranking verified 25 of 50 routes from 1,000 events. See [test report](TEST_REPORT.md).

**KNOWN ISSUES:** Endpoint rankings depend on explicit route templates and timings. Error groups require completed fingerprints. Large queries use database aggregation.

**HOW TO RUN:** Regular servers are running. See [Windows startup](README.md).

**HOW TO VERIFY:** [Open Top-K rankings](http://localhost:5175/analytics), send two errors differing only in a numeric user ID, refresh after processing and verify one group with two occurrences. Compare original messages in Log Explorer.

**CONCEPTS IMPLEMENTED:** Hash map, deque expiration, min-heap priority queue, deterministic tie-breaking, weighted averages and bounded selection. [Learning guide](docs/LEARNING_GUIDE.md).

**NEXT PHASE:** 9, Python SDK.

## Phase 9

**PHASE NUMBER:** 9  
**PHASE NAME:** Python SDK  
**STATUS:** Complete for local development

**IMPLEMENTED FEATURES:** Locally installable structured logging, background batching, bounded queue, retry jitter, stable event IDs, flush and shutdown, counters, exception capture, redaction, Python logging handler, optional psutil samples, heartbeats, FastAPI middleware and five standalone examples.

**FILES CREATED:** sdk/python/pyproject.toml, SDK README, logmind_sdk package, tests/test_sdk.py, examples for basic logging, FastAPI, inference, V-SHIELD-style policy and NEXUS-AI-style retrieval, and scripts/verify_sdk.py.

**FILES MODIFIED:** scripts/test.ps1, .gitignore, backend version, frontend version and package metadata, RecentLogs.tsx, Edge suite, README, engineering guides and project tracking files.

**DATABASE AND API CHANGES:** No migration. SDK uses existing bulk ingestion and heartbeat endpoints.

**TESTS EXECUTED:** Local pip install, package dependency checks, example delivery, middleware integration, metrics verification, Python and frontend regression suites, Edge and production build.

**TEST RESULTS:** 66 automated cases passed. Ten stored example and verification events, one duplicate and a connected service in isolated storage. [Test report](TEST_REPORT.md).

**KNOWN ISSUES:** Client buffers are volatile. Use counters to detect failed delivery. Optional metrics require psutil. No publishing or personal project changes.

**HOW TO RUN:** See [SDK installation](sdk/python/README.md). Regular LogMind servers are running.

**HOW TO VERIFY:** Generate an application key, set LOGMIND_API_KEY in the client environment, run the basic example and open Live Logs. See [installed-package verification](docs/DEVELOPMENT.md) for the disposable integration run.

**CONCEPTS IMPLEMENTED:** Producer-consumer queue, background thread, condition variable, batch size and byte bounds, idempotent retries, logging adapters and ASGI interception.

**NEXT PHASE:** 10, alert system.

## Phase 10

**PHASE NUMBER:** 10  
**PHASE NAME:** Alert system  
**STATUS:** Complete for local development

**IMPLEMENTED FEATURES:** Owner-scoped rules, seven metrics, severity, scheduled evaluation, grouping, duplicate prevention, cooldown, acknowledgement, investigation, resolution, automatic recovery, permanent transition history, dashboard notification, in-app notifications and live alert socket delivery.

**FILES CREATED:** backend/app/api/v1/alerts.py, backend/app/models/alerts.py, backend/app/schemas/alerts.py, backend/app/services/alerts.py, backend/migrations/versions/0006_alerts.py, backend/tests/test_alerts.py, frontend/src/Alerts.tsx, frontend/src/AlertNotice.tsx and frontend/src/alerts.css.

**FILES MODIFIED:** Backend main, streams and health tests. Frontend App, Session, Dashboard, package metadata and Edge tests. README, tracking files and engineering guides.

**DATABASE CHANGES:** Migrated to revision 0006. Added alert_rules, alerts and alert_events, including a unique partial index for active alerts per rule.

**API CHANGES:** Alert list, summary, history, rule creation and editing, lifecycle actions and WS /ws/alerts. See [API guide](docs/API.md).

**TESTS EXECUTED:** Lint, formatting, Python, SDK, React, production build, Edge, transition failure and restart tests, migration and integrity checks.

**TEST RESULTS:** 38 backend, 16 SDK, 8 frontend and 9 Edge cases passed. [Test report](TEST_REPORT.md).

**KNOWN ISSUES:** Short peaks between scans may be missed. In-app notices show the newest transition while history stores all transitions. External delivery remains off. Anomaly rules await Phase 11.

**HOW TO RUN:** Regular servers are running. [Startup instructions](README.md).

**HOW TO VERIFY:** Open [Alerts](http://localhost:5175/alerts), choose an application and create a rule for error count above zero. Send an error and check the active list and dashboard. Acknowledge, investigate and resolve, then inspect history and recovery.

**CONCEPTS IMPLEMENTED:** Finite state machine, transaction boundaries, cooldown, partial unique indexes, durable event replay and explicit heartbeat monitoring.

**NEXT PHASE:** 11, machine learning.

## Phase 11

**PHASE NUMBER:** 11  
**PHASE NAME:** Machine learning  
**STATUS:** Complete for local development

**IMPLEMENTED FEATURES:** Isolated Python 3.13 CPU training environment (`ml-venv`), 12-feature minute-window extraction with dataset separation and fingerprint gating, chronological 80/20 Isolation Forest training and 3σ baseline evaluation, data-only JSON tree export with parity validation, background detector scoring loop, owner-scoped ML status/train/history/anomalies APIs, `anomaly_count` alert metric integration, opt-in synthetic scenario generator and the lazy-loaded `/ml` dashboard.

**FILES CREATED:** backend/app/api/v1/ml.py, backend/app/ml/engine.py, features.py, score.py, train.py, `__init__.py`, backend/app/models/ml.py, backend/migrations/versions/0007_ml.py, backend/requirements-ml.txt, backend/scripts/synthetic.py, backend/tests/test_ml.py, frontend/src/MachineLearning.tsx, frontend/src/ml.css and scripts/setup-ml.ps1.

**FILES MODIFIED:** Backend main.py, alerts schema/service and test_health.py. Frontend App.tsx, Session.tsx, Dashboard.tsx, Alerts.tsx, package.json and health.e2e.ts. scripts/setup.ps1, README, tracking files and engineering guides.

**DATABASE CHANGES:** Migrated to revision 0007. Added `ml_models` and `anomalies`, with `(application_id, id)` and `(application_id, detected_at)` indexes and a unique `(application_id, window_start)` constraint.

**API CHANGES:** Added GET `/api/v1/ml/status`, POST `/api/v1/ml/train`, GET `/api/v1/ml/evaluation` and GET `/api/v1/anomalies`. Added `anomaly_count` metric to alert rules. See [API guide](docs/API.md).

**TESTS EXECUTED:** Ruff, format, pytest (backend, ML and SDK), ESLint, Vitest, strict TypeScript, Vite build, isolated Edge E2E (including real training, detection, alert trigger and mobile viewport), migration, readiness, OpenAPI, SQLite integrity and resource measurement.

**TEST RESULTS:** 40 backend, 16 SDK, 8 frontend and 10 Edge cases passed. Startup working set 194.8 MiB excluding the browser. SQLite main file 229,376 bytes. [Test report](TEST_REPORT.md).

**KNOWN ISSUES:** Separate Python 3.13 `ml-venv` required for training. Uncalibrated scores and feature deviations provide context, not proof of root cause. Synthetic benchmarks cannot mix with live data. See [limitations](KNOWN_ISSUES.md).

**HOW TO RUN:** Regular servers are running. Follow [README.md](README.md) for `setup-ml.ps1` and startup instructions.

**HOW TO VERIFY:** Open [Machine learning](http://localhost:5175/ml), select a demo application with at least 60 complete minutes of synthetic or live logs, train the model, review the 80/20 evaluation table, send anomalous minutes and configure an `anomaly_count` rule in [Alerts](http://localhost:5175/alerts).

**CONCEPTS IMPLEMENTED:** Isolation Forest, data-only JSON tree traversal (no pickle deserialization), IEEE 754 `float32` parity, chronological time-split evaluation, 3σ statistical baseline, synthetic labeling, cursor-based incremental inference and decoupled alert triggering.

**NEXT PHASE:** 12, incidents.

## Phase 12

**PHASE NUMBER:** 12  
**PHASE NAME:** Incidents  
**STATUS:** Complete for local development

**IMPLEMENTED FEATURES:** Owner-scoped incident CRUD, scoped evidence attachment (`log`, `alert`, `anomaly`) with redacted point-in-time snapshots, explicit lifecycle transitions (`OPEN` → `INVESTIGATING` → `MITIGATED` → `RESOLVED` / `REOPENED`), human-verified solutions (automatically reset when root cause/resolution changes or on reopen), immutable `incident_events` timeline, real-time `WS /ws/incidents` streaming, the lazy-loaded `/incidents` workspace, and deep links from Alerts, Machine learning, and Dashboard.

**FILES CREATED:** backend/app/models/incidents.py, backend/migrations/versions/0008_incidents.py, backend/app/schemas/incidents.py, backend/app/services/incidents.py, backend/app/api/v1/incidents.py, backend/tests/test_incidents.py, frontend/src/api/incidents.ts, frontend/src/Incidents.tsx and frontend/src/incidents.css.

**FILES MODIFIED:** Backend main.py, streams.py and test_health.py. Frontend App.tsx, Session.tsx, Alerts.tsx, MachineLearning.tsx, Dashboard.tsx, package.json and health.e2e.ts. README, tracking files and engineering guides.

**DATABASE CHANGES:** Migrated to revision `0008`. Added `incidents`, `incident_evidence`, and `incident_events`, with composite indexes for application lists, statuses, evidence, and event timelines plus a unique `(incident_id, kind, ref_id)` constraint.

**API CHANGES:** Added 10 routes under `/api/v1/incidents` (`summary`, `events`, list, create, detail, update, attach/remove evidence, `transition`, `verify`) and enabled real-time streaming on `WS /ws/incidents`. See [API guide](docs/API.md).

**TESTS EXECUTED:** Ruff, format, pytest (backend + SDK), ESLint, Vitest, strict TypeScript, Vite build, isolated Edge E2E (including cross-tenant rejection, resolution gate, human verification badge/count, verified filter, 375px mobile width, and screenshot inspection), migration, readiness, OpenAPI, SQLite integrity and resource measurement.

**TEST RESULTS:** 41 backend, 16 SDK, 8 frontend and 11 Edge cases passed. Startup working set 197.0 MiB excluding the browser. SQLite main file 270,336 bytes. [Test report](TEST_REPORT.md).

**KNOWN ISSUES:** Evidence snapshots capture point-in-time redacted summaries (up to 300 chars). Detail views show the newest 100 timeline events. Automatic incident creation and AI-assisted retrieval belong to Phase 13+. See [limitations](KNOWN_ISSUES.md).

**HOW TO RUN:** Regular servers are running. Follow [README.md](README.md) for startup instructions.

**HOW TO VERIFY:** Open [Incidents](http://localhost:5175/incidents), select an application, create an incident with a linked log/alert/anomaly, move through Investigate → Resolve (with resolution summary) → Verify solution, and filter by Verified only.

**CONCEPTS IMPLEMENTED:** Finite state machine, scoped cross-entity validation, redacted point-in-time snapshots, human-in-the-loop verification invalidation, immutable event sourcing for cursor replay and ticket-authenticated WebSocket fan-out.

**NEXT PHASE:** 13, assistant (scoped TF-IDF retrieval with citations).

## Phase 13

**PHASE NUMBER:** 13  
**PHASE NAME:** Assistant  
**STATUS:** Complete for local development

**IMPLEMENTED FEATURES:** Pure-Python scoped TF-IDF retrieval across owned logs, alerts, anomalies, and incidents with numbered citations (`C1`, `C2`, …), mild ranking boost for human-verified incident solutions, mandatory per-request consent (`422` when false), offline mode and external-provider failure handling (`503` without fallback, `offline_fallback` with warning and citations when allowed), adversarial/prompt-injection flagging, control-character stripping, redaction, audit logging without raw question persistence, and the lazy-loaded `/assistant` workspace.

**FILES CREATED:** backend/app/services/assistant.py, backend/app/api/v1/assistant.py, backend/tests/test_assistant.py, frontend/src/Assistant.tsx and frontend/src/assistant.css.

**FILES MODIFIED:** Backend main.py. Frontend App.tsx, Session.tsx, package.json and health.e2e.ts. README, tracking files and engineering guides.

**DATABASE CHANGES:** None (remains at revision `0008`).

**API CHANGES:** Added `POST /api/v1/assistant/query`. See [API guide](docs/API.md).

**TESTS EXECUTED:** Ruff, format, pytest (backend + SDK), ESLint, Vitest, strict TypeScript, Vite build, isolated Edge E2E (consent gate, offline fallback, adversarial text flagging, citation deep links, 375px mobile width, and screenshot inspection), readiness, OpenAPI, and resource measurement.

**TEST RESULTS:** 42 backend, 16 SDK, 8 frontend and 12 Edge cases passed. Startup working set 197.6 MiB excluding the browser. SQLite main file 270,336 bytes. [Test report](TEST_REPORT.md).

**KNOWN ISSUES:** Lexical TF-IDF over bounded recent slices (up to 400 logs, 100 alerts, 100 anomalies, 100 incidents); no external LLM provider configured. Pattern-based adversarial detection supplements plain-text rendering. See [limitations](KNOWN_ISSUES.md).

**HOW TO RUN:** Regular servers are running. Follow [README.md](README.md) for startup instructions.

**HOW TO VERIFY:** Open [Assistant](http://localhost:5175/assistant), check the consent box, choose Offline TF-IDF or External provider (fallback test), submit a question, and inspect cited records and warnings.

**CONCEPTS IMPLEMENTED:** Sublinear TF-IDF, smoothed IDF, L2-normalized cosine similarity, untrusted-data separation, prompt-injection pattern detection, explicit user consent, graceful offline fallback and citation grounding.

**NEXT PHASE:** 14, reports (scheduled periods and scoped PDF, JSON and CSV downloads).

## Phase 14

**PHASE NUMBER:** 14<br>
**PHASE NAME:** Reports<br>
**STATUS:** Complete for local development

**IMPLEMENTED FEATURES:** Owner-scoped report previews and attachment downloads in JSON, formula-safe CSV, and pure-Python PDF 1.4 (`%PDF-1.4`, Helvetica Type1 fonts, automatic pagination). Aggregates logs, alerts, ML anomalies, incidents, human-verified solutions, top errors, and application heartbeat status across `daily`, `weekly`, `monthly`, or custom IST ranges (up to 366 days). Added `report_schedules` CRUD, IST-aligned `next_run_at` calculation, on-demand run execution, and the lazy-loaded `/reports` workspace.

**FILES CREATED:** backend/app/models/reports.py, backend/migrations/versions/0009_reports.py, backend/app/services/reports.py, backend/app/api/v1/reports.py, backend/tests/test_reports.py, frontend/src/Reports.tsx and frontend/src/reports.css.

**FILES MODIFIED:** Backend main.py and test_health.py. Frontend App.tsx, Session.tsx, package.json and health.e2e.ts. README, tracking files and engineering guides.

**DATABASE CHANGES:** Migrated to revision `0009`. Added `report_schedules` with unique `(owner_id, name)` constraint and `(owner_id, id)` index.

**API CHANGES:** Added `/api/v1/reports/preview`, `/export`, `/schedules`, `/schedules/{schedule_id}`, and `/schedules/{schedule_id}/run`. See [API guide](docs/API.md).

**TESTS EXECUTED:** Ruff, format, pytest (backend + SDK), ESLint, Vitest, strict TypeScript, Vite build, isolated Edge E2E (PDF/JSON/CSV downloads, schedule create/run/disable, 375px mobile width, and screenshot inspection), migration, readiness, OpenAPI, SQLite integrity and resource measurement.

**TEST RESULTS:** 44 backend, 16 SDK, 8 frontend and 13 Edge cases passed. Startup working set 198.2 MiB excluding the browser. SQLite main file 282,624 bytes. [Test report](TEST_REPORT.md).

**KNOWN ISSUES:** Schedule execution is on demand (no background email/cloud delivery). Pure-Python PDF uses ASCII/Latin-1 text and limits application listing to 40 rows. See [limitations](KNOWN_ISSUES.md).

**HOW TO RUN:** Regular servers are running. Follow [README.md](README.md) for startup instructions.

**HOW TO VERIFY:** Open [Reports](http://localhost:5175/reports), select an application and period, download PDF/JSON/CSV exports, and create, run, disable, or delete a scheduled report.

**CONCEPTS IMPLEMENTED:** Pure-Python PDF 1.4 generation with xref byte offsets, CSV formula-injection neutralization, `X-Content-Type-Options: nosniff`, IST-aligned UTC schedule boundaries and owner-scoped multi-domain aggregation.

**NEXT PHASE:** 15, optimization (benchmark 1k through 100k events in guarded stages).

## Phase 15

The guarded benchmark completed through 100,000 events. The final stage verified counts, error totals, p95, search results and an empty processing backlog. The runner now takes three query samples per stage. Available memory varies across runs. See [measurements](TEST_REPORT.md).

## Phase 16

Added recovery, concurrent ingestion, tenant isolation and the SDK-to-report journey to the automated suite. Revision 0010 enables local scheduled snapshots. The regular servers were restarted after a verified backup. Both readiness endpoints returned ready with WAL, foreign keys and FTS5 enabled. See [audit follow-up](REMEDIATION_REPORT.md).

## Phase 17

The [README](README.md) documents clean verification, demo, backup, restoration into a separate directory and returning to the original installation. The recovery test uses a disposable database and the same copy utility as the written procedure. Real traffic and multi-worker deployment are outside local acceptance.

## Local validation after acceptance

The [latest validation report](VALIDATION_REPORT.md) records the hybrid detector comparison and resource-guarded HTTP trials. New training enables the hybrid policy. Historical models retain their original behavior. The [review handoff](docs/REVIEWER_HANDOFF.md) is ready for an authorized assessor. The owner requested local testing only. The optional multi-host deployment and independent assessment are still open.
