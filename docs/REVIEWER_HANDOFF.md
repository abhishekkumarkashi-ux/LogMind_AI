# LogMind AI · Independent review brief

The e5921c77d317 and bd0fc96aa8b3 archives predate Phase 19. Match the ZIP to its JSON manifest. For a working-tree draft, record the archive SHA-256 as the snapshot identifier. The base revision alone cannot identify uncommitted changes. See the [current audit](../CURRENT_AUDIT.md), [profile](../LOW_MEMORY_SETUP.md) and [local results](../LOAD_TEST_RESULTS.md).

**Review status — awaiting independent assessment.** The author ran local regression checks. This document is a request for independent verification. No reviewer has signed off.

## Scope

Review the supplied Windows source snapshot. It includes FastAPI, the Python SDK, migrations, React, test fixtures, dependency locks and launch scripts. Record the source revision from the attached manifest. The source archive excludes Git history, live settings, real logs, backups, browser profiles and production credentials. Use a separate Windows user or a disposable VM with no existing LogMind installation. Create synthetic accounts and data only. The review scope ends at loopback on that machine. No live targets, external providers or third-party infrastructure are authorized.

## Automated release and recovery check

Use a trusted Phase 21 or later verifier with Python 3.12. Keep the original ZIP and JSON together, with matching basenames. Confirm the expected digest independently before executing any supplied code. Hash matching alone cannot establish the publisher's identity.

After setup, run this from the extracted source root, substituting the manifest path.

```powershell
$python = "$env:LOCALAPPDATA\LogMindAI\venv\Scripts\python.exe"
& $python .\scripts\verify_release.py --manifest "C:\Review\snapshot.json"
```

The verifier checks the archive and each file before extraction. In a temporary directory it runs two migrations and compares the SQL dumps. It backs up a disabled synthetic account, changes the source and restores into a new directory. The backup and restore must both match the pre-change dump. Backend and SDK suites then run against the extracted source. Record the archive digest, schema, recovery digest, test results and exit code. The recovery digest includes the installation timestamp and can differ between runs.

Add `--install` for a fresh backend environment, dependency checks, frontend install, lint, tests and build. This mode needs registry access and still uses the existing ML runtime. Run Edge separately. Without `--manifest`, the verifier checks Git HEAD and ignores local edits.

## Reproducing the checks

1. Check the archive digest against the supplied manifest and record the operating system, Python, Node, Edge and package versions. Inspect the setup scripts before use. The program uses per-user paths in LocalAppData.
2. Follow the [setup instructions](../README.md#run-on-windows). Use Python 3.12, Python 3.13, Node 24 and Edge. Setup requires approved access to the package registries. The ZIP contains source without Git metadata. Use the commands below directly from the extracted root. The Git-based release verifier requires a repository checkout.
3. Setup applies the migrations once. Repeat the upgrade and record the current revision. Run the backend, SDK and frontend suites, then the isolated browser tests with ports 8011 and 5176 free. Stop at any failed command. Run the resource-guarded load test separately.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1
$python = "$env:LOCALAPPDATA\LogMindAI\venv\Scripts\python.exe"
Push-Location backend
try {
    & $python -m alembic upgrade head
    & $python -m alembic current
} finally { Pop-Location }
& $python .\scripts\check_dependencies.py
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
| SDK disk queue | `sdk/python/tests/test_spool.py`, `sdk/python/tests/test_sensitive_fields.py` | Inspect synthetic records for redaction before persistence. Check capacity, abrupt exit, HTTP 503 retries, duplicate receipts and recovery. |
| Phase 19 controls | [Security guide](SECURITY.md), `frontend/e2e/health.e2e.ts` | Check account-wide logout on idle and buffered streams, masked key display, duplicate credential headers and owner isolation after cache eviction. |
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
