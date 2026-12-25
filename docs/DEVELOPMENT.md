# Development workflow

Read PROJECT_STATUS.md, TASKS.md and KNOWN_ISSUES.md before editing. Inspect git status and preserve local changes. Work through IMPLEMENTATION_PLAN.md in order. Test each change, record commands and measurements in TEST_REPORT.md and update the phase report and changelog.

Initial inventory on Windows found an empty OneDrive workspace without Git history. Git 2.52.0, Python 3.12.10 and 3.13, Node 24.12.0, npm 11.6.2 and PowerShell 5.1 were available. Use local, non-admin processes. Budget for 8 GB system RAM and integrated graphics. Keep datasets out of Git.

## SDK verification

scripts/test.ps1 runs SDK checks with the project's Python environment. For the installed-package smoke check, follow the SDK guide to create .runtime/client and install the package. With regular servers stopped run the following from the project root.

```powershell
& "$env:LOCALAPPDATA\LogMindAI\venv\Scripts\python.exe" scripts/verify_sdk.py .runtime/client/Scripts/python.exe
```

The verifier starts isolated local servers, registers an application and service, runs all five examples, checks heartbeat status, stack trace, redaction and duplicate handling, then stops the servers. The ASGI test uses the backend's FastAPI and the installed SDK. The optional metrics check runs when psutil is available. Restart normal servers with scripts/start.ps1.
