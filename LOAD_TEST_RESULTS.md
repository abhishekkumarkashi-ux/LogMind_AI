# Controlled local load results

26 December 2026 · [Reproduction guide](LOW_MEMORY_SETUP.md) · [Diagnostic findings](MEMORY_AUDIT_REPORT.md)

**All six stages passed, with retries at 50 and 100 events/s. The separate original two-producer test passed at 200 events/s with 60,000 events reconciled after shutdown.**

## Staged runs

One local Uvicorn worker, no reload, isolated migrated SQLite database per stage, production frontend files served by the API, no live browser. Two asynchronous HTTPX writers share one application and a bounded pool with a rotating authenticated reader. Seed 42, 10% synthetic ERROR events, one second between bursts. No training. For each completed stage, all requests succeeded and all accepted IDs were unique on disk after shutdown. Each had zero rejected events, zero pending rows and one duplicate correctly suppressed on replay. Analytics and report totals matched. SQLite integrity and foreign keys passed.

| Trial | Seconds | Target events/s | Accepted / persisted | Timed HTTP requests | Failed | Mean / p95 ms | Sampled min available MiB | Result |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| Before changes | 30 | 5 | 150 / 150 | 90 | 0 | 55.68 / 125 | 930.5 | Pass |
| 1 | 30 | 5 | 150 / 150 | 90 | 0 | 46.29 / 79 | 888.1 | Pass |
| 2 | 60 | 10 | 600 / 600 | 180 | 0 | 43.49 / 63 | 898.0 | Pass |
| 3 | 120 | 20 | 2,400 / 2,400 | 360 | 0 | 46.37 / 78 | 968.3 | Pass |
| 4 | 300 | 20 | 6,000 / 6,000 | 900 | 0 | 48.03 / 79 | 1,051.4 | Pass |
| 5 first attempt | ~174 | 50 | 8,700 / 8,700 | 510 at 170 s | 0 | 64.51 / 140 at 170 s | 738 at stop | Pressure stop |
| 5 retry | 300 | 50 | 15,000 / 15,000 | 900 | 0 | 55.28 / 94 | 930.2 | Pass |
| 6 first attempt | 35 | 100 | 3,500 / 3,500 | 105 | 0 | 62.22 / 125 | 764 at stop | Pressure stop |
| 6 retry | 300 | 100 | 30,000 / 30,000 | 900 | 0 | 64.04 / 125 | 906.6 | Pass |

The highest completed **low-memory** rate was **100 events/s for 300 seconds**. All successful stages met the requested rate at three timed requests per second. Each produced the expected 10% ERROR-level logs. These are synthetic application events. Failed HTTP requests are counted separately. Replay, setup and final reads are outside the timed sample. p95 uses nearest rank rounded up to a millisecond. No claim of capacity above the tested rate follows.

Before the first baseline, a separate attempt stopped during idle at 699 MiB available and 90% load with no events sent. Stage 5 first stopped at 90% load and stage 6 first stopped at 89% load below the 768 MiB reserve. Both partial runs had zero pending rows at shutdown. Only completed runs went through the final replay and integrity checks. Each retry ran independently after other work and cooldown. No safety threshold changed.

| Completed 300 s run | Shared RSS idle / peak / cooldown MiB | Private peak MiB | Available after cooldown MiB | Peak sampled system CPU | SQLite / WAL peak bytes |
|---|---|---:|---:|---:|---:|
| 20 events/s | 98.32 / 100.92 / 99.36 | 90.07 | 1,221.8 | 19.5% | 4,837,376 / 4,556,752 |
| 50 events/s | 95.84 / 105.95 / 101.82 | 89.68 | 1,072.4 | 31.4% | 12,070,912 / 5,459,032 |
| 100 events/s | 95.55 / 107.00 / 101.20 | 89.29 | 1,272.2 | 22.9% | 23,707,648 / 13,925,632 |

The 20 events/s stage reused the series interpreter. Both retries started new interpreters. Peak values are five-second observations. The growth surveys saw Windows memory compression increase 199.78 MiB in the successful 50 events/s run and an IDE process increase 149.36 MiB in the successful 100 events/s run. Defender grew 64.39 MiB at the last survey before the first 100 events/s stop. Working set changes include paging and shared pages.

Local evidence under `.runtime/audit/` for 20261226 uses suffixes 110522-916248 (initial stop), 110643-461211 (baseline), 111153-274073 (stages 1–5), 112829-006236 (50 retry), 113403-162380 (100 stop) and 113817-691541 (100 retry). Individual invocations are labeled stage-1 internally. Use seconds and eps to identify the workload. Component probes are components-110824 and components-113700. Raw machine observations stay outside the review bundle.

## Original two-producer workload

The [original script](docs/LOCAL_DEPLOYMENT.md) runs two Windows producer processes, two accounts, one API and two rotating reads per second. Each writer sends 100 events per second by default. The previous one-minute 40 events/s pass and the four interrupted 300-second trials are recorded in [validation history](VALIDATION_REPORT.md). The original test is API-only. The instrumented repeat used the standard profile, with `--observe` for server timings, separate child RSS and post-load replay. The staged single-account runs above use client timings and a different request mix.

**Passed at 200 events/s for 300 seconds.** Local evidence file stem `soak-100-20261226-114356`. Both producers inserted 30,000 events. The server observed 1,200 timed requests at 4 requests/s, zero failures, 80.44 ms mean and 157 ms p95. The two 100-event replays inserted zero extra rows. Each account reconciled its own 30,000 events and 3,000 synthetic errors in analytics and reports. The final SQLite quick check passed with 60,000 rows and zero pending. This was the highest verified five-minute rate on this machine. It is one trial with a specific burst size and traffic mix.

| Client operation | Requests | p50 ms | p95 ms | p99 ms |
|---|---:|---:|---:|---:|
| Producer 0 | 300 | 62 | 140 | 844 |
| Producer 1 | 300 | 63 | 156 | 859 |
| Search | 200 | 31 | 109 | 703 |
| Overview | 200 | 94 | 218 | 579 |
| Report preview | 200 | 78 | 140 | 156 |

The guard observed a minimum of 998 MiB available. Five-second samples missed that brief low and measured a minimum of 1,041.1 MiB. API plus reader RSS went from 97.62 to 110.19 peak and 102.46 MiB at completion. Private memory peaked at 92.96 MiB. The two producer children together peaked at 51.57 MiB and exited. Memory compression showed the largest sampled increase at 123.59 MiB. System CPU peaked at a sampled 19.2%. The database reached 47,779,840 bytes and WAL reached 8,726,192 bytes.

The high p99 values warrant investigation before setting a service objective. Five minutes of isolated loopback traffic cannot establish long-run stability, multi-host behavior, independent security assurance or production readiness.
