# LogMind AI

[Continuous integration](docs/DEVELOPMENT.md#continuous-integration) covers Windows regression tests, the production build, Edge and recurring dependency checks.

The [Phase 23 dependency update](docs/SECURITY.md#phase-23-dependency-updates) cleared all Phase 22 advisory matches. Use the updated locks. The earlier Phase 21 draft still contains the affected versions.

[Phase 21 release verification](docs/REVIEWER_HANDOFF.md#automated-release-and-recovery-check) checks a review ZIP, repeated migrations and a point-in-time database restore.

[Phase 20 assistant evaluation](docs/ASSISTANT_EVALUATION.md) covers offline citation relevance and no-evidence responses.

[Low-memory setup](LOW_MEMORY_SETUP.md) · [Load results](LOAD_TEST_RESULTS.md) · [Current audit](CURRENT_AUDIT.md) · [Previous validation](VALIDATION_REPORT.md) · [Independent review brief](docs/REVIEWER_HANDOFF.md)

A local observability platform in development. Register an account, sign in and check the browser-to-API path and SQLite readiness. Manage applications and services, generate API keys and verify explicit heartbeats. Send structured logs and inspect recent events. Search and export stored messages from Log Explorer. Follow incoming events in [Live Logs](http://localhost:5175/live). Train local anomaly models, manage incidents and retrieve cited evidence with the offline assistant.

## Run on Windows

Use Python 3.12 and 3.13 with the Windows launcher, Node 24 LTS with npm and Windows PowerShell 5.1. Run from this repository. Installation needs PyPI and npm access. The commands below use a process-only execution policy for the local scripts. Review scripts before running them.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\start.ps1
```

Open [Create account](http://localhost:5175/register) and enter a name, email and 15–128 character passphrase. New accounts start as Developers and sign in automatically. Returning users can [sign in](http://localhost:5175/login). Use **Account** for password changes and sign-out. Use **Account → End all sessions** to sign out on every device. Application API keys stay active until revoked or expired, subject to owner permissions. See [account security](docs/SECURITY.md) for role assignment, key handling and offline dependency checks. On System health select **Run checks**. Look for two new rows from the current time. Compare [direct readiness](http://127.0.0.1:8010/health/ready) with [proxied readiness](http://localhost:5175/health/ready). Both should report `ready` and the same installation time. Explore [OpenAPI](http://127.0.0.1:8010/docs).

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\test.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\stop.ps1
# Optional Edge suite on separate ports 8011 and 5176
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\e2e.ps1
```

After setup, use start and stop for daily work. Stop before reinstalling. The browser suite uses a new database in Windows Temp and stops its own servers. You can keep your regular servers running during the browser suite. No admin rights, Docker, GPU, cloud account or API key needed.

See [SDK crash recovery](sdk/python/README.md#optional-crash-recovery) for optional persistent buffering and [endurance checks](docs/ENDURANCE.md) for controlled mixed workloads.

## Connect an application

1. Sign in and open [Applications](http://localhost:5175/applications). Select **Register application** and choose a name and environment.
2. Use **Add service** for any named service that will report its own heartbeat.
3. Select **Generate API key**. Save the one-time value in a secret manager and make it available to the client as LOGMIND_API_KEY. Keep it out of source files.
4. Run the PowerShell example on the application page. For a named service use the [service example](docs/API.md). Choose **Check now** to refresh the displayed timestamps.
5. Send a heartbeat every 30 seconds for continuous monitoring. The status becomes stale after 90 seconds without a signal. Rotate or revoke keys from the same page. Rotation immediately invalidates the old key.

## Send a log

Open your application, expand **Send a log with PowerShell** under **Recent logs** and run the example with LOGMIND_API_KEY set in your client environment. Choose **Refresh logs** and expand the row to inspect its sanitized JSON. Normalization can finish shortly after the write. Logs and heartbeat signals are separate. Sending a log does not mark an application connected.

See the [API guide](docs/API.md) for single and bulk writes, validation and retry behavior. To verify recovery with 1,000 synthetic events, stop the regular servers, then run the isolated restart check below. The script starts and stops two local instances in sequence using a temporary database.

```powershell
& "$env:LOCALAPPDATA\LogMindAI\venv\Scripts\python.exe" scripts/verify_ingestion.py
```

## Investigate a log

Open [Log Explorer](http://localhost:5175/logs) or choose **Explore** under Recent logs. Enter message words and select **Search**. Select **Filters** for service, environment, status, latency and correlation IDs. Time presets use event timestamps. Custom dates use India Standard Time.

- Click a column header to sort. Use Next and Previous for 25-row pages.
- Open a message to inspect its metadata and stack trace. Choose **View trace**, **View request** or **Same fingerprint** when available. These actions search the selected application across all time.
- Choose **Save filter** to name a set of criteria. Saved searches are private to your account. Relative time windows advance when you run them again.
- Use **CSV** or **JSON** to download every row matching the applied filters at download time. Apply pending changes first. Keep downloaded logs private.

See [API parameters](docs/API.md) and [FTS5 fallback behavior](docs/DATABASE.md). The isolated restart check also verifies a keyword search and compares both export formats.

## Local files and troubleshooting

- Setup copies missing .env files from each example, installs the locked frontend and constrained Python dependencies and migrates the database. Local overrides persist on repeat runs.
- Python lives under `%LOCALAPPDATA%\LogMindAI\venv`. The default database is `%LOCALAPPDATA%\LogMindAI\data\logmind.sqlite3`. Each Windows account shares this installation across checkouts. Keep it outside all sync folders.
- Port busy? Check the owning process with `Get-NetTCPConnection -LocalPort 8010,5175 -State Listen`. Stop this project's instance with stop.ps1, or free the required port yourself after identifying its owner.
- For startup errors, inspect `.runtime\api.err.log` and `.runtime\web.err.log`. For a stale schema, stop the project, back up the data directory while offline and rerun setup. Avoid deleting the database.
- If the page appears degraded, compare direct and proxied health. Confirm the target in frontend/.env and restart Vite. Only public configuration belongs there.
- Missing launcher? Install Python 3.12 with py or put Python 3.12 on PATH when py is absent. Check `py -0p`, `node -v` and `npm.cmd -v`.

See [phase reports](PROJECT_STATUS.md), [tests](TEST_REPORT.md), [limitations](KNOWN_ISSUES.md), [architecture](docs/SYSTEM_DESIGN.md), [learning guide](docs/LEARNING_GUIDE.md) and [plan](IMPLEMENTATION_PLAN.md).

## Live Logs

Sign in and open Applications. Choose an application and follow the Live link above its recent events, or pick an application on /live. Send logs using the example on the application page. Search matches messages, event IDs and services in memory. Expand a row to inspect JSON. Expansion turns off auto-scroll so the row stays in place.

Pause disconnects the socket. Resume fetches missed rows and reconnects. Clear empties the local buffer and retains the cursor. Reloading loads recent records from SQLite again. See the [stream protocol](docs/API.md).

## Dashboard

Open [Dashboard](http://localhost:5175/dashboard) after sign-in. Pick all applications or one application, then choose today, the last 7 or 30 calendar days, or a custom IST range of up to 366 days. The dashboard uses stored event timestamps. A log sent today with an old timestamp appears in the historical range for that timestamp.

Charts refresh every 15 seconds in the foreground. Use Refresh for an immediate check. Expand the data table to read exact bucket values. Switch Current health to Services for heartbeat status by service. Health always represents the present. [Analytics API and calculation details](docs/API.md).

## Top-K rankings

Open [Top-K rankings](http://localhost:5175/analytics) directly or use the link in Dashboard. Choose an application, a ranking metric, a time window and Top 5, 10, 25 or a custom limit of 1–100. The window chart compares seven overlapping periods. The ranked list uses only the last period.

For endpoint rankings add `"metadata":{"endpoint":"/users/{id}"}` and `"response_time_ms":42` to a log. Supply the route template without a query string. HTTP rankings use status_code. The [API guide](docs/API.md) describes all five categories and the [learning guide](docs/LEARNING_GUIDE.md) explains the heap and deque.

## Python SDK

From the repository root, install the local package into your client environment with `python -m pip install ./sdk/python`. Use Python 3.11 or newer. Set LOGMIND_API_KEY in the client process environment. Create a key in Applications, then open the Python SDK instructions under Recent logs.

```python
import os
from logmind_sdk import LogMind

with LogMind(api_key=os.environ["LOGMIND_API_KEY"]) as client:
    client.heartbeat()
    client.info("Application started", source="python")
print(client.stats)
```

The [SDK guide](sdk/python/README.md) covers optional metrics, FastAPI, Python logging, retries, counters and five standalone examples. Verify delivery in Live Logs and connection status in Applications.

## Alerts

Open [Alerts](http://localhost:5175/alerts), select an application and choose Rules → New rule. To test, choose Error count above 0 with a 60-second window. Submit one ERROR using your application key. Check Active, then Acknowledge and Investigate. Resolve manually or allow the event to age out. History keeps the episode, and Notifications records each transition including recovery.

Rules check stored data on creation and after each three-second evaluation interval. Cooldown starts when an alert opens. Manual resolution suppresses repeats until the condition clears. App heartbeat rules require the explicit heartbeat API or SDK heartbeat. CPU and memory rules use the optional SDK measurements. Dashboard and in-app notifications are enabled. Nothing is sent to external providers. [Rule reference](docs/API.md).

## Machine learning

Install the optional CPU training environment once with `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup-ml.ps1` (uses Python 3.13 in `%LOCALAPPDATA%\LogMindAI\ml-venv`). Open [Machine learning](http://localhost:5175/ml), choose an application with at least 60 complete, nonempty one-minute windows over the last 30 days and select **Train model**. New models use a hybrid detector. The earliest 80% of complete minutes determine the forest, observed ranges, means and standard deviations. The remaining minutes compare the active policy with the forest alone and a three-sigma baseline. Existing models keep their original behavior until you choose **Retrain model**.

To test with opt-in synthetic scenarios on a dedicated demo application, set `LOGMIND_DEMO_API_KEY` and run:

```powershell
& "$env:LOCALAPPDATA\LogMindAI\venv\Scripts\python.exe" backend/scripts/synthetic.py --send --minutes 150
```

Keep synthetic datasets separate from live data. After training, the detector scores newly completed minutes every 15 seconds and displays deviations in the Anomaly timeline. Create an alert rule with **Detected anomalies** (`anomaly_count`) above `0` in [Alerts](http://localhost:5175/alerts) to turn verified detections into alerts. [ML API reference](docs/API.md).

## Incidents

Open [Incidents](http://localhost:5175/incidents) or follow **Open incident →** from an alert or ML anomaly. Select an application, open an incident, and attach scoped evidence (`log`, `alert`, or `anomaly`). Move through **Investigate**, **Mitigate**, and **Resolve** (which requires a resolution summary), then select **Verify solution** to record a human-verified fix. Editing the root cause or resolution, or reopening the incident, resets verification until reviewed again. Live updates arrive over `/ws/incidents`. [Incident API reference](docs/API.md).

## Assistant

Open [Assistant](http://localhost:5175/assistant), optionally pick an application, check the explicit consent box, and ask a question about errors, timeouts, anomalies, or verified fixes. Retrieval runs 100% locally with TF-IDF across your owned records and returns numbered citations (`C1`, `C2`, …) with source links. External mode demonstrates graceful offline fallback when no provider is configured, and instruction-like text is flagged as untrusted data. [Assistant API reference](docs/API.md).

## Reports

Open [Reports](http://localhost:5175/reports), choose all applications or one application, pick `Daily`, `Weekly`, `Monthly`, or a custom IST date range (up to 366 days), and download scoped **PDF**, **JSON**, or **CSV** summaries covering logs, alerts, anomalies, incidents, and human-verified solutions. Enabled schedules save the latest completed IST calendar day, Monday–Sunday week or month. The API checks every 30 seconds. After downtime, only the most recent completed period is generated. **Saved** downloads the retained snapshot. **Current** downloads a fresh rolling preview. **Run now** replaces the saved snapshot using today or the trailing 7 or 30 days, including today. Disabling stops automatic runs. No email or cloud delivery is configured. [Reports API reference](docs/API.md).

## Guarded performance check

From the repository root in Windows PowerShell, run the following in the development environment.

```powershell
Push-Location backend
try {
    & "$env:LOCALAPPDATA\LogMindAI\venv\Scripts\python.exe" -m scripts.benchmark --max-events 100000
} finally { Pop-Location }
```

Omit the flag for a 1,000-event smoke run. The cumulative stages are 1,000, 5,000, 10,000, 25,000, 50,000 and 100,000 events. Each run uses a fresh temporary SQLite database and an in-process API client. No running server is required. The runner checks available memory and disk before migration, between batches and around queries. It exits early at 90% physical memory load, below 768 MiB available RAM or below 1 GiB free disk. Wait for resources to recover before retrying.

Each completed stage prints JSON with incremental throughput including worker drain and any throttling, three timings and their median per query, database storage including SQLite side files and the lowest sampled system memory available during that stage. Timings exclude network and browser overhead.

## Backup and recovery

Run from the project root. These commands assume the default data directory. For a custom installation, substitute the actual database path. Store backups privately outside sync folders. They include logs, account records, keys in hashed form, session records and saved reports.

```powershell
$localRoot = Join-Path $env:LOCALAPPDATA 'LogMindAI'
$python = Join-Path $localRoot 'venv\Scripts\python.exe'
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$copy = Join-Path $localRoot "backups\backup-$stamp.sqlite3"
& $python backend/scripts/copy_database.py "$localRoot\data\logmind.sqlite3" $copy
if ($LASTEXITCODE -ne 0) { throw 'Backup failed' }
```

The SQLite backup API includes committed WAL data. To rehearse recovery, keep the source intact. Use the backup path above or set `$copy` to an existing backup file. Stop the regular servers before starting the restored installation on the same ports.

```powershell
$recovery = Join-Path $localRoot "recovery-$(Get-Date -Format yyyyMMdd-HHmmss)"
& $python backend/scripts/copy_database.py $copy "$recovery\logmind.sqlite3"
if ($LASTEXITCODE -ne 0) { throw 'Restore failed' }
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\stop.ps1
if ($LASTEXITCODE -ne 0) { throw 'Stop failed' }
$previousData = $env:LOGMIND_DATA_DIR
$env:LOGMIND_DATA_DIR = $recovery
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\start.ps1
Invoke-RestMethod http://127.0.0.1:8010/health/ready
```

Confirm ready status at revision 0010. Sign in and compare known application names, event IDs, counts and access boundaries against the backup date. The copy utility rejects existing destinations and verifies database integrity and foreign keys. A restored database reflects credentials and sessions at backup time. Review access before using it as the primary database. To return to the original in the same shell, run the following.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\stop.ps1
$env:LOGMIND_DATA_DIR = $previousData
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\start.ps1
```

## Release check and demo

From the project root run `& "$env:LOCALAPPDATA\LogMindAI\venv\Scripts\python.exe" scripts/verify_release.py --install`. This checks the committed Git revision in temporary storage, creates a new Python 3.12 environment, installs backend and web dependencies, and reuses the installed Python 3.13 ML environment. It exercises registration, SDK delivery, backup and recovery, stream delivery, search, analytics, training, anomaly alerts, incident evidence, verified resolution, retrieval, report downloads and account isolation. No live application data is needed.

For the same demonstration from working files use `Push-Location backend`, then `& "$env:LOCALAPPDATA\LogMindAI\venv\Scripts\python.exe" -m pytest -v tests/test_acceptance.py`, then `Pop-Location`. Run the Edge suite separately on isolated ports 8011 and 5176 using `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\e2e.ps1`.

## Local validation and independent review

- [Latest detector comparison and test results](VALIDATION_REPORT.md)
- [Run the guarded multiprocess HTTP test](docs/LOCAL_DEPLOYMENT.md)
- [Independent reviewer instructions](docs/REVIEWER_HANDOFF.md)

The application runs as one local API worker. The load test starts two producer processes on the same Windows machine using a temporary database. Optional distributed deployment remains a separate staging exercise. To regenerate the review archive from a clean Git checkout, run `& "$env:LOCALAPPDATA\LogMindAI\venv\Scripts\python.exe" scripts/package_review.py`. The files stay in the local `review` directory.
