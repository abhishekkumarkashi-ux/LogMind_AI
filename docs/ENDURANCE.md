# Reproduce a guarded endurance check

Use synthetic data only. Each run stages backend code in a unique local directory. It needs a free loopback port 8000, disk space for the database, and spare RAM. The runner keeps the staged files and diagnostic database for investigation. Keep them private. Use a new output directory per trial to avoid mixing results.

## Preflight

Run `--preflight-only` to check source discovery, availability of loopback port 8000 and free memory. This requires psutil and exits before copying code, installing dependencies or opening a database. A preflight pass only describes that moment. The normal runner rechecks memory before migrations and during the test. If psutil is missing and installation is enabled, the first memory check follows dependency setup.

## Windows after setup

Run from the repository root with both Python environments installed. These commands use existing packages and do not upload data.

```powershell
$python = "$env:LOCALAPPDATA\LogMindAI\venv\Scripts\python.exe"
$env:LOGMIND_ML_PYTHON = "$env:LOCALAPPDATA\LogMindAI\ml-venv\Scripts\python.exe"
& $python kaggle_endurance_runner.py --preflight-only --dataset-dir . --rate 100 --duration 3600 --sample-interval 30 --require-release
if ($LASTEXITCODE -ne 0) { throw "Resolve the preflight issue before starting." }
$out = Join-Path $env:TEMP ("logmind-results-" + [guid]::NewGuid())
& $python kaggle_endurance_runner.py --dataset-dir . --work-dir $env:TEMP --output-dir $out --skip-pip --rate 100 --batch-size 100 --duration 65 --sample-interval 10 --search-interval 15 --heavy-read-interval 30
```

After a successful smoke run, repeat in a fresh output directory with `--require-release --duration 3600 --sample-interval 30 --search-interval 60 --heavy-read-interval 300`. Allow capacity for 360,000 events plus synthetic ML training data. Choose one to eight full batches per second and at most 100 events per batch.

## Kaggle

In a trusted notebook with the source mounted, specify the directory containing `backend/` via `--dataset-dir`. Leave `LOGMIND_ML_PYTHON` unset for a single environment. Use `--skip-pip` when dependencies are preinstalled. Otherwise the runner may install packages in that notebook. Do not publish project files, secrets or databases for this exercise.

## Acceptance

Diagnostic mode can return PASS for a short smoke run. Look for **Sustained-load evidence** in the report. With `--require-release`, incomplete evidence fails the command and the report headline. This verdict covers endurance only.

The stricter mode requires at least 3,600 seconds, a target of 100 events/s or more, the exact target count, zero failed timed requests and both ML probes. Timed ingestion, ordinary reads, search, overview and report requests must all succeed. The measured load must last for the scheduled duration with at most 1% overrun for in-flight requests. Configure samples at most 60 seconds apart. Baseline and final RSS samples are required, with no gap above 90 seconds to allow for scheduling delays.

- Check exit code zero and a PASS in `ENDURANCE_TEST_REPORT.md`. Review `endurance_timeseries.csv` for sampling gaps, latency, memory and queue depth. The automated load thresholds permit up to 0.1% HTTP errors and require at least 95% of the target event count. For release evidence also require the full target, zero failed requests and a full-duration run.
- Verify a clean API exit, drained queue, SQLite checks, persisted and distinct counts, replay of the whole batch as duplicates, matching analytics and report totals, and consistent error counts. Confirm both ML probes when enabled. A run with `--no-ml-probe` cannot establish detection quality.
- The runner pauses for up to 30 seconds at baseline if available memory is below 768 MiB. A low sample then or during load fails the run. Sampling can miss transient peaks. Keep the guard intact and repeat on a host with more headroom. Interrupted runs do not establish capacity.
