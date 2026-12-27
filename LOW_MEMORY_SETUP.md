# Low-memory setup for LogMind AI

Use Windows PowerShell from the project root. The project uses Python 3.12 for the server and Python 3.13 for its separate CPU trainer. Install dependencies with the normal [setup](README.md#run-on-windows) on a new installation. Existing installations can add the monitoring dependency alone.

```powershell
$py = "$env:LOCALAPPDATA\LogMindAI\venv\Scripts\python.exe"
& $py -m pip install "psutil==7.2.2"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts/check_resources.ps1
```

## Opt in for a shell

```powershell
$env:LOGMIND_PROFILE = "low_memory"
$env:BENCHMARK_MIN_AVAILABLE_RAM_MB = "768"
```

Set the profile before starting the API. The regular launcher uses one Uvicorn worker without reload. The profile can also be set in the local backend environment file. Shell variables take precedence. Explicit settings such as a pre-existing pending limit take precedence over profile defaults. Restart the application after changing settings. To revert, set `$env:LOGMIND_PROFILE = "standard"` and restart. Do not run the desktop launchers against a different checkout's live database.

| Setting | Standard | Low memory | Validation |
|---|---:|---:|---|
| LOGMIND_PENDING_LOG_LIMIT | 4096 | 500 | 100–100,000 outstanding durable rows |
| LOGMIND_LOG_BATCH_SIZE | 64 | 50 | 1–100 rows per processing pass |
| LOGMIND_SQLITE_CACHE_KIB | 2000 | 1024 | 256–8192 KiB suggested page cache per connection |
| LOGMIND_MODEL_CACHE_ENTRIES | 4 | 2 | 1–16 decoded model versions |
| LOGMIND_ML_TRAINING_ENABLED | true | true | Boolean. Set false explicitly to prevent training requests while leaving inference available. |
| LOGMIND_BUSY_TIMEOUT_MS | 3000 | 3000 | 100–10,000 ms |
| BENCHMARK_MIN_AVAILABLE_RAM_MB | 768 | 768 | Audit process environment only. Increasing the floor is supported. Lower values are rejected. |

The outbox is durable SQLite data. When its budget is full the API returns HTTP 503 with Retry-After. Retry with unchanged event IDs. Previously committed log rows remain available. The in-memory wakeup queue holds a single signal. API bulk input is capped at 100 events. SQLAlchemy stays at two connections with no overflow. CPU training uses one job in a separate interpreter and remains available through **Train model**. No timed test trains a model. The rolling live view keeps 300 rows, batches rendering at 100 ms and leaves stored history intact. Use Explorer for historical pages.

## Reproduce the controlled measurements

Close only applications you no longer need. Inspect free physical memory and page file use before running. Do not run concurrent development servers, browsers or builds during the timed workload. Stop this project's regular servers first if running. The fixture allocates its own temporary directory and ephemeral loopback port.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts/stop.ps1
Push-Location frontend
try {
    npm.cmd run build
    if ($LASTEXITCODE -ne 0) { throw 'Frontend build failed' }
} finally { Pop-Location }
& $py scripts/memory_audit.py --series --concurrency 2 --seed 42
if ($LASTEXITCODE -ne 0) { throw 'Series incomplete. Inspect the last results.jsonl entry.' }
```

Stages are 30 s × 5, 60 s × 10, 120 s × 20, 300 s × 20, 300 s × 50 and 300 s × 100 events/s. The next stage requires the preceding stage to pass. Each stage has a ten-second idle phase, a timed interval and a ten-second cooldown. It requires an empty backlog, exact stored counts, one intentionally replayed duplicate, application totals from analytics and reporting, and clean integrity and foreign-key checks. Only the isolated mode can inspect the database directly. To reproduce a single measurement, use `--duration 30 --rate 5` instead of `--series`. Compare like-for-like on the same hardware.

The script prints a unique output folder under `.runtime/audit`. CSV and JSON observations are appended during the run. The stage summary and query plans are written to `results.jsonl`. Treat telemetry as private. Reported latency percentiles use nearest rank in 1 ms buckets with a final overflow bucket at 2001 ms. Setup and verification traffic are excluded. A first interrupt requests shutdown. Let the worker drain. A partial run cannot qualify as a pass.

The separate `--target` option is only for an explicitly authorized installation of LogMind. It requires `--authorize-writes`, an HTTPS origin or loopback HTTP and creates an isolated synthetic account and application that remain on the target. It never supplies existing credentials. It cannot measure remote process memory, foreign keys or file integrity. No remote target was used in this audit.

## Other probes

```powershell
& $py scripts/resource_monitor.py desktop --seconds 30
& $py scripts/profile_components.py
```

Run these separately from the series. The first samples launcher PIDs when present. The second prepares a synthetic model in temporary storage, profiles decoded allocations, and times 50 single-window artifact loads and predictions. Run the [original two-producer test](docs/LOCAL_DEPLOYMENT.md) separately. Restart the normal project with `powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts/start.ps1` when finished.
