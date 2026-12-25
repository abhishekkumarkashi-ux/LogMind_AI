# LogMind AI project audit

> Historical assessment before fixes. See the [remediation report](REMEDIATION_REPORT.md) for updated findings and test evidence.

**26 December 2026 · Phase 15 in progress · 77/100**

**Decision — Hold the release.** The current Windows workspace supports a local demonstration. A fresh copy of commit `b23914b` cannot import the API. Fix the missing dependency before distributing the repository or relying on a clean installation.

The strongest evidence is in data integrity. Earlier restart tests recovered 1,000 events, handled 100 duplicate replays and preserved export order. The current backend passed all 48 tests. The largest completed load stage verified 50,000 events. The remaining work centers on reproducible installation, recovery, resource limits and evidence for the full user journey.

## Scorecard

The score assesses the local, single-worker product against its [implementation plan](IMPLEMENTATION_PLAN.md). The weights are this reviewer's judgment. Each row awards points for demonstrated behavior and withholds points for the gaps listed. The score is independent of phase count. A startup failure blocks release regardless of the total.

| Area | Points | Basis for the score |
|---|---:|---|
| Product workflows | 18/20 | Ingestion through investigation, alerts, incidents, retrieval and reports have tests. Manual schedule behavior and export limits can surprise users. |
| Architecture and data integrity | 13/15 | Migrations, transactional pending work, deduplication and restart evidence are strong. SDK buffers can lose events on abrupt exit. |
| Access control and privacy | 12/15 | Tests cover account isolation, roles, session expiry, request guards and assistant consent. Pattern-based redaction has limits. The broader Phase 16 review is open. |
| Automated verification | 12/15 | Backend, SDK, frontend and Edge suites have passing results. The complete cross-feature journey and concurrent client scenarios lack current sign-off. |
| Performance | 7/10 | Five guarded stages passed. The 100,000-event stage stopped early. Query measurements are individual samples. |
| ML and assistant quality | 7/10 | Time-based evaluation, a baseline and cited answers support review. Anomaly recall trails the baseline. Retrieval quality lacks a labeled evaluation set. |
| Release and recovery | 4/10 | Setup and migration scripts exist. The committed startup failure and missing restore rehearsal prevent reproducible acceptance. |
| Documentation | 4/5 | Detailed decisions, tests and limitations are available. The clean setup and recovery procedure still needs independent reproduction. |
| **Total** | **77/100** | **Local demonstration supported. Release blocked.** |

## Findings in priority order

### 1. Blocker — The committed API cannot start

**Reproduced during this audit.** I extracted the committed backend application from `b23914b` into a temporary directory and ran `from app.main import app` with the installed project interpreter. The import failed with `ImportError: cannot import name 'latency_p95' from 'app.services.analytics'`. The same import in the working tree returned version 0.14.0.

[reports.py](backend/app/services/reports.py#L18) imports the helper at startup. Its definition in [analytics.py](backend/app/services/analytics.py#L16) is an uncommitted change. The [benchmark](backend/scripts/benchmark.py) and its [tests](backend/tests/test_benchmark.py) are also untracked. A working-tree test run cannot establish that another checkout contains these files.

**Close when** the helper and its caller ship together, the benchmark files are tracked, and a fresh checkout imports the API, migrates an empty database, passes readiness and runs the suite without local source changes. Add that check to release verification.

### 2. High — Capacity above 50,000 events remains unverified

The [Phase 15 run](TEST_REPORT.md#phase-15-performance-checks) used a temporary SQLite database and one in-process client. It submitted 100 events per batch and waited for processing after each batch.

| Events | Added events/s | Search | Dashboard | Report preview |
|---:|---:|---:|---:|---:|
| 1,000 | 2,328.5 | 28.6 ms | 50.4 ms | 68.7 ms |
| 10,000 | 1,947.2 | 16.0 ms | 60.2 ms | 57.4 ms |
| 50,000 | 1,802.0 | 52.1 ms | 243.0 ms | 149.4 ms |
| 100,000 | Stopped | — | — | — |

Available system memory reached 757 MiB during the last stage, below the 768 MiB reserve. This establishes that the guard worked. It does not identify which process consumed the memory. At 50,000 events the dashboard was the slowest measured read. Profile it first if repeated measurements confirm that pattern.

**Close when** the [guarded run](README.md#guarded-performance-check) completes through 100,000 with the same limits and reconciles counts, search, latency and pending jobs. Record repeated timings and a separate concurrent-client run before making sustained capacity claims.

### 3. High — Recovery and whole-product acceptance are incomplete

The [test history](TEST_REPORT.md) documents restarts, duplicate handling, migrations and per-feature browser flows. A restart exercises the existing data files. Restoring a separate installation from backup tests a different failure mode. The plan also requires one connected journey across features.

**Close when** a clean installation restores a backup into isolated storage and verifies integrity, ownership, event IDs and counts. Record one run from registration through SDK ingestion, restart, live search, analytics, alert, trained anomaly, incident, cited retrieval and report download. Include a second account to verify isolation.

### 4. Medium — Report labels can mislead readers

- [Reports.tsx](frontend/src/Reports.tsx) displays “Next run” and enabled status. The [schedule handler](backend/app/api/v1/reports.py) generates on demand. A monthly preview covers 30 days, while the next monthly boundary is the first of the month. Label manual execution and distinguish rolling dates from calendar boundaries.
- [Report aggregation](backend/app/services/reports.py#L233) counts all currently verified solutions in scope. A report for an earlier period can include later verifications. Label this figure “currently verified” or filter by verification date, then test a verification outside the selected range.
- [PDF rendering](backend/app/services/reports.py#L380) lists only the first 40 applications and strips non-ASCII characters. The totals include the full scope. Paginate every application or disclose omitted rows in the file. Verify a 41-application export and non-ASCII names against JSON.

### 5. Medium — The simpler anomaly baseline performed better

On the recorded 30-minute synthetic holdout, Isolation Forest detected 4 of 6 episodes, with 58.3% recall and F1 of 0.70. The three-sigma baseline detected 6 of 6, with 100% recall and F1 of 0.96. Both had a 5.56% false-positive rate. This is a small synthetic sample. It cannot establish performance on real incidents.

**Close when** multiple independent scenarios report episode recall, false positives and detection delay for both methods. Keep the baseline visible. For the assistant, score relevant citations and correct abstentions on a fixed set of questions with known answers.

## Evidence and limits

| Evidence | What was verified |
|---|---|
| Fresh audit checks | Isolated committed import failed. Local import succeeded. Backend pytest passed 48 tests in 28.26 seconds. Git status confirmed the missing tracked changes. |
| Earlier Phase 15 run | 48 backend, 16 SDK and 8 frontend tests passed, along with lint, formatting and production build. The 48 fresh tests overlap this total of 72. |
| Earlier Phase 14 run | 13 Edge tests passed, including report downloads and mobile layout. Database revision 0009 passed integrity and foreign-key checks on the regular installation. |
| Review boundaries | Source and test review plus targeted execution. No new load run, browser suite, clean Windows install, backup restoration, independent penetration test or real-world ML evaluation was performed during this audit. |

The [work queue](TASKS.md) records Phases 0–14 complete. Phase 15 remains open. This interim assessment does not close Phase 16 or Phase 17. Optional distributed work is excluded from the score.
