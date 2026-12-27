# Local deployment verification

For the separate single-process stages see [low-memory setup](../LOW_MEMORY_SETUP.md) and [measurements](../LOAD_TEST_RESULTS.md). For the original workload below, append `--observe` to record server-side timings and aggregate child RSS in `.runtime/audit` and verify one replay per producer. Keep the standard profile for an original-settings comparison.

## What runs

The fixture starts one Uvicorn worker on an ephemeral loopback port and two independent Windows producer processes. Each producer has its own synthetic account, application and API key. Each sends one HTTP batch per second. Two authenticated readers concurrently rotate between log search, dashboard overview and report preview. Origin and session controls stay enabled. No external endpoint is configurable.

The fixture migrates a new temporary database before starting. The temporary directory is removed after the run. It never intentionally targets the user's running API. Avoid concurrent builds on low-memory machines. From the repository root with the development environment installed, run the following.

```powershell
Push-Location backend
try {
    & "$env:LOCALAPPDATA\LogMindAI\venv\Scripts\python.exe" -m scripts.soak --seconds 300 --batch-size 20
    if ($LASTEXITCODE -ne 0) { throw 'Load validation incomplete' }
} finally { Pop-Location }
```

To reproduce the completed 60,000-event run, set `$env:LOGMIND_PROFILE = "standard"` and use `--seconds 300 --batch-size 100 --observe` in the command above. A batch size of 20 gives 40 events/s aggregate, 12,000 events over five minutes. Batch size 100 targets 200 events/s. Duration accepts 10 through 3,600 seconds. Run extended trials only with enough spare memory and disk space.

## Acceptance

- The normal memory and disk guards apply. Stop at or above 90% system memory load, below 768 MiB available physical memory or below 1 GiB free disk. The parent checks between operations. An interrupted run is incomplete.
- Every successful batch must report the expected insert count. Each producer and the read loop must reach at least 95% of their scheduled requests. Any unexpected HTTP error fails the run.
- Search and aggregate responses must stay inside each synthetic account. The end-of-run overview and preview must agree with per-account totals and the deterministic ten-percent error rate.
- After worker drain and API shutdown, SQLite must contain the expected total, zero pending jobs and a successful quick check.
- Report per-route sample counts and nearest-rank p50, p95 and p99 timings. The read timings include response decoding. Producer timings include HTTP serialization and delivery through receipt of the response body. These are local observations without an external service-level objective.

## What a distributed deployment still needs

| Decision | Existing behavior | Required staging evidence |
|---|---|---|
| Database and migrations | Single SQLite database, WAL, local files, SQLite-specific queries and FTS | A supported shared database adapter, migration and rollback rehearsal with count, search, export and ownership parity |
| Jobs and notifications | Alert, report, log and model workers start inside the API | Exclusive job ownership or idempotent distributed delivery, replay and failover without duplicate notifications |
| WebSockets | Tickets and wakeups live inside one process | Shared ticket and event state with account isolation, bounded buffering and reconnect recovery through different replicas |
| Rate and resource limits | Per-process counters, lock and queue | Shared limits, bounded backlog and per-instance resource measurements during rolling restarts |
| Networking and operations | Trusted loopback hosts and browser origins | An approved target with transport protection, secret management, operator monitoring, restore tests and an explicit rollback owner |

Do not scale the current Uvicorn worker count to simulate distributed support. The local exercise measures separate clients using a single API. The future deployment owner must set service objectives and approve the environment before live testing.
