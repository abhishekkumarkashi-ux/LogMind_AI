# Verification · 25 December 2026

## Phase 25 branch verification | 27 December 2026

Actionlint passed and all seven release tests passed locally. The new recovery-only mode passed on the Phase 24 draft and on Git HEAD at `bd0fc96`. Both runs preserved schema 0010 across two migrations and matched the restored data to the pre-change SQL dump. Combining install and recovery-only modes correctly failed with exit code 2.

For hosted evidence, match the [workflow run](https://github.com/abhishekkumarkashi-ux/LogMind_AI/actions/workflows/ci.yml?query=branch%3Aci%2Fphase-25) to the branch commit and check both jobs. The Windows summary is written only after the Edge tests pass. The scheduled event has a separate trigger on the default branch.

## Phase 24 CI rehearsal on 27 December 2026

Actionlint 1.7.12 passed on the [GitHub Actions workflow](.github/workflows/ci.yml). A local harness read the Windows run steps directly from the workflow and executed them with CI enabled in a disposable source copy. Local Python paths stood in for the setup action outputs. The test used fresh 3.12 and 3.13 environments, Node 24.12.0, npm 11.6.2 and a separate LocalAppData directory. Setup migrated to 0010. The offline check matched 42 backend, 6 ML and 301 installed npm versions.

All 158 tests passed. The backend passed 117 tests, SDK 20, frontend 8 and Edge 13. Ruff, ESLint, TypeScript and the production build passed. Rollup removed misplaced Zod annotation comments. The isolated servers shut down and the temporary installation was removed.

Git Bash ran the advisory step locally against 425 package versions with no OSV matches. Six simulated runs confirmed success, immediate failure on findings, recovery after an incomplete response, findings after a retry, repeated incomplete responses and an unexpected error. A failing advisory result cannot be cleared by a later retry.

This local exercise did not execute checkout or runtime provisioning actions, GitHub scheduling, branch rules or hosted runners. Those checks remain unverified.

## Phase 23 dependency remediation on 27 December 2026

All 158 tests passed with the updated dependencies. The release verifier ran 117 backend and 20 SDK tests from the extracted draft. The local frontend passed 8 component tests and 13 isolated Edge tests using the updated lock. Ruff, ESLint, TypeScript and the production build passed. Rollup discarded misplaced annotation comments in Zod during the build.

The 212-file draft has SHA-256 `3195cac5fe0d2b623202fcf16f3ca15038d523de3b484110847ba1182e1f69c5`. The working tree and extracted archive both returned zero OSV matches across the [same 425 versions](docs/phase23-osv.json). Offline checks matched 42 backend pins, 6 ML pins and 301 installed npm entries. The Phase 21 archive retains the earlier dependencies.

The verifier ran with `--advisories` using the upgraded local Python environment. Repeated migrations and point-in-time recovery passed at revision 0010. The recovery dump SHA-256 was `18391ff3577641a1796a5c1e6c0bc3a6fafbd3e1f2131471e00dc744f2b0e9f3`. DNS interruptions required retries and a separate clean npm installation. Results above exclude the temporary fallback installation. This report entry was added after packaging. Second-machine validation and independent assessment remain open.

## Phase 22 dependency verification on 27 December 2026

All 17 targeted scanner and release tests passed. Ruff lint and formatting passed for the scanner, verifier and new tests. Offline checks matched 42 backend pins, 6 ML pins and 294 installed npm entries. Both the local tree and the verified Phase 21 archive produced the same inventory digest for 411 distinct package versions. The [archive scan](docs/phase22-osv.json) returned 24 records across five dependencies and correctly exited 1 before installation. The full application suites were not repeated for this tooling change.

## Phase 21 release verification on 27 December 2026

The [release verifier](scripts/verify_release.py) exited successfully with `--install --manifest review/LogMindAI-draft-f74876940f12.json`. The tested working-tree ZIP contained 208 files. Its SHA-256 was `f74876940f12f3bc8fd9b6434f2c0597fa43b61f55715549cda04f3134d227cb`. This result was recorded after packaging.

The fresh backend environment passed pip check and imported version 0.14.0. Two migrations gave identical SQL dumps at schema 0010. The synthetic backup and restore matched the pre-change dump SHA-256 `98445062e4588a422cce3c33afee9cb7915332447a43b1b20fc5107d35c395f1` after the source account changed.

All 105 backend, 20 SDK and 8 component tests passed. npm installed 294 packages. ESLint, TypeScript and the Vite production build passed. This run used the existing ML runtime on the development computer. Edge, a second Windows host and an independent review remain outside this run.

## Phase 20 backend rerun on 27 December 2026

All 98 backend tests passed in 104.17 seconds. Ruff lint and formatting checks passed. The [assistant evaluation](docs/ASSISTANT_EVALUATION.md) recorded zero mismatches across 18 synthetic questions. The SDK, browser and component results below belong to Phase 19.

## Local rerun on 26 December 2026

Working tree based on `bd0fc96`. The test script passed 96 backend, 20 SDK and 8 component tests, Ruff, ESLint, TypeScript and the Vite build. The isolated Edge script passed 13 tests in a separate run. The combined total is 137. Offline version checks matched 42 backend, 6 ML and 294 frontend packages. No online advisory scan was completed. See the [current audit](CURRENT_AUDIT.md) for timing, scope and outstanding validation. The entries below are historical.

## Commands

From the repository root in Windows PowerShell 5.1. Inventory included Get-ChildItem -Force, git status --short, git --version, py -0p, python --version, node -v and npm.cmd -v. The workspace was empty. The initial sandbox saw a Python store alias and npm returned EACCES. The user environment exposed the installed interpreters and registry. Initialized with git init -b main.

Initial environment bootstrap before the scripts were available used the following commands.

```powershell
py -3.12 -m venv "$env:LOCALAPPDATA\LogMindAI\venv"
$bin = "$env:LOCALAPPDATA\LogMindAI\venv\Scripts"
& "$bin\python.exe" -m pip install -q -r backend/requirements-dev.txt
Push-Location frontend
npm.cmd install --no-fund --no-audit
Pop-Location
Push-Location backend
& "$bin\python.exe" -m pip freeze | Set-Content -Encoding ascii constraints.txt
& "$bin\ruff.exe" format .
& "$bin\ruff.exe" check .
& "$bin\python.exe" -m pytest -q
Pop-Location
```

Lifecycle and final verification commands, including the intentional duplicate launch. The initial test run also passed before tool updates. Setup ran against a pre-created venv with an empty active database initially and then against the migrated database. npm ci reinstalled dependencies from the lockfile.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\start.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\test.ps1
Invoke-RestMethod http://localhost:5175/health/ready
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\start.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\stop.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\start.ps1
Push-Location frontend
npm.cmd run e2e
Pop-Location
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\measure.ps1
& "$env:LOCALAPPDATA\LogMindAI\venv\Scripts\python.exe" -m ruff format backend/tests
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\test.ps1
```

## Results

| Check | Outcome |
|---|---|
| pip check, Alembic upgrade and current | No broken requirements. 0001 (head). |
| Duplicate start | Expected refusal on 8010. Stop identified web and API, then startup succeeded again. |
| Proxy | Direct and proxied /health returned ok. /health/ready returned ready, wal, foreign keys true and FTS5 true. installed_at stayed 2026-12-25T07:37:34Z after restart. |
| Ruff check and format | Passed on seven files in final run. |
| Pytest with HTTPX | 3 passed in 1.89 s. Missing schema 503, upgrade/restart/downgrade, OneDrive rejection. |
| ESLint and strict TypeScript | Passed. |
| Vitest with React Testing Library | 2 passed. Loading, live request paths, manual history, HTML rejection and 503 display. |
| Vite production build | Passed in 3.18 s. JS 266.51 kB (83.26 kB gzip), CSS 9.63 kB (3.23 kB gzip). |
| Playwright with installed Edge | 2 passed in 8.5 s. Real proxied readiness, matching revision, manual refresh and document width at 1366 and 390 px. Inspected both screenshots. |

Final results total 7 passed, 0 failed and 0 skipped. During development a repeat format check stopped on the rewritten HTTPX test. Ruff formatted it and the full script then passed. Replaced deprecated TestClient use with HTTPX ASGITransport, set Alembic path_separator and updated ESLint to 10. Playwright reported an environment color preference warning.

## Resource snapshot

Get-Process WorkingSet64 divided by 1 MiB, after browser tests and before the final build. The API was running one worker. No log workload was active.

| Process | MiB |
|---|---:|
| Python API | 63.2 |
| Python venv launcher | 3.1 |
| Vite Node | 93.3 |
| esbuild | 125.0 |
| Sum | 284.6 |

Shared pages can be counted twice. Browser memory and OS overhead are excluded. This is a point sample, neither peak memory nor a capacity estimate. The SQLite main file occupied 16,384 bytes by length, excluding WAL and SHM.

No separate fresh Windows VM, alternate Node version, sustained load, simulated incidents, WebSocket endpoint, auth or ML test was run. Those are outside this milestone.

## Phase 2 · Authentication and authorization

Ran the following from the repository root with the Python environment from Phase 1. Browser tests use scripts/e2e.ps1 now. The direct npm command in the historical Phase 1 record is no longer the entry point.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\stop.ps1
$python="$env:LOCALAPPDATA\LogMindAI\venv\Scripts\python.exe"
& $python -m pip install -q "argon2-cffi>=25.1,<26" "email-validator>=2.2,<3" -c backend/constraints.txt
& $python -m pip freeze | Set-Content -Encoding ascii backend/constraints.txt
Push-Location frontend
npm.cmd install react-router-dom@^7.13.0 react-hook-form@^7.71.0 zod@^4.3.0 @hookform/resolvers@^5.2.0 --no-audit --no-fund
.\node_modules\.bin\prettier.cmd --write src e2e
Pop-Location
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\test.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\e2e.ps1
```

| Check | Result |
|---|---|
| Ruff, ESLint, strict TypeScript | Passed. Initial long lines and import order fixed with Ruff before final run. |
| pytest | 7 passed in 4.01 s. Includes 0001 to 0002 upgrades, restart, duplicate registration, session digests, password revocation across clients, isolation, inactive accounts, expiry, roles, request size, origin, validation and throttling. |
| Vitest | 4 passed. Added anonymous redirect, invalid form, failed session check and retry to the existing health tests. |
| Vite | Built in 5.25 s. JS 401.08 kB, gzip 125.18 kB. CSS 12.43 kB, gzip 4.04 kB. |
| Edge via Playwright | 3 passed. Desktop and mobile protected health flows, persistence after reload, logout, password change, rejection of old password and successful new login. |

14 distinct tests passed, none skipped or failed. The tests use disposable databases. No production exposure, endpoint load testing, email verification, password recovery, penetration testing or application ownership tests in this phase.

A repeat browser run left a stale web process after a process identity check. Setup then failed with npm EPERM on the loaded Lightning CSS module. Confirmed the listener and loaded module belonged to this checkout before stopping it. Replaced mixed process property reads with consistent Windows CIM identity checks. Stop now preserves unverified records and reports an error. Setup refuses to reinstall over a recorded web process.

Recovery and lifecycle validation commands follow.

```powershell
foreach ($step in 'setup','e2e','start','stop','start','measure') {
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\scripts\$step.ps1"
    if ($LASTEXITCODE) { throw "$step failed" }
}
Invoke-RestMethod http://localhost:5175/health/ready | ConvertTo-Json
(Invoke-RestMethod http://127.0.0.1:8010/openapi.json).paths.'/api/v1/auth/register'.post.parameters | ConvertTo-Json
```

Recovery succeeded. Setup installed 258 npm packages and reported migration 0002 at head. Three browser tests passed again in 13.7 seconds. Test shutdown and the regular start, stop and restart all succeeded. Direct and proxied health reported ok. Readiness reported 0002 with the original installation timestamp, WAL, foreign keys and FTS5. OpenAPI showed the required request header.

The immediate post-restart working set was 189.7 MiB combined (Python 80.9, launcher 4.1, Node 89.6, esbuild 15.1). Browser memory, password hash peaks and shared-page corrections are excluded. This startup snapshot has a different workload from the Phase 1 sample. Main SQLite file size was 49,152 bytes.

Read-only check from backend returned account count 0 and integrity ok.

```powershell
& "$env:LOCALAPPDATA\LogMindAI\venv\Scripts\python.exe" -c "from app.core.config import Settings; import sqlite3; db=sqlite3.connect(Settings().database.as_uri()+'?mode=ro',uri=True); print('Regular database account count',db.execute('select count(*) from users').fetchone()[0]); print('Integrity',db.execute('pragma quick_check').fetchone()[0]); db.close()"
```

## Phase 3 · Application management

From the repository root with the Phase 2 environment. No new dependencies. Stopped the recorded servers before isolated browser testing. Test databases were separate from the regular installation.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\stop.ps1
& "$env:LOCALAPPDATA\LogMindAI\venv\Scripts\python.exe" -m ruff format backend
Push-Location frontend
.\node_modules\.bin\prettier.cmd --write src e2e
Pop-Location
foreach ($step in 'test','e2e','start','measure') {
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\scripts\$step.ps1"
    if ($LASTEXITCODE) { throw "$step failed" }
}
Invoke-RestMethod http://localhost:5175/health/ready | ConvertTo-Json
(Invoke-RestMethod http://127.0.0.1:8010/openapi.json).paths.PSObject.Properties.Name
Push-Location backend
& "$env:LOCALAPPDATA\LogMindAI\venv\Scripts\python.exe" -c "from app.core.config import Settings; import sqlite3; db=sqlite3.connect(Settings().database.as_uri()+'?mode=ro',uri=True); print('Integrity',db.execute('pragma quick_check').fetchone()[0]); print('Foreign key violations',len(db.execute('pragma foreign_key_check').fetchall())); print('Registry counts',db.execute('select (select count(*) from applications),(select count(*) from services),(select count(*) from api_keys)').fetchone()); db.close()"
Pop-Location
```

Ruff lint and formatting passed for 22 files. Pytest passed 11 tests in 5.93 seconds including concurrent rotation, expiry, ownership, cascades, viewer restrictions, invalid origin, service scope, key persistence across restart, pagination and out-of-range IDs. Vitest passed six tests including safe rendering of untrusted names and empty and read-only directories. ESLint and strict TypeScript passed. Vite built in 4.21 seconds (415.67 kB JS, 129.13 kB gzip).

The first browser run exposed a redundant detail refresh after deletion in the server log. Changed invalidation to avoid fetching the deleted record. Inspected desktop and mobile screenshots with real temporary application data. No sustained load, distributed rate limits, independent security review or SDK/log ingestion tests in this phase.

Final Playwright run passed four Edge tests in 16.5 seconds, including a real heartbeat and revoked-key rejection through Vite. Total 21 passed, zero failed, zero skipped. Playwright emitted the existing console color warning.

Regular startup upgraded the original installation to 0003 with WAL, foreign keys and FTS5 enabled. SQLite quick_check returned ok, foreign_key_check returned zero violations and the three registry tables had zero test rows. Verified the eight new OpenAPI paths.

Startup working-set sample totaled 189.2 MiB (API 82.6, Python launcher 4.1, Node 89.1, esbuild 13.4). Browser excluded. Shared pages may be counted twice. This is not a peak or under-load reading. Main SQLite file length was 81,920 bytes.

## Phase 4 · Durable ingestion

The initial focused test run exercised ingestion against isolated migrations. The full suite then ran on both sides of the list-query optimization and extra validation checks. Commands from the repository root are below. Start with the regular servers stopped.

```powershell
$python="$env:LOCALAPPDATA\LogMindAI\venv\Scripts\python.exe"
Push-Location backend
& $python -m pip check
& $python -m ruff check --select I,F --fix .
& $python -m ruff format .
& $python -m ruff check .
& $python -m pytest tests/test_ingestion.py -q --tb=short
Pop-Location
Push-Location frontend
.\node_modules\.bin\prettier.cmd --write src e2e
Pop-Location
& $python -m ruff format backend scripts/verify_ingestion.py
& $python -m ruff check scripts/verify_ingestion.py
foreach ($step in 'test','e2e') {
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\scripts\$step.ps1"
    if ($LASTEXITCODE) { throw "$step failed" }
}
& $python scripts/verify_ingestion.py
foreach ($step in 'start','measure') {
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\scripts\$step.ps1"
    if ($LASTEXITCODE) { throw "$step failed" }
}
Invoke-RestMethod http://localhost:5175/health/ready | ConvertTo-Json
(Invoke-RestMethod http://127.0.0.1:8010/openapi.json).paths.PSObject.Properties.Name | Select-String 'logs'
Push-Location backend
& $python -c "from app.core.config import Settings; import sqlite3; db=sqlite3.connect(Settings().database.as_uri()+'?mode=ro',uri=True); print('Integrity',db.execute('pragma quick_check').fetchone()[0]); print('Foreign key violations',len(db.execute('pragma foreign_key_check').fetchall())); print('Log counts',db.execute('select (select count(*) from logs),(select count(*) from pending_logs)').fetchone()); db.close()"
Pop-Location
```

| Verification | Final result |
|---|---|
| Ruff, pip check, ESLint and strict TypeScript | Passed |
| Pytest | 17 passed in 9.68 s. Included validated fields, secret masking, fingerprint grouping, duplicate handling, owner isolation, revoked and missing keys, admission limits, lock retry and concurrent replay. |
| Worker failure | A simulated unavailable worker left 100 committed markers intact. A subsequent lifespan completed them all. A full backlog rejected new work while allowing duplicate retries. |
| Vitest | 6 passed |
| Vite | Built in 4.47 s. JS 418.81 kB, gzip 129.97 kB. |
| Edge | 4 passed in 16.3 s. Sent real single and bulk requests through Vite, expanded sanitized details and checked normalized text. Console color warning only. |
| Separate restart verification | 10 sequential HTTP batches of 100 small synthetic events committed in 0.379 s. After shutdown and startup all 1,000 expected IDs and fingerprints were present. Replaying the final 100 returned 100 duplicates and zero insertions. |
| Normal database | Ready at 0004, quick_check ok, zero foreign key violations and zero logs or jobs left by the tests. |

27 automated tests passed, zero failed and zero skipped. The restart exercise was separate. Its elapsed time includes event generation and client round trips. This single local run does not establish sustained throughput. A forced power loss, larger datasets, CPU load, latency percentiles, automatic retention and search/export were not tested.

The startup working-set sample was 190.3 MiB total (83.6 API, 4.1 Python launcher, 89.3 Node and 13.3 esbuild). It excludes the browser and may double-count shared pages. This measurement was taken after starting the regular empty log database, not under ingestion load. The main SQLite file measured 118,784 bytes.

## Phase 5 · Log Explorer

Ran from the repository root using the existing project environment. The initial focused run passed all four explorer tests. Ruff flagged one long SQL line, which was shortened before the full run. Stopped the previous project servers before the isolated Edge suite.

```powershell
$python="$env:LOCALAPPDATA\LogMindAI\venv\Scripts\python.exe"
Push-Location backend
& $python -m pip check
& $python -m ruff check --select I,F --fix .
& $python -m ruff format .
& $python -m ruff check .
& $python -m pytest tests/test_explorer.py -q --tb=short
Pop-Location
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\stop.ps1
Push-Location frontend
.\node_modules\.bin\prettier.cmd --write src e2e
Pop-Location
& $python -m ruff format backend scripts/verify_ingestion.py
& $python -m ruff check scripts/verify_ingestion.py
foreach ($step in 'test','e2e') {
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\scripts\$step.ps1"
    if ($LASTEXITCODE) { throw "$step failed" }
}
& $python scripts/verify_ingestion.py
```

| Verification | Result |
|---|---|
| Backend | 21 pytest tests passed in 12.65 s. Ruff lint and formatting passed. |
| FTS5 | Populated 0004 database upgraded successfully. Backfill, updates, cascade deletion and FTS integrity check passed. LIKE fallback tested by simulating an absent index. |
| Search | Combined filters, invalid inputs, trace correlation, six sort keys in both directions, duplicate sort values, concurrent insertion, cursor mismatch, tenant isolation and saved view permissions passed. |
| Export API | CSV escaping, formula prefix handling, JSON metadata, multiline stacks, order, empty export and cross-user checks passed. |
| Frontend | 8 Vitest tests passed. Includes safe highlighting, IST conversion and numeric zero handling. ESLint and strict TypeScript passed. |
| Build | Vite completed in 6.85 s. JS 437.09 kB, gzip 135.36 kB. CSS 23.73 kB, gzip 6.67 kB. |

Inspected desktop and mobile screenshots with temporary data. Confirmed that the project launcher's access log records the search path without the query string. No alternative SQLite binary, large concurrent exports, sustained load or distributed deployment were tested.

Final Edge suite passed 5 tests in 23.6 s. The new browser test checked 28 stored events, pagination, highlighting, pending-filter export guards, saving and reloading, CSV and JSON attachments, detail inspection, trace navigation and mobile width. The existing Playwright console color warning remained. Total 34 automated tests passed with zero failures and zero skips.

The separate isolated run wrote 1,000 synthetic events in 0.461 s. After a real restart, a 25-row first page via FTS5 took 20.1 ms including local HTTP and JSON parsing. Both downloads contained the same 1,000 IDs in the same order. All fingerprints were present, and the 100 replayed events were identified as duplicates. These are single-run measurements.

Regular installation verification used the following PowerShell command from the repository root.

```powershell
$ErrorActionPreference='Stop';foreach($step in 'start','measure'){powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\scripts\$step.ps1"; if($LASTEXITCODE){throw "$step failed"}}; Invoke-RestMethod http://localhost:5175/health/ready | ConvertTo-Json; (Invoke-RestMethod http://127.0.0.1:8010/openapi.json).paths.PSObject.Properties.Name | Select-String 'logs'; Set-Location backend; & "$env:LOCALAPPDATA\LogMindAI\venv\Scripts\python.exe" -c "from app.core.config import Settings; import sqlite3; db=sqlite3.connect(Settings().database.as_uri()+'?mode=ro',uri=True); print('Integrity',db.execute('pragma quick_check').fetchone()[0]); print('Foreign key violations',len(db.execute('pragma foreign_key_check').fetchall())); print('Log counts',db.execute('select (select count(*) from logs),(select count(*) from pending_logs)').fetchone()); print('Explorer objects',db.execute('select name from sqlite_master where name in (?,?,?,?,?)',('log_messages','saved_filters','log_messages_insert','log_messages_update','log_messages_delete')).fetchall()); db.close()"
```

Readiness returned revision 0005 with WAL, foreign keys and FTS5 enabled. OpenAPI listed the new routes. The regular database contained the index, three sync triggers, saved_filters and no synthetic logs. SQLite quick_check returned ok with zero foreign-key violations. Main file size was 176,128 bytes. Startup working sets totaled 193.1 MiB (API 85, Python launcher 4.1, Vite 89.4, esbuild 14.6). This excludes the browser, may double count shared pages and is not a peak measurement.

## Phase 6 · 25 December 2026

From the repository root, ran powershell.exe -NoProfile -ExecutionPolicy Bypass -File with scripts/stop.ps1, scripts/test.ps1, scripts/e2e.ps1, scripts/start.ps1 and scripts/measure.ps1. Rechecked npm.cmd run lint and npm.cmd run build from frontend after layout adjustments.

- pip check clean. Ruff checks and formatting passed. 24 pytest cases passed in 23.00 seconds. ESLint passed, Vitest passed 8 cases. TypeScript and production build passed. JavaScript 443.60 kB, 137.31 kB gzip.
- 6 Edge tests passed in 23.6 seconds with isolated storage. Live Logs ingested 410 test rows, checked pause, forced socket close, recovery, filtering, JSON, copy, local clear, a 300-row bound, 375 px viewport, 105-row replay across two pages and newest 50 on fresh navigation. No test rows entered regular storage.
- Backend exercised origin and owner denial, ticket reuse and channel mismatch, logout, idle channels, metrics, recovery bounds, batched ordering, acknowledgement timeout and disconnect cleanup.
- Earlier checks caught fixture lint and formatting issues, a test expecting metrics before a second heartbeat, and mobile auto-scroll below the viewport after the header changed. Fixed and reran affected checks. Playwright emitted a color environment warning. No final test failures or skips.
- Regular local startup working set sampled at 191.9 MiB total across esbuild 13.3, Node 89.7 and Python 4.1 plus 84.8 MiB, excluding browser. SQLite 176128 bytes, revision 0005, WAL, FTS5 enabled, quick_check ok, zero foreign key violations and zero logs or pending rows. Direct and proxied health ok, readiness ready. No sustained load measurement.

## Phase 7 · 25 December 2026

Ran powershell.exe -NoProfile -ExecutionPolicy Bypass -File with scripts/stop.ps1, scripts/test.ps1, scripts/e2e.ps1, scripts/start.ps1 and scripts/measure.ps1. Used the local LogMindAI virtual environment Python to run scripts/verify_ingestion.py with regular servers stopped. Ran npm.cmd run lint and npm.cmd run build in frontend.

- Ruff and formatting passed. 26 pytest cases passed in 19.98 seconds, including account isolation on all five endpoints, IST boundaries, invalid ranges, empty results, heartbeat status, timed and untimed events and nearest-rank P95. Eight Vitest cases passed. ESLint, TypeScript and Vite passed. The lazy dashboard bundle was 134.20 kB gzip.
- Seven isolated Edge tests passed in 40.2 seconds. The dashboard case checked a fresh account, 28 events over seven days, active heartbeat, 25% error rate, 135 ms average, 260 ms P95, charts, application and date controls, 375 px layout with visible daily P95, empty history and recovery from a simulated 503. An initial run found stale application options. Refresh now updates the list. Mobile inspection caught a hidden percentile caption. Fixed and retested. No final failures or skips.
- Isolated restart verification inserted 1,000 timed INFO events in 0.419 seconds. Both exports preserved ordered IDs. The overview request took 75.3 ms and matched 1,000 trend rows by summed counts, 499.5 ms mean and 949 ms P95. One local sample during other testing, not a sustained benchmark.
- Regular startup sample 192.6 MiB combined working set excluding browser. SQLite 176128 bytes, revision 0005, WAL and FTS5 enabled. Readiness ready, integrity ok, zero foreign key violations, zero stored or pending logs. Confirmed five analytics routes in OpenAPI.

## Phase 8 · 25 December 2026

Used powershell.exe -NoProfile -ExecutionPolicy Bypass -File with scripts/stop.ps1, scripts/e2e.ps1, scripts/test.ps1, scripts/start.ps1 and scripts/measure.ps1. Used the local environment Python for -m pytest tests/test_ranking.py -q --tb=short from backend and scripts/verify_ingestion.py from the project root with regular servers stopped.

- Eight targeted cases passed. Randomized group ordering matched the sorted reference at K = 1, 5, 10, 17, 25 and 100. Deque counts and means matched recomputation across 32 advances. Forced SQL and heap results agreed across five metrics. Verified timestamp boundaries, account isolation, original messages, custom date selection and invalid parameters.
- Ruff passed. Full pytest passed 34 cases in 39.80 s. ESLint, eight Vitest cases, TypeScript and Vite passed. Lazy ranking JavaScript bundle 2.36 kB gzip.
- Eight isolated Edge tests passed in 50.6 s, including ranking navigation, normalization, invalid and valid custom K, HTTP and endpoint order, empty service results, 375 px layout and calendar mode. Playwright emitted a color environment warning. No final failures or skips.
- Restart check committed 1,000 timed logs in 1.093 s, verified fingerprints and 100 duplicates with no lost IDs, both exports in order, FTS5 first page 22.9 ms and overview 55.6 ms. Top 25 endpoint means and sample counts across 50 routes matched an independent expected sequence in 56.8 ms. These are single local samples during testing. Large SQL behavior was exercised by lowering the threshold in tests. No sustained load test was performed.
- Regular servers restored. Combined working set 197.3 MiB excluding browser. SQLite 176128 bytes, revision 0005, WAL, FTS5 and foreign keys enabled. Integrity ok, zero foreign key violations, no synthetic rows in regular storage. Direct and proxied health ok, readiness ready and ranking route present in OpenAPI.

## Phase 9 · 25 December 2026

- Created .runtime/sdk9 with Python 3.12 venv. Ran its python -m pip install ./sdk/python, pip check and an isolated import with -I. Confirmed the module came from site-packages. Initial optional dependency download failed during DNS resolution for psutil 7.2.2. Installed compatible psutil 7.1.3 and the project's FastAPI 0.136.3 and Uvicorn 0.43.0. Final pip check clean.
- Ran scripts/verify_sdk.py .runtime/sdk9/Scripts/python.exe using the project interpreter with regular servers stopped. Verified five examples, ten stored events, one duplicate, a connected service, captured stack, credential redaction, route template, HTTP status, elapsed time and live CPU and memory percentages. Four standalone clients ran from the isolated environment. FastAPI used the project interpreter with the installed SDK and an in-process ASGI request. All delivery used real loopback HTTP and temporary SQLite storage.
- Ran PowerShell scripts/test.ps1 and scripts/e2e.ps1. Ruff and formatting passed. 34 backend cases passed in 24.28 seconds, 16 SDK cases in 1.57 seconds, 8 frontend cases in 29.27 seconds and 8 Edge cases in about a minute. SDK cases covered concurrent producers, retries, stable IDs, oversized data, malformed timestamps, redaction, saturation, shutdown, logging recursion, optional telemetry and ASGI errors. Edge verified the SDK setup panel. ESLint, TypeScript and production build passed. Playwright issued a color environment warning. No final test failures or skips.
- Ran scripts/start.ps1 and scripts/measure.ps1. Combined regular startup working set was 195.4 MiB excluding browser and example clients. Regular SQLite 176128 bytes at revision 0005, WAL enabled, integrity ok, zero foreign key violations, zero logs and zero pending rows. Health and readiness passed.

## Phase 10 · 25 December 2026

- Used powershell.exe -NoProfile -ExecutionPolicy Bypass -File with scripts/stop.ps1, scripts/e2e.ps1, scripts/test.ps1, scripts/start.ps1 and scripts/measure.ps1. Reran the complete backend with the project environment's python -m pytest -q --tb=short after adding an inclusive threshold and missing-sample regression.
- Ruff and formatting checks passed. Final backend run 38 passed in 29.61 s. Tests covered all seven metrics, equality, sparse readings, cooldown, repeated scans, restart, recovery, manual transitions, origin checks, viewer writes, foreign ownership, app deletion, socket delivery, simulated wake-up failure, migration and downgrade.
- SDK 16 passed, Vitest 8 passed, ESLint, TypeScript and Vite passed. The lazy alert bundle was 4.08 kB gzip. Nine isolated Edge tests passed in 55.6 seconds. The alert case exercised creation, real ingestion, dashboard and toast notification, acknowledgement, investigation, resolution, history, notification records, mobile editing and disabling. The final backend display wording and units were covered by pytest after the browser run. Playwright emitted a color environment warning. No final failures or skips.
- Regular installation upgraded to revision 0006. Confirmed three alert tables, the active-episode index, readiness, OpenAPI routes and SQLite integrity. WAL and FTS5 enabled, zero foreign key violations and zero stored or pending logs. Regular SQLite file 208896 bytes. Startup working set 197.4 MiB excluding the browser. No external notifications were sent.

## Phase 11 · Machine learning

Commands run:

- `ml-venv`: verified `scikit-learn 1.9.1` imported cleanly in `%LOCALAPPDATA%\LogMindAI\ml-venv`.
- Fixed Ruff `E501` in `backend/app/ml/features.py`, import order/formatting in `backend/tests/test_ml.py`, and per-batch `log_worker.queue.join()` pacing in `backend/tests/test_ml.py` (under the `migrated` fixture's 100-item pending limit).
- `scripts/test.ps1`: backend Ruff check and format (60 files) passed; backend pytest `40 passed in 28.57s`; SDK Ruff check and format (12 files) passed; SDK pytest `16 passed in 1.03s`; frontend ESLint passed; Vitest `8 passed (4 files)`; `tsc --noEmit && vite build` passed (lazy `MachineLearning` chunk `8.32 kB`, CSS `0.59 kB`).
- Synthetic holdout evaluation from `pytest -s -v tests/test_ml.py` (120 training minutes, 30 holdout minutes, 12 labeled anomalous minutes, 6 episodes, 12 measured features, `max_export_error: 0.0`, threshold `0.6022`):
  - Isolation Forest: `flagged=8`, `precision=0.8750`, `recall=0.5833`, `f1=0.7000`, `fpr=0.0556`, `detected_episodes=4/6`, `mean_delay_seconds=75.0`.
  - 3σ baseline: `flagged=13`, `precision=0.9231`, `recall=1.0000`, `f1=0.9600`, `fpr=0.0556`, `detected_episodes=6/6`, `mean_delay_seconds=60.0`.
- `scripts/e2e.ps1` (isolated temp database, Microsoft Edge): `10 passed (1.2m)`, including training on 150 synthetic minutes in the browser UI, evaluation table, detecting 4 post-training `error_spike` minutes, expanding deviation evidence, capturing `.runtime/ml.png`, verifying 375px mobile overflow and verifying the `ML findings` `anomaly_count` alert triggered in `/alerts`.
  - In the browser E2E synthetic run (threshold `0.5916`): Isolation Forest `precision=1`, `recall=0.5833`, `f1=0.7368`, `fpr=0`, `mean_delay=75s`; 3σ baseline `precision=0.8571`, `recall=1`, `f1=0.9231`, `fpr=0.1111`, `mean_delay=60s`.
- Visual inspection of `.runtime/ml.png` confirmed clean layout, evaluation comparison table, expanded deviation table and synthetic benchmark notices.
- Regular installation upgraded from `0006` to `0007 (head)`. Verified `ml_models` and `anomalies` tables, `ix_ml_app`, `ix_anomaly_app_time` and `sqlite_autoindex_anomalies_1` indexes, `PRAGMA integrity_check = ok`, `PRAGMA foreign_key_check = []`, WAL and FTS5 enabled, original `installed_at` (`2026-12-25T07:37:34Z`) preserved. Regular SQLite file `229376` bytes.
- `scripts/start.ps1` and `scripts/measure.ps1`: direct and proxied `/health/ready` both returned `200` `ready` with revision `0007` and matching `installed_at`. OpenAPI exposes `/api/v1/anomalies`, `/api/v1/ml/evaluation`, `/api/v1/ml/status` and `/api/v1/ml/train`. Startup working set totaled `194.8 MiB` (`esbuild` `13.5`, `node` `89.7`, `python` `87.4`, `python` `4.2`) excluding the browser.

## Phase 12 · Incidents

Commands run:

- `scripts/test.ps1`: backend Ruff check and format (66 files) passed; backend pytest `41 passed in 27.57s` (including `tests/test_incidents.py` covering cross-owner evidence `404`, CSRF `403`, redaction, duplicate evidence `409`, resolve `422` gate, verify `409` gate, lifecycle transitions, verification reset on edit/reopen, Viewer `403`, `WS /ws/incidents` live frame delivery, and cascade delete); SDK Ruff check and format (12 files) passed; SDK pytest `16 passed in 0.75s`; frontend ESLint passed; Vitest `8 passed (4 files)`; `tsc --noEmit && vite build` passed (lazy `Incidents` chunk `14.93 kB`, CSS `3.71 kB`).
- `scripts/e2e.ps1` (isolated temp database, Microsoft Edge): `11 passed (1.1m)` including creating an incident with linked log evidence, attaching alert evidence, transitioning `Investigate` → blocked empty `Resolve` → filled root cause & resolution → `Resolve` → `Verify solution`, confirming the `.inc-verified` badge and `Human-verified solutions = 1`, capturing `.runtime/incidents.png`, verifying 375px mobile width overflow, and filtering by `Resolved` + `Verified only`.
- Visual inspection of `.runtime/incidents.png` confirmed clean layout, verified badge, redacted evidence cards, timeline, and fixed button icon spacing.
- Regular installation upgraded from `0007` to `0008 (head)`. Verified `incidents`, `incident_evidence`, and `incident_events` tables, all 6 indexes/constraints, `PRAGMA integrity_check = ok`, `PRAGMA foreign_key_check = []`, WAL and FTS5 enabled, and original `installed_at` (`2026-12-25T07:37:34Z`) preserved. Regular SQLite file `270,336` bytes.
- `scripts/start.ps1` and `scripts/measure.ps1`: direct and proxied `/health/ready` both returned `200` `ready` at revision `0008`. OpenAPI exposes all 8 `/api/v1/incidents` path entries (10 HTTP operations). Startup working set totaled `197.0 MiB` (`esbuild` `14.7`, `node` `89.5`, `python` `88.6`, `python` `4.2`) excluding the browser.

## Phase 13 · Assistant

Commands run:

- `scripts/test.ps1`: backend Ruff check and format (69 files) passed; backend pytest `42 passed in 38.51s` (including `tests/test_assistant.py` covering CSRF `403`, consent `422`, cross-owner `404`, offline TF-IDF citations with verified incident boost, no cross-tenant leak, external `503` without fallback, `offline_fallback` with citations, adversarial prompt-injection warnings/flagging in both query and logs, and empty-result handling); SDK Ruff check and format (12 files) passed; SDK pytest `16 passed in 0.94s`; frontend ESLint passed; Vitest `8 passed (4 files)`; `tsc --noEmit && vite build` passed (lazy `Assistant` chunk `4.71 kB`, CSS `2.24 kB`).
- `scripts/e2e.ps1` (isolated temp database, Microsoft Edge): `12 passed (1.2m)` including testing the consent error banner, checking consent, external-provider fallback mode, `Untrusted text flagged` badge on an injected log message, citation rendering, `.runtime/assistant.png` screenshot capture, and 375px mobile width overflow.
- Visual inspection of `.runtime/assistant.png` confirmed clean layout, warning banners, answer summary, citation badges, and deep links.
- `scripts/start.ps1` and `scripts/measure.ps1`: direct and proxied `/health/ready` both returned `200` `ready` at revision `0008` (`270,336` bytes). OpenAPI exposes `/api/v1/assistant/query`. Startup working set totaled `197.6 MiB` (`esbuild` `14.8`, `node` `89.5`, `python` `89.1`, `python` `4.2`) excluding the browser.

## Phase 14 · Reports

Commands run:

- `scripts/test.ps1`: backend Ruff check and format (74 files) passed; backend pytest `44 passed in 34.40s` (including `tests/test_reports.py` covering IST schedule boundary calculations, CSV formula escaping, date-range `422` validation, cross-owner `404`, JSON/CSV/PDF 1.4 export verification with `nosniff`, schedule CRUD/duplicate `409`/run/toggle/Viewer `403`/delete); SDK Ruff check and format (12 files) passed; SDK pytest `16 passed in 0.85s`; frontend ESLint passed; Vitest `8 passed (4 files)`; `tsc --noEmit && vite build` passed (lazy `Reports` chunk `8.40 kB`, CSS `2.17 kB`).
- `scripts/e2e.ps1` (isolated temp database, Microsoft Edge): `13 passed (1.5m)` including preview metrics, downloading `logmind-report.pdf`, `logmind-report.json`, and `logmind-report.csv`, creating/running/disabling a weekly schedule, capturing `.runtime/reports.png`, and verifying 375px mobile width overflow.
- Visual inspection of `.runtime/reports.png` confirmed polished download links, schedule form button, run/enable/delete controls, and KPI summary cards.
- Regular installation upgraded from `0008` to `0009 (head)`. Verified `report_schedules` table and indexes, `PRAGMA integrity_check = ok`, `PRAGMA foreign_key_check = []`, WAL and FTS5 enabled. Regular SQLite file `282,624` bytes.
- `scripts/start.ps1` and `scripts/measure.ps1`: direct and proxied `/health/ready` both returned `200` `ready` at revision `0009`. OpenAPI exposes all 5 `/api/v1/reports` path entries. Startup working set totaled `198.2 MiB` (`esbuild` `14.8`, `node` `89.7`, `python` `89.5`, `python` `4.2`) excluding the browser.

## Phase 15 performance checks

`scripts/test.ps1` passed with 48 backend, 16 SDK and 8 frontend tests. Ruff, ESLint, TypeScript and the Vite production build passed. After adding retry coverage, the four benchmark tests and backend Ruff checks passed again. A 100-event integration fixture exercises a simulated throttle response and stops on simulated pressure before a second stage.

Run the [guarded benchmark](README.md#guarded-performance-check) from the development environment. Two preflight attempts stopped with 763 MiB available. Once the build finished, the next attempt started the 1,000-event stage with 1,119 MiB available under the same limits. Each stage verifies 10% errors, p95 of 94 ms, matching dashboard and report totals, a nonempty error search and an empty processing backlog.

| Cumulative events | Added events/s | Search ms | Dashboard ms | Report ms | Min available MiB | SQLite MiB |
|---:|---:|---:|---:|---:|---:|---:|
| 1,000 | 2328.5 | 28.6 | 50.4 | 68.7 | 1111 | 4.08 |
| 5,000 | 1791.3 | 17.6 | 48.0 | 49.0 | 1095 | 8.18 |
| 10,000 | 1947.2 | 16.0 | 60.2 | 57.4 | 1080 | 11.92 |
| 25,000 | 1863.1 | 23.3 | 113.7 | 80.4 | 955 | 23.39 |
| 50,000 | 1802.0 | 52.1 | 243.0 | 149.4 | 1061 | 42.10 |
| 100,000 | stopped | - | - | - | 757 at stop | - |

The runner stopped during the last stage at 89% system memory load with 757 MiB available, below the 768 MiB floor. The 100,000-event checks did not finish. The temporary database is discarded on exit. Repeat from the beginning with more free memory. Query timings are individual in-process samples. The lowest sampled available memory is system-wide. No before-and-after speedup, sustained throughput or concurrency claim was tested.

## Audit follow-up · 26 December 2026

Commit `0fe1acc` includes the missing percentile helper and the previously untracked benchmark files. The first successful run used that implementation, before the snapshot migration. Each figure is a single timing. Throughput includes API throttling and the worker drain after each batch of 100 events.

| Events | Added events/s | Search ms | Overview ms | Preview ms | Minimum available MiB | Storage MiB |
|---:|---:|---:|---:|---:|---:|---:|
| 1,000 | 2401.6 | 17.7 | 30.5 | 35.5 | 1361 | 4.08 |
| 5,000 | 2333.6 | 12.6 | 35.2 | 33.6 | 1374 | 8.18 |
| 10,000 | 2245.2 | 15.1 | 56.7 | 47.4 | 1375 | 11.92 |
| 25,000 | 2097.4 | 28.6 | 118.6 | 92.3 | 1321 | 23.39 |
| 50,000 | 1889.6 | 45.2 | 226.3 | 146.6 | 1191 | 42.10 |
| 100,000 | 580.2 | 66.9 | 518.2 | 267.4 | 994 | 79.88 |

The updated runner on schema 0010 took three samples per query. At 50,000 events, median search, overview and preview times were 58.6, 244.0 and 145.7 ms respectively. The guard stopped this attempt in the final stage at 767 MiB available. The threshold remained 768 MiB throughout.

### Independent synthetic holdouts

`python -m pytest -q -s tests/test_ml.py -k independent` passed both cases. Each dataset uses a 120-minute training split followed by a 30-minute holdout with six episodes and twelve anomalous minutes. Delay below is the mean over detected episodes.

| Seed and base events/min | Method | Episode hits | Minute recall | F1 | False positive rate | Delay |
|---|---|---:|---:|---:|---:|---:|
| 17, 6 | Forest | 4/6 | 66.7% | 0.762 | 5.6% | 60 s |
| 17, 6 | Three sigma | 6/6 | 100% | 0.960 | 5.6% | 60 s |
| 91, 15 | Forest | 4/6 | 58.3% | 0.636 | 16.7% | 60 s |
| 91, 15 | Three sigma | 6/6 | 100% | 0.889 | 16.7% | 60 s |

The ML page displays episode counts and flags when baseline F1 exceeds forest F1. These synthetic examples do not establish live accuracy.

### Recovery and access checks

The recovered journey delivered a real SDK log over an ephemeral loopback HTTP listener, copied a live WAL database, rejected an overwrite and restored into a fresh directory. The API lifespan restarted against the restored data. The test checked the saved ID, a subsequent WebSocket delivery, tenant isolation, scoped search, counts, training, new anomalies, an alert linked to an incident, human verification and PDF/JSON export. Two fixed queries cited the verified incident first. Two unrelated queries returned no citations. The small fixture tests regression behavior only.

Four simultaneous bulk requests replayed the same events alongside two reads. The combined inserted count equaled one batch. The second account saw zero records. Schedule tests cover a leap-month boundary, Monday rollover, ownership, duplicate scans, disable, scope change, out-of-period verification, extreme dates and a 41-application PDF with an accented name.

The isolated Edge suite passed 13 tests in 1.4 minutes including the saved PDF link and mobile layout. The regular database was backed up before upgrading. Both direct and proxied readiness returned revision 0010, WAL, foreign keys and FTS5.

### Clean release verification

The original committed snapshot `b23914b` failed the isolated import. The helper was restored in `0fe1acc`. The first fresh installation exposed a separate Windows short-path mismatch in Vitest. After resolving the temporary directory to its full path, `scripts/verify_release.py --install` passed on `fec2dc6`. A new Python 3.12 environment passed pip dependency checks. The API imported, two Alembic upgrades succeeded and pytest passed 53 backend tests and 16 SDK tests. The existing ML runtime was reused. A fresh npm install added 294 packages. ESLint, eight Vitest tests, TypeScript and the production Vite build passed. The separate 13-test Edge run brings the combined count to 90.

### Final benchmark on schema 0010

After the clean build released memory, the guarded benchmark passed every stage on the updated code. All durations are medians of three in-process requests. The 768 MiB reserve and 90% load guard stayed enabled.

| Events | Added events/s | Search ms | Overview ms | Preview ms | Min available MiB | Storage MiB |
|---:|---:|---:|---:|---:|---:|---:|
| 1,000 | 2411.5 | 10.3 | 23.8 | 29.8 | 1020 | 4.08 |
| 5,000 | 2357.5 | 12.4 | 32.9 | 31.6 | 1018 | 8.19 |
| 10,000 | 2243.6 | 14.7 | 55.5 | 48.9 | 1010 | 11.92 |
| 25,000 | 2076.6 | 25.0 | 110.4 | 80.4 | 1021 | 23.39 |
| 50,000 | 1967.0 | 38.1 | 216.7 | 144.1 | 995 | 42.11 |
| 100,000 | 581.9 | 67.0 | 440.6 | 265.2 | 877 | 79.89 |

At 100,000 events the individual samples in milliseconds were 67.4, 67.0 and 65.8 for search, 440.6, 438.4 and 441.5 for overview, and 264.4, 265.2 and 266.1 for report preview. Final checks passed for 100,000 total, 10,000 errors, 94 ms p95 in the synthetic data, search matches and zero pending work.

## Hybrid detector and multiprocess validation

See [validation report](VALIDATION_REPORT.md) for all five held-out sets, the successful 60-second load run, interrupted five-minute attempts and remaining gates. The final project suite passed 58 backend, 16 SDK and 8 frontend tests. Edge passed all 13 scenarios including the new evidence and active detector checks. Regular API and proxied readiness were restored at schema revision 0010.

## Resource audit · 26 December 2026

The local suite passed all 95 previous cases and 3 new backend regressions. Totals are 61 backend, 16 SDK, 8 frontend and 13 isolated Edge. The production build passed. The [comparison](PERFORMANCE_OPTIMIZATION_REPORT.md) includes the browser heap and model probe. See the [load record](LOAD_TEST_RESULTS.md) for the exact configurations, successful five-minute tests and pressure stops.
