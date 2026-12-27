# LogMind AI | Kaggle validation, 26 December 2026

## Strict sustained-load result

**PASS** on [Kaggle version 2](https://www.kaggle.com/code/abhishekkumarkashi/logmind-ai-one-hour-release-verification?scriptVersionId=388476597) (private). Run `a470f71e` started at 14:14:26 UTC and ended at 15:14:59 UTC. Measured load time was 3,600.64 seconds. Kaggle provided four CPU cores and 31.35 GiB RAM. A separate 65-second smoke run first accepted all 6,500 events with 93 successful timed requests and passing ML checks.

| One-hour metric | Verified result |
|---|---:|
| Target | 100 events/s, 100 per batch |
| Expected / accepted / persisted / distinct | 360,000 each |
| Successful / failed timed requests | 5,089 / 0 |
| Ingest / read / search / overview / report requests | 3,600 / 1,408 / 59 / 11 / 11 |
| Ingest p50 / p95 / p99 | 38.564 / 76.625 / 89.875 ms |
| API RSS initial / peak / final | 94.09 / 102.14 / 102.14 MiB |
| RSS increase / fitted slope | 8.05 MiB / 5.558 MiB per hour |
| API CPU mean / peak | 6.0% / 14.9% |
| Final database / WAL | 305.84 / 0 MiB |
| Replayed inserts / duplicates | 0 / 100 |
| Pending after drain / shutdown | 0 / 0 |
| Final overview / preview latency | 2,270.82 / 819.39 ms |

Both analytics and report preview returned 360,000 logs including 36,000 synthetic error events. Those application errors were intentional. No timed HTTP requests failed. SQLite quick and foreign key checks passed and the API exited with code 0. The trained model scored 30 windows before load and 31 afterward, with anomalies rising from 13 to 14. These probes verify that detection still worked after load. They do not measure field accuracy.

The notebook printed the matching version 2 source fingerprint below. Kaggle saved `ENDURANCE_TEST_REPORT.md` and `endurance_timeseries.csv` (122 time-series rows) with separate smoke outputs. This summary transcribes the saved report. The workload used a single local API worker inside Kaggle, with synthetic clients and no public network traffic to the API.

## Earlier four-hour notebook

The private notebook **LogMindAI Multi-Hour Endurance Test**, version 1, reported PASS for run `aacb0ac5`. Its saved report covers 09:14:28 through 13:15:20 UTC including setup and shutdown. The runner predates the separate sustained-load verdict. These measurements establish historical performance on Kaggle, not a Windows capacity limit.

| Metric | Observed result |
|---|---:|
| Target | 200 events/s for 14,400 seconds |
| Accepted / persisted / distinct | 2,880,000 / 2,880,000 / 2,880,000 |
| Failed timed HTTP requests | 0 of 34,638 |
| Replay inserted / duplicates | 0 / 100 |
| Pending after shutdown | 0 |
| Ingestion p50 / p95 / p99 | 35.612 / 69.966 / 79.669 ms |
| Sampled API RSS initial / peak / final | 102.39 / 109.58 / 106.19 MiB |
| Final analytics overview / report preview | 19.678 / 6.164 seconds |

Analytics and report preview both counted 2,880,000 events and 288,000 errors. SQLite quick and foreign key checks passed. The ML probe increased the recorded anomalies from 13 to 14. The final analytics and report queries took seconds even with fast ingestion. Profile those queries separately before drawing conclusions about interactive performance.

## One-hour release verification

The separate private notebook **LogMind AI - One Hour Release Verification** uses CPU only and generates synthetic data. The notebook contains backend source, migrations, the synthetic generator and the runner. Keep it private. No local data directory, credentials, environment files, SDK or frontend were included.

Version 1 passed the 65-second smoke test with all 6,500 events, zero failed requests out of 93 and both ML probes. The subsequent preflight could not bind port 8000 immediately after a clean server exit. The one-hour workload did not start in version 1.

Version 2 uses POSIX socket address reuse during preflight, followed by a listen check. Windows keeps exclusive behavior. The [local tests](backend/tests/test_endurance.py) verify that a live listener still blocks startup. All 30 endurance tests and runner lint and formatting passed.

Version 2 embedded source archive SHA-256 is `4bc61141cbb88d7ec22976e920e84f5afa7567411cc19afc7e4843838a82b7a9`. The [acceptance criteria](docs/ENDURANCE.md#acceptance) require a separate sustained-load PASS.
