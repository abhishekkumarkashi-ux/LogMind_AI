# LogMind AI · Independent review brief

Archive and checksum manifest for e5921c77d317 are historical. Use the matching new revision and manifest. Review the [profile](../LOW_MEMORY_SETUP.md), [local results](../LOAD_TEST_RESULTS.md) and [implementation inventory](../PERFORMANCE_OPTIMIZATION_REPORT.md). Check owner isolation across cache eviction, revoked stream access during buffered rendering, authentication of training requests and durability under HTTP 503 retries. Use isolated synthetic fixtures only. Raw machine telemetry is excluded.

**Review status — awaiting independent assessment.** The author ran local regression checks. This document is a request for independent verification. No reviewer has signed off.

## Scope

Review the supplied Windows source snapshot. It includes FastAPI, the Python SDK, migrations, React, test fixtures, dependency locks and launch scripts. Record the source revision from the attached manifest. The source archive excludes Git history, live settings, real logs, backups, browser profiles and production credentials. Use a separate Windows user or a disposable VM with no existing LogMind installation. Create synthetic accounts and data only. The review scope ends at loopback on that machine. No live targets, external providers or third-party infrastructure are authorized.

## Reproducing the checks

1. Check the archive digest against the supplied manifest and record the operating system, Python, Node, Edge and package versions. Inspect the setup scripts before use. The program uses per-user paths in LocalAppData.
2. Follow the [setup instructions](../README.md#run-on-windows). Use Python 3.12, Python 3.13, Node 24 and Edge. Setup requires approved access to the package registries. The ZIP contains source without Git metadata. Use the commands below directly from the extracted root. The Git-based release verifier requires a repository checkout.
3. Run the backend, SDK and frontend suites, then the browser tests with ports 8010 and 5175 free. Run the resource-guarded load test separately.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\test.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\e2e.ps1
Push-Location backend
try {
    & "$env:LOCALAPPDATA\LogMindAI\venv\Scripts\python.exe" -m scripts.soak --seconds 300 --batch-size 20
} finally { Pop-Location }
```

## Evidence requested

| Control | Review starting points | Expected evidence |
|---|---|---|
| Sessions and roles | `backend/tests/test_auth.py`, `backend/app/api/dependencies.py` | Registration role, expiry, logout, password change, account deactivation, cookie flags and session revocation |
| Request and response handling | `backend/app/main.py`, `backend/app/serve.py` | Origin checks, bounded writes, private response policy, query-free access logs and loopback binding |
| Application boundaries | `test_applications.py`, `test_acceptance.py`, `test_live.py` under backend/tests | Two independent owners, credential lifecycle, isolated stream tickets, reads, writes and exports |
| Data lifecycle | `test_ingestion.py`, `test_reports.py`, `backend/scripts/copy_database.py` | Redaction, deduplication, stale-job recovery, saved snapshots, CSV and PDF text handling, private backup and verified restore |
| ML and assistant | `backend/app/ml`, `test_ml.py`, `test_assistant.py` | Training-only statistics, data-only artifacts, scoped consent and citations, no outbound model calls |
| Supply chain | `backend/constraints.txt`, `backend/requirements-ml.txt`, `frontend/package-lock.json`, `sdk/python/pyproject.toml` | Installed inventory and a dated assessment under the reviewer's approved dependency policy |

## Deliverable

For each control, record pass, fail or untested with reason, sanitized evidence, impact, proposed owner, corrective action and retest result. Identify the reviewer, organization, independence statement, revision, date and remaining risks. Return findings privately to the project owner. Exclude live credentials, cookies, database files and raw customer logs.

## Deployment boundary

SQLite, stream subscriptions, rate limits and background jobs assume a single API worker. The local load fixture runs separate producers against one API. A future multi-host evaluation requires an approved isolated environment, shared persistence, coordinated jobs, shared session and stream state, authenticated transport, failover tests, backup restoration and explicit rollback criteria. No distributed or production approval is implied.
