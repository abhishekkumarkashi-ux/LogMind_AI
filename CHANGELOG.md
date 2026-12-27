# Changelog

## Unreleased · 2026-12-27

Phase 25 added a Windows recovery check against the checked-out commit and a job summary. Pushes to `ci/phase-25` run the same checks as pushes to `main`.

Phase 24 added [GitHub Actions checks](.github/workflows/ci.yml) for Windows regression tests and OSV advisories. Review packages now include the workflow.

Phase 23 upgraded pydantic-settings, pytest, React Router, Zod and ESLint. The updated dependency tree removed minimatch 10.2.6. The [repeat scan](docs/phase23-osv.json) returned no matches.

Phase 22 added an opt-in [OSV advisory gate](docs/SECURITY.md#phase-22-advisory-checks). The initial scan found matches in five dependencies. No package versions changed.

Phase 21 added manifest-based release verification, repeated migration comparisons and an automated backup and restore check using a synthetic account.

Phase 20 reduced unrelated assistant citations from common words. Added a [repeatable offline evaluation](docs/ASSISTANT_EVALUATION.md) and regression tests for unsupported questions and short numeric search terms.

## Unreleased · 2026-12-26

Phase 19 added account-wide sign-out, idle stream reauthorization, masked key display, duplicate-header checks, expanded SDK and server redaction and [offline dependency verification](docs/SECURITY.md#phase-19-local-verification). All 137 tests passed across the four suites.

Added a read-only endurance preflight and a separate sustained-load verdict. The [endurance guide](docs/ENDURANCE.md) explains the stricter exit status for release checks.

Fixed migration verification against Alembic head. Isolated Edge ports and runtime records from the development servers. Added [optional SDK disk buffering](sdk/python/README.md#optional-crash-recovery), expanded redaction and strengthened [endurance checks](docs/ENDURANCE.md) for failed responses, missing evidence, resource pressure and API shutdown. See the [current audit](CURRENT_AUDIT.md).

Added an opt-in low-memory profile, bounded model reuse, cursor-based worker scans, batched live rendering and guarded local resource diagnostics. See [measurements and limitations](PERFORMANCE_OPTIMIZATION_REPORT.md).

## 0.1.0 · 2026-12-25

### Phase 0
Initialized Git, documented local resource limits and architecture, and defined incremental acceptance gates.

### Phase 1
Added FastAPI health probes, one SQLite installation migration, Windows lifecycle scripts, a responsive React health view, direct and proxied HTTP checks, and backend, component and browser tests. No domain data is created.

## 0.2.0 · 2026-12-25

### Phase 2

Added registration, login, logout, password changes, protected navigation, expiring account sessions, local role management and scoped audit events. Migration 0002 adds the account tables. Browser tests now run against a separate database through scripts/e2e.ps1.

## 0.3.0 · 2026-12-25

### Phase 3

Added owner-scoped application and service CRUD, one-time API keys, expiry, rotation and revocation, heartbeat receipts and a responsive application management page. Revision 0003 creates the registry tables. Browser and backend tests cover the key lifecycle and ownership boundaries.

## 0.4.0 · 2026-12-25

### Phase 4

Added authenticated single and bulk event submission, structured validation, redaction, per-application deduplication, durable background normalization and fingerprints. Revision 0004 adds logs and pending_logs. Application pages show recent events and JSON details. Windows shutdown now drains the API. Added an isolated restart verification script.

## 0.5.0 · 2026-12-25

### Phase 5

Added Log Explorer, filtered search and downloads, account-specific saved filters, sortable cursor pages and trace, request and fingerprint navigation. Revision 0005 introduces SQLite message indexing, synchronization triggers and structured search indexes. The Windows server omits query text from access logs.

## 0.6.0 · Real-time monitoring

Added ticket-authenticated application streams, REST cursor replay, live batch counts and Live Logs with pause, reconnect, filtering, copy and expandable details. Added stream protocol and Edge regression checks.

## 0.7.0 · Dashboard and analytics

Added owner-scoped analytics, date and application filters, current application and service health, charts, historical comparison, timed-event averages and P95. Added API, Edge and restart checks.

## 0.8.0 · Top-K rankings

Added a protected rankings page, five ranking categories, bounded custom K, rolling time windows, calendar queries, deterministic heap selection, SQL fallback, sorted reference checks and restart verification.

## 0.9.0 · Local Python SDK

Added structured logging, thread-safe background delivery, retries, counters, exception capture, heartbeat support, opt-in psutil telemetry, logging and FastAPI adapters, five examples and installed-package verification. Added SDK setup instructions to Applications and SDK checks to the test runner.

## 0.10.0 · Alert management

Added revision 0006 for alert rules, grouped episodes and durable notifications. Added seven rule metrics, four severities, cooldowns, manual transitions, recovery, dashboard and in-app notices, authenticated WebSocket delivery, alert history and rule controls.

## 0.11.0 · Machine learning

Added revision 0007 for versioned local models (`ml_models`) and anomaly findings (`anomalies`). Added an isolated Python 3.13 CPU trainer (`scripts/setup-ml.ps1`), 12-feature minute-window extraction, chronological 80/20 Isolation Forest training and 3σ baseline evaluation, data-only JSON tree export and parity check, opt-in synthetic scenario generator (`backend/scripts/synthetic.py`), background detector loop, owner-scoped ML APIs, `anomaly_count` alert metric integration, and the `/ml` dashboard.

## 0.12.0 · Incidents

Added revision 0008 for `incidents`, `incident_evidence`, and `incident_events`. Added owner-scoped incident CRUD, scoped evidence attachment (`log`, `alert`, `anomaly`) with redacted snapshots, lifecycle transitions (`OPEN` → `INVESTIGATING` → `MITIGATED` → `RESOLVED` / `REOPENED`), human-verified solutions (reset on edit or reopen), live `/ws/incidents` streaming, the lazy-loaded `/incidents` workspace, and deep links from Alerts, ML, and Dashboard.

## 0.13.0 · Assistant

Added pure-Python scoped TF-IDF retrieval (`POST /api/v1/assistant/query`) across owned logs, alerts, anomalies, and incidents with numbered citations, explicit consent enforcement, offline and external-provider fallback modes, adversarial/prompt-injection flagging, redaction, audit logging, and the lazy-loaded `/assistant` page. No database migration or external AI dependency added.

## 0.14.0 · Reports

Added revision 0009 for `report_schedules`, owner-scoped preview and download endpoints (`/api/v1/reports/preview`, `/export` in pure-Python PDF 1.4, JSON, and formula-safe CSV), IST-aligned daily/weekly/monthly schedule CRUD and run-now support, and the lazy-loaded `/reports` workspace.

## Unreleased

Added the Phase 15 isolated Windows benchmark with memory and disk guards. Report previews now fetch only the ranked latency value from SQLite. A guarded load run reached 100,000 events.

Revision 0010 adds automatic local report snapshots and saved downloads. Reports now count verification dates within the selected period and paginate all applications. Added verified database copying, an isolated release checker, an SDK-to-report acceptance test, concurrent delivery coverage and two synthetic ML holdouts.

## Local validation follow-up

- New models use a hybrid decision with training-only ranges and corroborated forest scores. The ML page displays forest, baseline and hybrid metrics. Earlier versions retain forest-only inference.
- Added response-header checks for success and rejected requests, separate HTTP producers, concurrent read and reconciliation checks, and a local source archive with reviewer instructions and per-file digests.
