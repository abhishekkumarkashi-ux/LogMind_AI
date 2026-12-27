# LogMind AI audit | 27 December 2026

**93/100 for the local single-worker edition.** All 158 tests passed in the Phase 24 Windows rehearsal. The local demo is ready. Production readiness remains unverified. The score stays at 93 because the next two points require a second Windows installation and independent privacy review.

This evidence review covers uncommitted changes through Phase 24 on base `bd0fc96`. The draft ZIP SHA-256 was `0276c6fe8a9ef191c1fe632dd68f1f2fb424eaa2ffc0090a16c8591656aee3ea`. The ZIP and all 213 corresponding workspace files matched its manifest before this report update. The archive retains the earlier audit. Test results below come from the [verification log](TEST_REPORT.md). The eight categories and weights follow the [earlier assessment](REMEDIATION_REPORT.md) and reflect reviewer judgment.

## What changed since Phase 19

- **Dependency remediation.** The [initial scan](docs/phase22-osv.json) returned 24 advisory records across five packages. The [updated inventory](docs/phase23-osv.json) returned zero matches across 425 distinct versions. The local Phase 24 scan confirmed that result. The Phase 21 ZIP still contains the older dependencies.
- **Recovery.** The Phase 23 release verifier migrated twice to revision 0010. After a synthetic account changed, the backup and restored database both matched the original SQL dump.
- **Assistant.** On [18 synthetic questions](docs/ASSISTANT_EVALUATION.md), citation precision rose from 16/25 to 16/16 and correct abstentions from 2/6 to 6/6. These questions informed the fix. Field accuracy remains unknown.
- **Automation.** The [workflow](.github/workflows/ci.yml) passed actionlint and a local rehearsal. GitHub-hosted execution, scheduled checks and branch requirements remain unverified.

## Scorecard

| Area | Before | Now | Evidence and remaining limitation |
|---|---:|---:|---|
| Product workflows | 19/20 | 19/20 | Edge exercised accounts, application keys, Explorer, streaming, dashboards, rankings, alerts, ML, incidents, assistant and reports. The built-in PDF renderer escapes unsupported glyphs. |
| Architecture and integrity | 13/15 | 14/15 | Restore and concurrent delivery tests passed. The optional SDK spool survived abrupt process exit and cleared a duplicate receipt. A full spool can reject new events. |
| Access control and privacy | 12/15 | 13/15 | Account isolation plus new redaction tests for signed links, passcodes and webhook URLs in SDK and backend. Pattern matching has limits. Independent review remains open. |
| Automated verification | 13/15 | 15/15 | All four suites passed in fresh local environments. Six simulated cases checked advisory failures and retry behavior. |
| Performance | 9/10 | 10/10 | The [Kaggle one-hour run](KAGGLE_VALIDATION.md) reconciled 360,000 events with zero failed requests and a clean exit. Local Windows endurance remains RAM-limited. |
| ML and assistant | 8/10 | 8/10 | [Synthetic evaluation](VALIDATION_REPORT.md) detected 30/30 episodes for both hybrid and baseline. Field accuracy and broader retrieval quality remain unknown. |
| Release and recovery | 9/10 | 9/10 | Synthetic backup and restore passed again. Earlier clean install used this same computer. No second-machine check of this working tree. |
| Documentation | 4/5 | 5/5 | Status and test history distinguish reruns from historical evidence. Added endurance and SDK recovery instructions. |
| **Total** | **87/100** | **93/100** | **Six points gained. Two further points require evidence.** |

## Phase 24 local verification

| Command or check | Result |
|---|---|
| Setup and dependency checks | Fresh Python 3.12 and 3.13 environments. Matched 42 backend pins, 6 ML pins and 301 installed npm entries. The OSV inventory also includes optional platform packages. |
| `scripts/test.ps1` | Backend 117/117, SDK 20/20, React 8/8. Ruff, ESLint, TypeScript and the production build passed. Rollup discarded misplaced Zod annotation comments. |
| `scripts/e2e.ps1` | Edge 13/13, including account-wide sign-out and masking and revealing issued keys. Isolated API and web servers shut down. |
| **Total** | **158/158 tests passed on the development computer.** |

The earlier 84/85 result reflected a stale test expectation. [Migration verification](backend/tests/test_health.py) now compares the upgraded database to Alembic head and completes the repeat upgrade and downgrade in a temporary database. The Edge suite uses ports 8011 and 5176, its own runtime records and a new temporary database.

The [SDK spool](sdk/python/README.md#optional-crash-recovery) is opt-in. Logging writes synchronously to a private local SQLite file when enabled. Redacted bodies remain in plaintext until acknowledged. The crash test used a real subprocess exit and a simulated server receipt. The existing acceptance journey separately exercises real SDK delivery and recovery.

## Historical endurance findings | 26 December 2026

The following runs predate the dependency upgrades. The one-hour workload has not been repeated on the Phase 24 snapshot.

The [runner](kaggle_endurance_runner.py) now checks HTTP responses, replay counts, queue drain, both totals, SQLite integrity, enabled ML probes, memory evidence and process shutdown. It uses unique staging directories and samples the actual API worker. An earlier 1,500-event trial measured the Windows launcher and exited abnormally. That result is excluded.

- **Windows smoke test passed.** Six seconds at 100 events/s with ML disabled. All 600 IDs persisted uniquely, 8 timed HTTP requests succeeded, replay inserted zero and identified 100 duplicates. Analytics and reports each returned 600 events and 60 errors. Ingest p95 was 40.913 ms. The API exited cleanly. The minimum sampled free memory was 769.6 MiB. No long-term memory trend can be inferred from this run.
- **Longer trials stopped.** With ML enabled the first baseline had 720.7 MiB free. Another run fell to 501.6 MiB. The ML probes ran successfully in the first interrupted trial, but this cannot establish sustained detection. A 35-second non-ML attempt stopped after about 10 seconds at 748.1 MiB and stored all 1,100 accepted IDs. The safety floor stayed at 768 MiB.
- **Kaggle.** The [strict release workload](KAGGLE_VALIDATION.md) passed after correcting Linux port reuse. The notebook is private. No independent security assessment took place.

## Evidence needed for 95+

1. **Release, up to one point.** Verify the final source snapshot on a second Windows machine. Install dependencies from scratch, migrate twice, run all suites, back up, restore into an empty directory and compare the restored data. Preserve the tested revision and results.
2. **Privacy, up to one point.** Arrange an [independent review](docs/REVIEWER_HANDOFF.md) of account isolation, exports, consent, redaction and disk-spool handling. Resolve findings and record a retest.
3. **ML and assistant quality.** Evaluate representative labeled events and questions with approval. Compare against the existing baseline and measure citation correctness, abstention and false alarms. Keep the optional distributed phase separate from local acceptance.
