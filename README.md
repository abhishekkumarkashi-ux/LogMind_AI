# LogMind AI

LogMind AI is a local observability platform for collecting structured logs, monitoring service health, and investigating incidents. Follow an error from a live event to its request trace, attach the evidence to an incident, and find the verified fix later through the offline assistant.

[Quick start](#run-on-windows) · [Send a log](#send-a-log) · [Python SDK](#python-sdk) · [Architecture](#architecture) · [Testing](#testing) · [Documentation](#documentation)

> **Deployment scope** — This edition runs on Windows with one API worker and a local SQLite database. Production and distributed deployments remain unverified. See [known limitations](KNOWN_ISSUES.md).

## What you can do

| Workflow | Capabilities |
| --- | --- |
| Collect | Send single events or batches over HTTP, buffer logs with the Python SDK, and track application and service heartbeats. |
| Investigate | Follow live events, search messages, filter by latency or status, and correlate records by request ID, trace ID, or error fingerprint. |
| Monitor | Review error trends, rank slow endpoints, and configure alerts for errors, missed heartbeats, resource usage, or detected anomalies. |
| Respond | Acknowledge alerts, attach logs and anomalies to incidents, record the root cause, and mark a resolution as human-verified. |
| Review | Ask the offline assistant for cited evidence and export PDF, JSON, or CSV reports on demand or on a schedule. |

## Run on Windows

Use Windows PowerShell 5.1 with the following tools installed.

| Requirement | Purpose |
| --- | --- |
| Python 3.12 and 3.13 with the Windows `py` launcher | The API uses 3.12. Standard setup also installs the CPU training environment with 3.13. |
| Node.js 24 LTS with npm | Builds and serves the web app. Setup also accepts Node.js 22.13 or later in the 22.x series. |
| Git | Clones the repository. Skip the clone step if you already have a checkout. |
| Microsoft Edge | Required only for the browser test suite. |

Installation needs access to PyPI and npm. Local use requires no Docker, GPU, cloud account, or external AI key.

### Install and start

```powershell
git clone https://github.com/abhishekkumarkashi-ux/LogMind_AI.git
cd LogMind_AI
```

Run the following from the repository root. Review the scripts before running them. The execution policy applies only to each PowerShell process.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\start.ps1
```

Setup creates missing `.env` files, installs dependencies, and migrates the database. Startup checks both the API and the web proxy before printing `Ready`.

| Local endpoint | Expected result |
| --- | --- |
| [Web app](http://localhost:5175/register) | Create an account or [sign in](http://localhost:5175/login). |
| [API readiness](http://127.0.0.1:8010/health/ready) · [Web proxy readiness](http://localhost:5175/health/ready) | Both return `ready` with the same installation time. |
| [Interactive API docs](http://127.0.0.1:8010/docs) | Inspect routes, request schemas, and responses. |

For daily use, run `start.ps1` from the command above. Stop the servers before reinstalling dependencies.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\stop.ps1
```

## Send a log

1. [Create an account](http://localhost:5175/register) with a name, email, and 15–128 character passphrase.
2. Open [Applications](http://localhost:5175/applications), select **Register application**, and choose a name and environment.
3. Select **Generate API key**. Save the one-time value in a secret manager and expose it as `LOGMIND_API_KEY` in your client shell. Keep it out of source files, shell history, and frontend configuration.
4. Run this PowerShell example to send an application heartbeat and one error event.

```powershell
if (-not $env:LOGMIND_API_KEY) { throw 'Set LOGMIND_API_KEY in this shell first.' }

$api = 'http://127.0.0.1:8010/api/v1'
$request = @{
    Method = 'Post'
    Headers = @{ 'X-API-Key' = $env:LOGMIND_API_KEY }
    ContentType = 'application/json'
}
Invoke-RestMethod @request -Uri "$api/heartbeat" -Body '{}'

$event = @{
    event_id = [guid]::NewGuid().ToString()
    timestamp = [DateTime]::UtcNow.ToString('o')
    level = 'ERROR'
    message = 'Checkout timed out'
    status_code = 504
    response_time_ms = 3200
    metadata = @{ endpoint = '/checkout' }
}
Invoke-RestMethod @request -Uri "$api/logs" -Body ($event | ConvertTo-Json)
```

Expect a heartbeat timestamp and a log receipt. Open [Log Explorer](http://localhost:5175/logs), select your application, and search for `Checkout`. Expand the event to inspect the HTTP status, latency, and endpoint. Run the example again with [Live Logs](http://localhost:5175/live) open to watch a new event arrive.

**Heartbeats and logs are independent.** Send a heartbeat every 30 seconds to maintain connected status. After 90 seconds without a heartbeat, the status becomes stale. Register named services before sending service-specific events. See the [API guide](docs/API.md) for batch writes, retries, and service heartbeats.

## Python SDK

Install the local package in your client environment from the repository root using Python 3.11 or newer.

```powershell
python -m pip install ./sdk/python
```

With the same `LOGMIND_API_KEY` available to Python, run the following in your application.

```python
import os
from logmind_sdk import LogMind

with LogMind(api_key=os.environ["LOGMIND_API_KEY"]) as client:
    client.heartbeat()
    client.info("Application started", source="python")

print(client.stats)
```

The SDK buffers events in memory by default. The [SDK guide](sdk/python/README.md) covers persistent buffering, retries, delivery counters, FastAPI integration, and Python logging.

## Investigate an incident

1. In [Alerts](http://localhost:5175/alerts), create an **Error count** rule above `0` with a 60-second window. Send the sample error again and check **Active** after the next evaluation.
2. Acknowledge the alert and select **Investigate**. Use [Dashboard](http://localhost:5175/dashboard) to check error trends and [Top-K rankings](http://localhost:5175/analytics) to compare endpoints. Charts use event timestamps. Heartbeat health always shows the current state.
3. Select **Open incident** and attach the alert and relevant logs. In [Incidents](http://localhost:5175/incidents), record the cause and mitigation, add a resolution summary, and verify the fix after testing it.
4. In [Assistant](http://localhost:5175/assistant), select the application, review the consent prompt, and ask "Which verified fixes mention checkout timeouts?" Follow the citations to inspect the original records.

The assistant uses local TF-IDF retrieval over records owned by your account. Its answers depend on available evidence. See the [assistant evaluation](docs/ASSISTANT_EVALUATION.md) for test cases and limitations.

### Anomaly detection and reporting

- **[Machine learning](http://localhost:5175/ml)** requires at least 60 complete, nonempty one-minute windows within the last 30 days. Choose **Train model** to fit the detector. Review newly scored minutes in the anomaly timeline or create a **Detected anomalies** alert.
- **[Reports](http://localhost:5175/reports)** supports daily, weekly, monthly, and custom ranges in India Standard Time. Schedules retain the latest completed period locally. Notifications are in-app and reports have no email or cloud delivery.

## Architecture

The React and TypeScript web app connects to FastAPI through the Vite development proxy. Application clients send events directly to the API. Browser sessions and application API keys have separate roles.

```mermaid
flowchart LR
    Client["Python SDK or HTTP client"] -->|Logs and heartbeats| API["FastAPI"]
    Browser["React web app"] <-->|HTTP and WebSocket via Vite| API
    API <-->|SQLAlchemy| DB[("SQLite")]
    API -->|Training data| ML["Local CPU trainer"]
    ML -->|Model| API
```

| Directory | Contents |
| --- | --- |
| [backend/](backend/) | API, background processing, migrations, and backend tests |
| [frontend/](frontend/) | React views, Vite configuration, and Playwright tests |
| [sdk/python/](sdk/python/) | Python client, integrations, and examples |
| [scripts/](scripts/) | Setup, server lifecycle, validation, and release tools |
| [docs/](docs/) | Design decisions, API contracts, and operational guides |

## Testing

After setup, run the checks from the repository root.

```powershell
# Python lint, formatting and tests, frontend lint, tests and production build
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\test.ps1

# Playwright with Edge, a temporary database and isolated ports 8011 and 5176
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\e2e.ps1
```

The browser suite can run alongside the development servers. For the isolated 1,000-event ingestion and restart check, stop the regular servers first.

```powershell
& "$env:LOCALAPPDATA\LogMindAI\venv\Scripts\python.exe" scripts/verify_ingestion.py
```

See the [CI workflow](.github/workflows/ci.yml), [development guide](docs/DEVELOPMENT.md), and [test report](TEST_REPORT.md) for coverage and recorded results.

## Local data and troubleshooting

Windows checkouts under the same user account share `%LOCALAPPDATA%\LogMindAI` by default. It contains the API environment, training environment, and `data\logmind.sqlite3`. Keep the database and backups outside synced folders. Redaction is pattern-based, so avoid logging secrets and treat exports as sensitive.

| Symptom | What to check |
| --- | --- |
| Setup fails | Check `py -0p`, `node -v`, and `npm.cmd -v`. Confirm both Python versions are installed. |
| Port already in use | Identify the listener with `Get-NetTCPConnection -LocalPort 8010,5175 -State Listen`. Use `stop.ps1` for this project's servers. |
| Startup fails | Inspect `.runtime\api.err.log` and `.runtime\web.err.log`. Back up the database before rerunning setup for a schema issue. |
| API is ready but the UI is degraded | Compare the two readiness URLs above. Check the proxy target in `frontend/.env` and restart Vite. |
| Logs arrive but the application appears offline | Check the last explicit heartbeat in **Applications**. Sending logs alone leaves that timestamp unchanged. |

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

Confirm that readiness reports the current migration revision. Sign in and compare known application names, event IDs, counts and access boundaries against the backup date. The copy utility rejects existing destinations and verifies database integrity and foreign keys. A restored database reflects credentials and sessions at backup time. Review access before using it as the primary database. To return to the original in the same shell, run the following.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\stop.ps1
$env:LOGMIND_DATA_DIR = $previousData
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\start.ps1
```

## Documentation

| Topic | Guides |
| --- | --- |
| Design and storage | [System design](docs/SYSTEM_DESIGN.md) · [Database](docs/DATABASE.md) · [Security](docs/SECURITY.md) |
| Performance | [Low-memory setup](LOW_MEMORY_SETUP.md) · [Load test results](LOAD_TEST_RESULTS.md) · [Endurance testing](docs/ENDURANCE.md) · [Local deployment](docs/LOCAL_DEPLOYMENT.md) |
| Release verification | [Reviewer handoff](docs/REVIEWER_HANDOFF.md) · [Validation results](VALIDATION_REPORT.md) · [Current audit](CURRENT_AUDIT.md) |
| Project history | [Changelog](CHANGELOG.md) · [Project status](PROJECT_STATUS.md) · [Implementation plan](IMPLEMENTATION_PLAN.md) |
