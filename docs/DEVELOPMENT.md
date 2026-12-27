# Development workflow

Read PROJECT_STATUS.md, TASKS.md and KNOWN_ISSUES.md before editing. Inspect git status and preserve local changes. Work through IMPLEMENTATION_PLAN.md in order. Test each change, record commands and measurements in TEST_REPORT.md and update the phase report and changelog.

Initial inventory on Windows found an empty OneDrive workspace without Git history. Git 2.52.0, Python 3.12.10 and 3.13, Node 24.12.0, npm 11.6.2 and PowerShell 5.1 were available. Use local, non-admin processes. Budget for 8 GB system RAM and integrated graphics. Keep datasets out of Git.

## Continuous integration

The [LogMind checks workflow](../.github/workflows/ci.yml) defines two independent checks for pull requests, pushes to `main` or `ci/phase-25` and manual runs. A new run cancels an older run for the same event and Git ref. The workflow requests read-only repository contents and disables persisted checkout credentials. It does not publish packages or deploy the app.

| Check | What it runs |
|---|---|
| Windows regression | Creates Python 3.12 and 3.13 environments, installs locked dependencies with Node 24, verifies installed versions, checks migration and recovery from Git HEAD, runs lint, backend, SDK and component tests, builds the frontend and runs isolated Edge tests. |
| Dependency advisories | Queries OSV for the pinned public package inventory. Findings fail immediately. An incomplete check retries twice at 15-second intervals and fails if still incomplete. |

The Monday schedule at 03:17 UTC (08:47 India time) runs only the advisory check. The workflow must be on the default branch with GitHub Actions enabled for the schedule to run. Branch protection is configured separately. If requiring these checks for merges, use both job names above.

For local reproduction on Windows, use an isolated user profile or disposable machine for a fresh install. Keep the regular development servers stopped during setup. Run the following from the repository root and stop at the first failure.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1
$python = "$env:LOCALAPPDATA\LogMindAI\venv\Scripts\python.exe"
& $python scripts/check_dependencies.py
& $python scripts/verify_release.py --recovery-only
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\test.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\e2e.ps1
& $python scripts/audit_dependencies.py
```

The recovery step uses Git HEAD, excluding uncommitted local changes. It runs two migrations in a disposable directory and compares a backup and restore with the pre-change SQL dump. The Windows job summary records the commit and runner platform after all regression steps pass. Preserve the run URL and the recovery step output alongside the separate advisory result.

See [advisory status codes and data sent to OSV](SECURITY.md#phase-22-advisory-checks). A passing workflow covers the tested revision and the advisory data available at run time. Keep the [release verification](REVIEWER_HANDOFF.md#automated-release-and-recovery-check) for checking a packaged ZIP.

## SDK verification

scripts/test.ps1 runs SDK checks with the project's Python environment. For the installed-package smoke check, follow the SDK guide to create .runtime/client and install the package. With regular servers stopped run the following from the project root.

```powershell
& "$env:LOCALAPPDATA\LogMindAI\venv\Scripts\python.exe" scripts/verify_sdk.py .runtime/client/Scripts/python.exe
```

The verifier starts isolated local servers, registers an application and service, runs all five examples, checks heartbeat status, stack trace, redaction and duplicate handling, then stops the servers. The ASGI test uses the backend's FastAPI and the installed SDK. The optional metrics check runs when psutil is available. Restart normal servers with scripts/start.ps1.
