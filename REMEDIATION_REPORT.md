# LogMind AI · Audit follow-up

**26 December 2026 · Windows local edition · Database revision 0010**

**89/100 for local use, up from 77/100.** The startup blocker is fixed. The committed project passed a clean installation check. The current recommendation is to use the single-worker local build for demonstrations and controlled evaluations. The evidence does not cover public deployment.

| Validation | Outcome |
|---|---|
| Committed source, isolated installation | Passed on `fec2dc6`. Fresh Python 3.12 environment and npm install, existing Python 3.13 ML environment |
| Python backend and SDK | 53 and 16 passed |
| React and Microsoft Edge | 8 component and 13 browser tests passed |
| Lint, type checking and build | Backend Ruff checks, ESLint, TypeScript and Vite passed |
| Database | Clean and repeat migration passed. Both regular readiness endpoints returned revision 0010 |

**90 tests passed** across the clean verification and separate isolated Edge suite. The clean check used a temporary copy on the existing Windows machine. No external service was required for detection, retrieval or reporting.

The release blocker in the [original audit](AUDIT_REPORT.md) was a missing tracked dependency. A local checkout could import the API while a copy of the committed source failed. Commit `0fe1acc` added the required percentile helper and benchmark files. Commit `fe54f69` added recovery, automatic reports, regression tests and release verification. Commit `fec2dc6` normalized temporary Windows paths so Vite uses one consistent project location.

## What changed for the operator

| Earlier finding | Change | Evidence |
|---|---|---|
| API startup failed from Git | The committed application contains both the report import and the shared SQL percentile function. | [Release check](scripts/verify_release.py) extracts the committed revision and migrates an empty database twice. |
| Capacity above 50,000 unknown | The guarded benchmark reached 100,000 events. The updated runner records three timings and a median. | [Measurements](TEST_REPORT.md#final-benchmark-on-schema-0010) include successful and interrupted runs. |
| Recovery and end-to-end evidence missing | Added a verified SQLite copy utility and a workflow that restarts the API on restored data. | [Acceptance tests](backend/tests/test_acceptance.py) cover real SDK delivery, restored history, live events, search, analytics, training, an anomaly, alert, incident, verified fix, citations and exports. |
| No automatic report production | Enabled schedules run inside the API for active writers. A single latest snapshot survives restarts. | [Schedule tests](backend/tests/test_reports.py) cover owner isolation, calendar boundaries, repeat scanning, disabling and changing periods. |
| Historical report counts included later verifications | Verification timestamps now fall within the selected date range. Open counts still reflect the generation time. | A regression check excludes a verification recorded after the requested interval. |
| PDF silently omitted applications and text | All applications paginate. WinAnsi names retain accents. Unsupported characters use explicit Unicode escapes. | The PDF test checks the accented 41st entry on a two-page export. Use CSV or JSON for original Unicode text. |
| ML and citation quality lacked comparison evidence | The dashboard shows detected episodes and highlights a better baseline. Added two independent synthetic runs and four fixed assistant queries. | Both relevant queries returned the verified incident first. Both unrelated queries returned no citations. |

## Operating notes

- **Reports** — Automatic output covers the most recent completed IST calendar day, Monday–Sunday week or month. The worker checks every 30 seconds. Missed periods coalesce into one snapshot. Manual runs replace it with a rolling preview. The **Current** link generates a fresh export without replacing the saved file.
- **Recovery** — The local database was backed up before migration to `%LOCALAPPDATA%\LogMindAI\data\backups\before-0010-20261226-022539.sqlite3`. Keep it private. The [recovery instructions](README.md#backup-and-recovery) restore into a different directory and preserve the original. The rehearsal used synthetic data.
- **ML** — On both new synthetic holdouts the baseline detected six of six episodes, while Isolation Forest detected four. This evidence supports reviewing baseline results alongside forest alerts. It does not establish which method works best on live traffic. The existing detector remains active.
- **Performance** — The final 100,000-event stage on schema 0010 measured medians of 67.0 ms for search, 440.6 ms for overview and 265.2 ms for report preview. At least 877 MiB remained available at sample times. The last 50,000 additions averaged 581.9 events/s including throttling and processing. These are local, serial, in-process measurements. A separate simultaneous-request test checked correctness under duplicate delivery and isolated reads.
- **Scope** — This review covers the single-worker Windows project. Long-running mixed traffic, independent penetration testing, remote deployment, and distributed processing remain outside the verified scope. SDK events buffered only in memory can still be lost on abrupt exit. Follow the [SDK guide](sdk/python/README.md) for flushing and shutdown.

## Updated scorecard

This is a judgment against the original local-use rubric. Test counts and the score measure different things.

| Area | Original | Now | Why |
|---|---:|---:|---|
| Product workflows | 18/20 | 19/20 | Automatic generation and complete application pagination. Native PDF script support remains limited. |
| Architecture and integrity | 13/15 | 13/15 | Recovery verified. SDK buffering remains volatile. |
| Access control and privacy | 12/15 | 12/15 | Additional cross-account checks passed. Redaction remains pattern based. |
| Automated verification | 12/15 | 14/15 | Connected workflow, concurrent retries and committed-source verification. Limited extended-load coverage. |
| Performance | 7/10 | 9/10 | 100,000 events reached with the guard intact. Mixed-client capacity remains unknown. |
| ML and assistant | 7/10 | 8/10 | Additional holdouts and labeled questions. Synthetic recall and small retrieval sample remain limitations. |
| Release and recovery | 4/10 | 9/10 | Fresh install and isolated restore passed. Existing OS and ML runtime reused. |
| Documentation | 4/5 | 5/5 | Added executable release, backup, recovery and demo instructions. |
| **Total** | **77/100** | **89/100** | **Local acceptance passed.** |

See [full test history](TEST_REPORT.md), [operating instructions](README.md) and [known limitations](KNOWN_ISSUES.md).
