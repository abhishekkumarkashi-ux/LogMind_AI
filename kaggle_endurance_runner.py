#!/usr/bin/env python3
"""Self-contained endurance/soak test runner for LogMindAI on Kaggle Notebooks.

Stages backend source from /kaggle/input/<dataset-slug> under a unique work directory,
keeps SQLite and API logs there so /kaggle/working stays clean,
starts the FastAPI backend in low-memory mode on 127.0.0.1:8000, runs an async
load test at a configurable event rate and duration, verifies anomaly detection,
samples psutil & latency metrics every 60 seconds, and writes:
  - /kaggle/working/endurance_timeseries.csv
  - /kaggle/working/ENDURANCE_TEST_REPORT.md
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import importlib.metadata
import importlib.util
import json
import math
import os
import random
import secrets
import shutil
import socket
import sqlite3
import statistics
import subprocess
import sys
import time
import tempfile
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

MIB = 1024**2
GIB = 1024**3
WRITE_HEADERS = {"Origin": "http://localhost:5175", "X-LogMind-Request": "1"}
SQLITE_DT_FMT = "%Y-%m-%d %H:%M:%S.%f"

API_HOST = "127.0.0.1"
API_PORT = 8000
MEMORY_FLOOR_MIB = 768
API_ORIGIN = f"http://{API_HOST}:{API_PORT}"

# Package requirements aligned with backend/requirements.txt (ranges avoid clobbering
# Kaggle's preinstalled scientific packages).
CORE_PACKAGES: list[tuple[str, str, tuple[int, ...] | None, tuple[int, ...] | None]] = [
    ("fastapi", "fastapi>=0.120,<0.137", (0, 120), (0, 137)),
    ("uvicorn", "uvicorn[standard]>=0.35,<0.44", (0, 35), (0, 44)),
    ("SQLAlchemy", "SQLAlchemy>=2.0.38,<2.1", (2, 0, 38), (2, 1)),
    ("aiosqlite", "aiosqlite>=0.21,<0.23", (0, 21), (0, 23)),
    ("alembic", "alembic>=1.15,<1.19", (1, 15), (1, 19)),
    ("pydantic-settings", "pydantic-settings>=2.9,<2.14", (2, 9), (2, 14)),
    ("argon2-cffi", "argon2-cffi>=25.1,<26", (25, 1), (26,)),
    ("email-validator", "email-validator>=2.2,<3", (2, 2), (3,)),
    ("httpx", "httpx>=0.27", (0, 27), None),
    ("psutil", "psutil>=5.9", (5, 9), None),
]

ML_PACKAGES: list[tuple[str, str]] = [
    ("numpy", "numpy"),
    ("scipy", "scipy"),
    ("joblib", "joblib"),
    ("threadpoolctl", "threadpoolctl"),
    ("sklearn", "scikit-learn"),
]

CSV_FIELDS = [
    "timestamp_utc",
    "elapsed_s",
    "phase",
    "api_rss_mib",
    "api_vms_mib",
    "api_cpu_pct",
    "sys_mem_used_pct",
    "sys_mem_available_mib",
    "target_eps",
    "window_events_accepted",
    "window_accepted_eps",
    "total_events_accepted",
    "total_http_requests",
    "window_http_requests",
    "total_http_failed",
    "window_http_failed",
    "http_429_count",
    "http_503_count",
    "error_rate_pct",
    "pending_queue_depth",
    "persisted_logs",
    "db_size_mib",
    "wal_size_mib",
    "disk_free_gib",
    "p50_ms",
    "p95_ms",
    "p99_ms",
    "ingest_p50_ms",
    "ingest_p95_ms",
    "ingest_p99_ms",
    "read_p95_ms",
    "search_p95_ms",
    "overview_ms",
    "report_preview_ms",
    "ml_anomalies_count",
    "ml_scored_windows",
]


def parse_version_tuple(version_str: str) -> tuple[int, ...]:
    parts: list[int] = []
    for token in version_str.split("."):
        digits = ""
        for ch in token:
            if ch.isdigit():
                digits += ch
            else:
                break
        if digits:
            parts.append(int(digits))
        else:
            break
    return tuple(parts)


def version_in_range(
    version_str: str,
    min_ver: tuple[int, ...] | None,
    max_ver: tuple[int, ...] | None,
) -> bool:
    current = parse_version_tuple(version_str)
    if not current:
        return False
    if min_ver is not None and current < min_ver:
        return False
    if max_ver is not None and current >= max_ver:
        return False
    return True


def env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    return int(raw) if raw not in (None, "") else default


def env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    return float(raw) if raw not in (None, "") else default


def env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw in (None, ""):
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def utc_now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    rank = max(0, min(len(ordered) - 1, math.ceil(len(ordered) * pct / 100.0) - 1))
    return round(ordered[rank], 3)


def linear_slope_per_hour(points: list[tuple[float, float]]) -> float | None:
    if len(points) < 3:
        return None
    xs = [p[0] / 3600.0 for p in points]
    ys = [p[1] for p in points]
    mx = sum(xs) / len(xs)
    my = sum(ys) / len(ys)
    denom = sum((x - mx) ** 2 for x in xs)
    if denom <= 1e-12:
        return 0.0
    numer = sum((x - mx) * (y - my) for x, y in zip(xs, ys, strict=True))
    return round(numer / denom, 3)


def find_dataset_dir(explicit: str | None) -> Path:
    if explicit:
        candidate = Path(explicit).expanduser().resolve()
        if (candidate / "backend" / "app" / "main.py").is_file():
            return candidate
        raise FileNotFoundError(
            f"Dataset dir {candidate} does not contain backend/app/main.py"
        )
    search_roots = [Path("/kaggle/input"), Path(__file__).resolve().parent]
    for root in search_roots:
        if not root.exists():
            continue
        if (root / "backend" / "app" / "main.py").is_file():
            return root.resolve()
        # Walk up to depth 4 to handle /kaggle/input/<slug>, nested zips, or
        # /kaggle/input/datasets/<owner>/<slug>.
        for current, dirs, _files in os.walk(root):
            depth = len(Path(current).relative_to(root).parts)
            if depth >= 4:
                dirs[:] = []
                continue
            dirs[:] = [
                d
                for d in dirs
                if d not in {".git", ".venv", "venv", "node_modules", "__pycache__"}
            ]
            cur_path = Path(current)
            if (cur_path / "backend" / "app" / "main.py").is_file():
                return cur_path.resolve()
    raise FileNotFoundError(
        "Could not locate LogMindAI dataset containing backend/app/main.py under /kaggle/input"
    )


def copy_project_to_tmp(dataset_dir: Path, app_dir: Path, data_dir: Path) -> None:
    data_dir.mkdir(parents=True, exist_ok=False)
    ignore = shutil.ignore_patterns(
        ".git",
        ".venv",
        "venv",
        "node_modules",
        "__pycache__",
        ".pytest_cache",
        ".ruff_cache",
        "*.db",
        "*.sqlite",
        "*.sqlite3",
        "*.sqlite3-wal",
        "*.sqlite3-shm",
        ".env",
    )
    print(f"[setup] Copying {dataset_dir} -> {app_dir}", flush=True)
    # Only stage backend sources. Keep local runtime data and prior runs untouched.
    if app_dir.is_relative_to(dataset_dir / "backend"):
        raise ValueError("Choose a work directory outside the backend source")
    shutil.copytree(dataset_dir / "backend", app_dir / "backend", ignore=ignore)
    if not (app_dir / "backend" / "app" / "main.py").is_file():
        raise RuntimeError(
            f"Copy failed: missing {app_dir / 'backend' / 'app' / 'main.py'}"
        )
    # Ensure no stray local .env overrides explicit env vars.
    stray_env = app_dir / "backend" / ".env"
    if stray_env.exists():
        stray_env.unlink()


def install_dependencies(ml_probe_enabled: bool) -> dict[str, str]:
    to_install: list[str] = []
    for dist_name, spec, min_ver, max_ver in CORE_PACKAGES:
        try:
            installed = importlib.metadata.version(dist_name)
        except importlib.metadata.PackageNotFoundError:
            to_install.append(spec)
            continue
        if not version_in_range(installed, min_ver, max_ver):
            to_install.append(spec)

    if to_install:
        print(
            f"[deps] Installing missing/out-of-range packages: {', '.join(to_install)}",
            flush=True,
        )
        cmd = [sys.executable, "-m", "pip", "install", "-q", "--no-input", *to_install]
        res = subprocess.run(cmd, check=False)
        if res.returncode != 0 and any("uvicorn[standard]" in p for p in to_install):
            # Fallback if optional native extras fail to build in an exotic container.
            fallback = [
                "uvicorn>=0.35,<0.44" if p.startswith("uvicorn[standard]") else p
                for p in to_install
            ]
            print("[deps] Retrying without uvicorn[standard] extras...", flush=True)
            subprocess.run(
                [sys.executable, "-m", "pip", "install", "-q", "--no-input", *fallback],
                check=True,
            )
        elif res.returncode != 0:
            raise RuntimeError(f"pip install failed with exit code {res.returncode}")

    if ml_probe_enabled:
        missing_ml = [
            pkg for mod, pkg in ML_PACKAGES if importlib.util.find_spec(mod) is None
        ]
        if missing_ml:
            print(
                f"[deps] Installing missing ML packages: {', '.join(missing_ml)}",
                flush=True,
            )
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "pip",
                    "install",
                    "-q",
                    "--no-input",
                    *missing_ml,
                ],
                check=True,
            )

    versions: dict[str, str] = {"python": sys.version.split()[0]}
    for dist_name in (
        "fastapi",
        "uvicorn",
        "SQLAlchemy",
        "aiosqlite",
        "alembic",
        "pydantic",
        "pydantic-settings",
        "httpx",
        "psutil",
        "scikit-learn",
        "numpy",
    ):
        try:
            versions[dist_name] = importlib.metadata.version(dist_name)
        except importlib.metadata.PackageNotFoundError:
            versions[dist_name] = "missing"
    print(f"[deps] Environment versions: {json.dumps(versions)}", flush=True)
    return versions


def build_backend_env(data_dir: Path) -> dict[str, str]:
    env = os.environ.copy()
    env.update(
        {
            "LOGMIND_PROFILE": "low_memory",
            "LOGMIND_DATA_DIR": str(data_dir),
            "LOGMIND_PENDING_LOG_LIMIT": str(env_int("LOGMIND_PENDING_LOG_LIMIT", 500)),
            "LOGMIND_LOG_BATCH_SIZE": str(env_int("LOGMIND_LOG_BATCH_SIZE", 50)),
            "LOGMIND_SQLITE_CACHE_KIB": str(env_int("LOGMIND_SQLITE_CACHE_KIB", 1024)),
            "LOGMIND_MODEL_CACHE_ENTRIES": str(
                env_int("LOGMIND_MODEL_CACHE_ENTRIES", 2)
            ),
            "LOGMIND_BUSY_TIMEOUT_MS": str(env_int("LOGMIND_BUSY_TIMEOUT_MS", 3000)),
            "LOGMIND_SESSION_HOURS": "24",
            "LOGMIND_ML_TRAINING_ENABLED": "false",
            "PYTHONUNBUFFERED": "1",
            "OMP_NUM_THREADS": "1",
            "OPENBLAS_NUM_THREADS": "1",
            "MKL_NUM_THREADS": "1",
            "BLIS_NUM_THREADS": "1",
            "NUMEXPR_NUM_THREADS": "1",
        }
    )
    return env


def run_migrations(backend_dir: Path, backend_env: dict[str, str]) -> None:
    print("[db] Running Alembic migrations to head...", flush=True)
    res = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "alembic.ini", "upgrade", "head"],
        cwd=str(backend_dir),
        env=backend_env,
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0:
        raise RuntimeError(
            f"Alembic migration failed (rc={res.returncode}):\n{res.stdout}\n{res.stderr}"
        )


def start_api_subprocess(
    backend_dir: Path, backend_env: dict[str, str], api_log_path: Path
) -> tuple[subprocess.Popen[bytes], Any]:
    api_log_path.parent.mkdir(parents=True, exist_ok=True)
    log_handle = api_log_path.open("wb")
    cmd = [
        sys.executable,
        "-c",
        """
import asyncio, os, sys, uvicorn
from pathlib import Path

async def serve():
    folder = Path(sys.argv[1])
    config = uvicorn.Config("app.main:app", host="127.0.0.1", port=int(sys.argv[2]),
                            ws="none", access_log=False, log_level="warning")
    server = uvicorn.Server(config)
    task = asyncio.create_task(server.serve())
    while not task.done():
        if server.started and not (folder / "worker.pid").exists():
            (folder / "worker.pid").write_text(str(os.getpid()))
        if (folder / "stop").exists():
            server.should_exit = True
            break
        await asyncio.sleep(0.25)
    await task

asyncio.run(serve())
""",
        str(api_log_path.parent),
        str(API_PORT),
    ]
    print(f"[api] Starting backend: {API_ORIGIN} (log -> {api_log_path})", flush=True)
    proc = subprocess.Popen(
        cmd,
        cwd=str(backend_dir),
        env=backend_env,
        stdout=log_handle,
        stderr=subprocess.STDOUT,
    )
    return proc, log_handle


def wait_for_ready(
    proc: subprocess.Popen[bytes], api_log_path: Path, timeout_s: float = 60.0
) -> dict[str, Any]:
    import httpx

    deadline = time.monotonic() + timeout_s
    last_error = "no response yet"
    with httpx.Client(trust_env=False, timeout=5.0) as client:
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                tail = read_log_tail(api_log_path, 40)
                raise RuntimeError(
                    f"API subprocess exited early with code {proc.returncode}.\n{tail}"
                )
            if not (api_log_path.parent / "worker.pid").exists():
                time.sleep(0.25)
                continue
            try:
                resp = client.get(f"{API_ORIGIN}/health/ready")
                if resp.status_code == 200:
                    payload = resp.json()
                    if payload.get("status") == "ready":
                        print(f"[api] Ready: {json.dumps(payload)}", flush=True)
                        return payload
                    last_error = f"status={payload.get('status')}"
                else:
                    last_error = f"HTTP {resp.status_code}: {resp.text[:200]}"
            except Exception as exc:
                last_error = f"{type(exc).__name__}: {exc}"
            time.sleep(0.5)
    tail = read_log_tail(api_log_path, 40)
    raise TimeoutError(
        f"API failed readiness check within {timeout_s}s ({last_error}).\n{tail}"
    )


def stop_api_subprocess(
    proc: subprocess.Popen[bytes] | None, log_handle: Any
) -> int | None:
    rc: int | None = None
    if proc is not None:
        if proc.poll() is None:
            print(f"[api] Gracefully terminating PID {proc.pid}...", flush=True)
            Path(log_handle.name).with_name("stop").touch()
            try:
                rc = proc.wait(timeout=20)
            except subprocess.TimeoutExpired:
                print("[api] Graceful stop timed out; sending SIGKILL...", flush=True)
                proc.kill()
                rc = proc.wait(timeout=10)
        else:
            rc = proc.returncode
        print(f"[api] Stopped (exit code {rc})", flush=True)
    if log_handle is not None:
        try:
            log_handle.close()
        except Exception:
            pass
    return rc


def read_log_tail(path: Path, max_lines: int = 40) -> str:
    if not path.is_file():
        return "(no api log file)"
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    return "\n".join(lines[-max_lines:])


def query_sqlite_stats(db_path: Path, load_app_id: int | None = None) -> dict[str, Any]:
    stats: dict[str, Any] = {
        "pending_queue_depth": None,
        "persisted_logs": None,
        "db_size_mib": 0.0,
        "wal_size_mib": 0.0,
    }
    if db_path.is_file():
        stats["db_size_mib"] = round(db_path.stat().st_size / MIB, 2)
    wal_path = db_path.with_name(db_path.name + "-wal")
    if wal_path.is_file():
        stats["wal_size_mib"] = round(wal_path.stat().st_size / MIB, 2)
    if not db_path.is_file():
        return stats
    try:
        uri = db_path.resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True, timeout=2.0)) as conn:
            stats["pending_queue_depth"] = conn.execute(
                "SELECT count(*) FROM pending_logs"
            ).fetchone()[0]
            if load_app_id is not None:
                stats["persisted_logs"] = conn.execute(
                    "SELECT count(*) FROM logs WHERE application_id = ?", (load_app_id,)
                ).fetchone()[0]
            else:
                stats["persisted_logs"] = conn.execute(
                    "SELECT count(*) FROM logs"
                ).fetchone()[0]
    except sqlite3.Error:
        pass
    return stats


def train_probe_model_subprocess(
    backend_dir: Path, start_iso: str, minutes: int, seed: int
) -> dict[str, Any]:
    """Train a real IsolationForest model in a separate interpreter, matching LogMindAI."""
    script = """
import json, os, statistics, subprocess, sys, time
from datetime import datetime, timedelta
from types import SimpleNamespace
from app.ml.features import Bucket, NAMES
from app.ml.score import decide, score
from app.ml.train import train
from app.services.log_processing import derive
from scripts.synthetic import generate

start = datetime.fromisoformat(sys.argv[1])
minutes = int(sys.argv[2])
seed = int(sys.argv[3])
events = list(generate(start, minutes, seed=seed, app="Payment Service Demo", rate=10))
buckets = [Bucket() for _ in range(minutes)]
for ev in events:
    at = datetime.fromisoformat(ev["timestamp"])
    idx = int((at - start).total_seconds() // 60)
    meta = ev["metadata"]
    _, fingerprint = derive(ev["message"], None)
    buckets[idx].add(SimpleNamespace(
        level=ev["level"],
        response_time_ms=ev["response_time_ms"],
        fingerprint=fingerprint,
        dataset=meta["logmind_dataset"],
        truth=meta["logmind_truth"],
        **meta,
    ))
rows = [b.finish(start + timedelta(minutes=i)) for i, b in enumerate(buckets)]
if os.getenv("LOGMIND_ML_PYTHON"):
    fitted = json.loads(subprocess.run(
        [os.environ["LOGMIND_ML_PYTHON"], "-m", "app.ml.train"],
        input=json.dumps({"rows": rows, "names": list(NAMES)}),
        capture_output=True, text=True, check=True, timeout=120
    ).stdout)
else:
    fitted = train(rows, list(NAMES))
if "error" in fitted:
    raise RuntimeError(fitted["error"])
model = fitted["model"]
sample_vals = rows[-1]["values"]
times_ms = []
for _ in range(200):
    t0 = time.perf_counter()
    s = score(model, sample_vals)
    decide(model, sample_vals, s)
    times_ms.append((time.perf_counter() - t0) * 1000.0)
print(json.dumps({
    "events": events,
    "train_end_at": rows[fitted["evaluation"]["training"] - 1]["at"],
    "last_at": rows[-1]["at"],
    "dataset": fitted["evaluation"]["dataset"],
    "model": model,
    "evaluation": fitted["evaluation"],
    "median_infer_ms": round(statistics.median(times_ms), 4),
    "p95_infer_ms": round(sorted(times_ms)[189], 4),
}))
"""
    env = os.environ.copy()
    env.update(
        {
            "OMP_NUM_THREADS": "1",
            "OPENBLAS_NUM_THREADS": "1",
            "MKL_NUM_THREADS": "1",
            "BLIS_NUM_THREADS": "1",
            "NUMEXPR_NUM_THREADS": "1",
        }
    )
    res = subprocess.run(
        [sys.executable, "-c", script, start_iso, str(minutes), str(seed)],
        cwd=str(backend_dir),
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    if res.returncode != 0:
        raise RuntimeError(f"ML probe training failed:\n{res.stdout}\n{res.stderr}")
    return json.loads(res.stdout)


def make_fresh_anomaly_events(
    minute_utc: datetime, seed: int, tag: str
) -> list[dict[str, Any]]:
    """Generate a single unmistakable outage/latency anomaly minute for the ML probe app."""
    dataset = f"synthetic-Payment Service Demo-{seed}"
    events = []
    for j in range(18):
        stamp = minute_utc + timedelta(seconds=55 * j / 18)
        events.append(
            {
                "event_id": f"probe-post-{tag}-{j}",
                "timestamp": stamp.isoformat(),
                "level": "CRITICAL",
                "status_code": 503,
                "message": f"[SYNTHETIC] Payment Service Demo outage sample {j}",
                "source": "synthetic",
                "response_time_ms": 9200.0,
                "metadata": {
                    "logmind_dataset": dataset,
                    "logmind_truth": True,
                    "scenario": "outage",
                    "cpu_percent": 99,
                    "memory_percent": 98,
                    "request_rate": 0.3,
                    "db_latency_ms": 4800,
                    "endpoint": "/demo/{id}",
                },
            }
        )
    return events


def insert_model_version(
    db_path: Path,
    app_id: int,
    model: dict[str, Any],
    evaluation: dict[str, Any],
    cursor_iso: str,
) -> int:
    now_naive = datetime.now(UTC).replace(tzinfo=None).strftime(SQLITE_DT_FMT)
    cursor_naive = (
        datetime.fromisoformat(cursor_iso)
        .astimezone(UTC)
        .replace(tzinfo=None)
        .strftime(SQLITE_DT_FMT)
    )
    with closing(sqlite3.connect(db_path, timeout=10.0)) as conn:
        cur = conn.execute(
            """
            INSERT INTO ml_models (application_id, created_at, evaluation, artifact, cursor, scored, last_score)
            VALUES (?, ?, ?, ?, ?, 0, NULL)
            """,
            (
                app_id,
                now_naive,
                json.dumps(evaluation),
                json.dumps(model),
                cursor_naive,
            ),
        )
        conn.commit()
        return int(cur.lastrowid)


def wait_pending_drain(db_path: Path, timeout_s: float = 30.0) -> int:
    deadline = time.monotonic() + timeout_s
    last = -1
    while time.monotonic() < deadline:
        stats = query_sqlite_stats(db_path)
        pending = stats["pending_queue_depth"]
        if pending is not None:
            last = pending
            if pending == 0:
                return 0
        time.sleep(0.25)
    return last


def make_load_batch(
    run_tag: str, producer_id: int, start_seq: int, size: int, rng: random.Random
) -> list[dict[str, Any]]:
    stamp = datetime.now(UTC).isoformat()
    out = []
    for i in range(size):
        seq = start_seq + i
        is_error = (seq % 10) == 0
        out.append(
            {
                "event_id": f"soak-{run_tag}-p{producer_id}-{seq}",
                "timestamp": stamp,
                "level": "ERROR" if is_error else "INFO",
                "message": (
                    f"Checkout timeout for order {seq}"
                    if is_error
                    else f"Checkout complete for order {seq}"
                ),
                "response_time_ms": float(rng.randrange(1, 501)),
                "status_code": 504 if is_error else 200,
            }
        )
    return out


class WindowMetrics:
    def __init__(self) -> None:
        self.all_ms: list[float] = []
        self.ingest_ms: list[float] = []
        self.read_ms: list[float] = []
        self.search_ms: list[float] = []
        self.overview_ms: list[float] = []
        self.report_ms: list[float] = []
        self.http_requests = 0
        self.http_failed = 0
        self.events_accepted = 0

    def reset(self) -> None:
        self.__init__()


async def run_endurance(
    cfg: dict[str, Any],
    api_proc: subprocess.Popen[bytes],
    backend_dir: Path,
    db_path: Path,
    csv_path: Path,
) -> dict[str, Any]:
    import httpx

    target_eps: int = cfg["target_eps"]
    duration_s: int = cfg["duration_seconds"]
    batch_size: int = cfg["batch_size"]
    sample_interval_s: int = cfg["sample_interval_seconds"]
    ml_probe_enabled: bool = cfg["ml_probe_enabled"]
    run_tag = secrets.token_hex(4)

    if target_eps % batch_size != 0:
        raise ValueError(
            f"TARGET_EPS ({target_eps}) must be divisible by BATCH_SIZE ({batch_size})"
        )
    batches_per_sec = target_eps // batch_size
    if batches_per_sec > 8:
        raise ValueError(
            f"batches_per_sec={batches_per_sec} exceeds LogMindAI 600 req/min / 8 in-flight limit"
        )

    proc_info = psutil.Process(int((cfg["work_dir"] / "worker.pid").read_text()))
    proc_info.cpu_percent(interval=None)  # prime CPU counter

    summary: dict[str, Any] = {
        "run_tag": run_tag,
        "started_at": utc_now_iso(),
        "ended_at": None,
        "target_eps": target_eps,
        "duration_seconds": duration_s,
        "batch_size": batch_size,
        "batches_per_sec": batches_per_sec,
        "sample_interval_seconds": sample_interval_s,
        "total_events_accepted": 0,
        "total_events_expected": target_eps * duration_s,
        "successful_requests": {},
        "total_http_requests": 0,
        "total_http_failed": 0,
        "http_429_count": 0,
        "http_503_count": 0,
        "error_status_counts": {},
        "all_latencies_ms_sample_max": 0.0,
        "rss_samples": [],
        "cpu_samples": [],
        "timeseries_rows": 0,
        "ml_probe": {"enabled": ml_probe_enabled, "passed": not ml_probe_enabled},
        "reconciliation": {},
        "failures": [],
        "passed": False,
        "api_crashed": False,
    }

    # Global reservoir for overall latency percentiles (bounded memory even on 12h runs).
    max_reservoir = 50000
    all_ingest_latencies: list[float] = []
    all_ingest_seen = 0
    reservoir_rng = random.Random(1337)

    def record_global_ingest(ms: float) -> None:
        nonlocal all_ingest_seen
        all_ingest_seen += 1
        if len(all_ingest_latencies) < max_reservoir:
            all_ingest_latencies.append(ms)
        else:
            idx = reservoir_rng.randrange(all_ingest_seen)
            if idx < max_reservoir:
                all_ingest_latencies[idx] = ms

    window = WindowMetrics()
    last_heavy_overview_ms: float | None = None
    last_heavy_report_ms: float | None = None
    stop_event = asyncio.Event()

    limits = httpx.Limits(max_connections=8, max_keepalive_connections=8)
    async with httpx.AsyncClient(
        base_url=API_ORIGIN, trust_env=False, timeout=30.0, limits=limits
    ) as http:
        # 1) Provision isolated account & applications
        email = f"endurance-{run_tag}@example.org"
        pw = secrets.token_urlsafe(24)
        (
            await http.post(
                "/api/v1/auth/register",
                headers=WRITE_HEADERS,
                json={"email": email, "full_name": "Kaggle Endurance", "password": pw},
            )
        ).raise_for_status()

        load_app = (
            (
                await http.post(
                    "/api/v1/applications",
                    headers=WRITE_HEADERS,
                    json={"name": "Endurance Load"},
                )
            )
            .raise_for_status()
            .json()
        )
        load_app_id = int(load_app["id"])
        load_key = (
            (
                await http.post(
                    f"/api/v1/applications/{load_app_id}/keys",
                    headers=WRITE_HEADERS,
                    json={"key_name": "soak-writer"},
                )
            )
            .raise_for_status()
            .json()["api_key"]
        )
        load_headers = {"X-API-Key": load_key}

        # 2) Optional ML Anomaly Probe setup (separate application so datasets never mix)
        ml_app_id: int | None = None
        ml_headers: dict[str, str] | None = None
        ml_seed = 42
        ml_initial_anomalies = 0
        if ml_probe_enabled:
            try:
                ml_app = (
                    (
                        await http.post(
                            "/api/v1/applications",
                            headers=WRITE_HEADERS,
                            json={"name": "ML Anomaly Probe"},
                        )
                    )
                    .raise_for_status()
                    .json()
                )
                ml_app_id = int(ml_app["id"])
                ml_key = (
                    (
                        await http.post(
                            f"/api/v1/applications/{ml_app_id}/keys",
                            headers=WRITE_HEADERS,
                            json={"key_name": "ml-probe"},
                        )
                    )
                    .raise_for_status()
                    .json()["api_key"]
                )
                ml_headers = {"X-API-Key": ml_key}

                # Place 150 historical synthetic minutes ending 5 min ago so post-soak probe is strictly newer.
                hist_start = datetime.now(UTC).replace(
                    second=0, microsecond=0
                ) - timedelta(minutes=155)
                print(
                    f"[ml] Training IsolationForest probe model (150 windows starting {hist_start.isoformat()})...",
                    flush=True,
                )
                probe = await asyncio.to_thread(
                    train_probe_model_subprocess,
                    backend_dir,
                    hist_start.isoformat(),
                    150,
                    ml_seed,
                )
                events = probe["events"]
                for i in range(0, len(events), 100):
                    resp = await http.post(
                        "/api/v1/logs/bulk",
                        headers=ml_headers,
                        json=events[i : i + 100],
                    )
                    resp.raise_for_status()
                    if i % 300 == 0:
                        await asyncio.to_thread(wait_pending_drain, db_path, 15.0)
                pending_left = await asyncio.to_thread(
                    wait_pending_drain, db_path, 30.0
                )
                if pending_left != 0:
                    raise RuntimeError(
                        f"ML probe seed logs did not drain (pending={pending_left})"
                    )

                model_id = await asyncio.to_thread(
                    insert_model_version,
                    db_path,
                    ml_app_id,
                    probe["model"],
                    probe["evaluation"],
                    probe["train_end_at"],
                )
                # Wait up to 30s for the live FastAPI Detector loop to score the 30 holdout windows.
                ml_status = {}
                anomalies = []
                deadline = time.monotonic() + 30.0
                while time.monotonic() < deadline:
                    st_resp = await http.get(
                        f"/api/v1/ml/status?application_id={ml_app_id}"
                    )
                    st_resp.raise_for_status()
                    ml_status = st_resp.json()
                    model_info = ml_status.get("model") or {}
                    an_resp = await http.get(
                        f"/api/v1/anomalies?application_id={ml_app_id}"
                    )
                    an_resp.raise_for_status()
                    anomalies = an_resp.json()
                    if (model_info.get("scored") or 0) >= 30 and len(anomalies) > 0:
                        break
                    await asyncio.sleep(2.0)

                scored_count = (ml_status.get("model") or {}).get("scored") or 0
                max_err = probe["evaluation"].get("max_export_error")
                ml_initial_anomalies = len(anomalies)
                ok_initial = (
                    ml_status.get("state") == "trained"
                    and scored_count >= 30
                    and ml_initial_anomalies > 0
                    and max_err is not None
                    and max_err <= 1e-10
                )
                summary["ml_probe"] = {
                    "enabled": True,
                    "model_id": model_id,
                    "application_id": ml_app_id,
                    "state_pre": ml_status.get("state"),
                    "median_infer_ms": probe["median_infer_ms"],
                    "p95_infer_ms": probe["p95_infer_ms"],
                    "max_export_error": max_err,
                    "holdout_hybrid": probe["evaluation"].get("hybrid"),
                    "holdout_forest": probe["evaluation"].get("forest"),
                    "scored_pre": scored_count,
                    "anomalies_pre": ml_initial_anomalies,
                    "pre_check_passed": ok_initial,
                    "post_check_passed": None,
                    "passed": ok_initial,
                }
                print(
                    f"[ml] Pre-soak probe: state={ml_status.get('state')} scored={scored_count} "
                    f"anomalies={ml_initial_anomalies} median_infer_ms={probe['median_infer_ms']} "
                    f"max_export_error={max_err}",
                    flush=True,
                )
                if not ok_initial:
                    summary["failures"].append(
                        f"ML pre-soak probe failed: state={ml_status.get('state')}, "
                        f"scored={scored_count}, anomalies={ml_initial_anomalies}, max_export_error={max_err}"
                    )
            except Exception as exc:
                summary["ml_probe"] = {
                    "enabled": True,
                    "passed": False,
                    "error": f"{type(exc).__name__}: {exc}",
                }
                summary["failures"].append(
                    f"ML pre-soak probe exception: {type(exc).__name__}: {exc}"
                )
                print(f"[ml] Pre-soak probe ERROR: {exc}", flush=True)

        # Open CSV writer
        csv_path.parent.mkdir(parents=True, exist_ok=True)
        csv_file = csv_path.open("w", newline="", encoding="utf-8")
        writer = csv.DictWriter(csv_file, fieldnames=CSV_FIELDS)
        writer.writeheader()
        csv_file.flush()

        def count_failure(status_key: str) -> None:
            summary["total_http_failed"] += 1
            window.http_failed += 1
            counts = summary["error_status_counts"]
            counts[status_key] = counts.get(status_key, 0) + 1
            if status_key == "429":
                summary["http_429_count"] += 1
            elif status_key == "503":
                summary["http_503_count"] += 1

        async def tracked_request(
            method: str,
            path: str,
            kind: str,
            **kwargs: Any,
        ) -> httpx.Response | None:
            nonlocal last_heavy_overview_ms, last_heavy_report_ms
            t0 = time.perf_counter()
            summary["total_http_requests"] += 1
            window.http_requests += 1
            try:
                resp = await http.request(method, path, **kwargs)
                ms = (time.perf_counter() - t0) * 1000.0
                if ms > summary["all_latencies_ms_sample_max"]:
                    summary["all_latencies_ms_sample_max"] = round(ms, 3)
                window.all_ms.append(ms)
                if kind == "ingest":
                    window.ingest_ms.append(ms)
                    record_global_ingest(ms)
                elif kind == "read":
                    window.read_ms.append(ms)
                elif kind == "search":
                    window.search_ms.append(ms)
                elif kind == "overview":
                    window.overview_ms.append(ms)
                    last_heavy_overview_ms = round(ms, 3)
                elif kind == "report":
                    window.report_ms.append(ms)
                    last_heavy_report_ms = round(ms, 3)
                if 200 <= resp.status_code < 300:
                    counts = summary["successful_requests"]
                    counts[kind] = counts.get(kind, 0) + 1
                    return resp
                count_failure(str(resp.status_code))
                return resp
            except Exception as exc:
                ms = (time.perf_counter() - t0) * 1000.0
                window.all_ms.append(ms)
                count_failure(type(exc).__name__)
                return None

        async def get_ml_counts() -> tuple[int | None, int | None]:
            if not ml_app_id:
                return None, None
            try:
                st = await http.get(f"/api/v1/ml/status?application_id={ml_app_id}")
                an = await http.get(f"/api/v1/anomalies?application_id={ml_app_id}")
                if st.status_code == 200 and an.status_code == 200:
                    model_info = st.json().get("model") or {}
                    return len(an.json()), model_info.get("scored")
            except Exception:
                pass
            return None, None

        async def emit_sample(
            phase: str, elapsed_s: float, window_duration_s: float
        ) -> dict[str, Any]:
            api_rss = 0.0
            api_vms = 0.0
            api_cpu = 0.0
            if api_proc.poll() is None:
                try:
                    mi = proc_info.memory_info()
                    api_rss = round(mi.rss / MIB, 2)
                    api_vms = round(mi.vms / MIB, 2)
                    api_cpu = round(proc_info.cpu_percent(interval=None), 2)
                except psutil.Error:
                    pass
            vm = psutil.virtual_memory()
            if phase == "baseline":
                # Allow transient pressure from the training subprocess to clear.
                for _ in range(30):
                    if vm.available >= MEMORY_FLOOR_MIB * MIB:
                        break
                    await asyncio.sleep(1)
                    vm = psutil.virtual_memory()
            if not stop_event.is_set() and (
                vm.available < MEMORY_FLOOR_MIB * MIB
                or api_rss > cfg["max_absolute_rss_mib"]
            ):
                summary["failures"].append(
                    f"Resource guard stopped load: available={vm.available / MIB:.1f} MiB, API RSS={api_rss} MiB"
                )
                stop_event.set()
            disk_free_gib = round(shutil.disk_usage(db_path.parent).free / GIB, 2)
            sq = await asyncio.to_thread(query_sqlite_stats, db_path, load_app_id)
            ml_anoms, ml_scored = await get_ml_counts()
            err_rate = (
                round(
                    100.0
                    * summary["total_http_failed"]
                    / summary["total_http_requests"],
                    4,
                )
                if summary["total_http_requests"]
                else 0.0
            )
            win_eps = round(window.events_accepted / max(0.001, window_duration_s), 2)
            row = {
                "timestamp_utc": utc_now_iso(),
                "elapsed_s": round(elapsed_s, 1),
                "phase": phase,
                "api_rss_mib": api_rss,
                "api_vms_mib": api_vms,
                "api_cpu_pct": api_cpu,
                "sys_mem_used_pct": round(vm.percent, 1),
                "sys_mem_available_mib": round(vm.available / MIB, 1),
                "target_eps": target_eps,
                "window_events_accepted": window.events_accepted,
                "window_accepted_eps": win_eps,
                "total_events_accepted": summary["total_events_accepted"],
                "total_http_requests": summary["total_http_requests"],
                "window_http_requests": window.http_requests,
                "total_http_failed": summary["total_http_failed"],
                "window_http_failed": window.http_failed,
                "http_429_count": summary["http_429_count"],
                "http_503_count": summary["http_503_count"],
                "error_rate_pct": err_rate,
                "pending_queue_depth": sq["pending_queue_depth"],
                "persisted_logs": sq["persisted_logs"],
                "db_size_mib": sq["db_size_mib"],
                "wal_size_mib": sq["wal_size_mib"],
                "disk_free_gib": disk_free_gib,
                "p50_ms": percentile(window.all_ms, 50),
                "p95_ms": percentile(window.all_ms, 95),
                "p99_ms": percentile(window.all_ms, 99),
                "ingest_p50_ms": percentile(window.ingest_ms, 50),
                "ingest_p95_ms": percentile(window.ingest_ms, 95),
                "ingest_p99_ms": percentile(window.ingest_ms, 99),
                "read_p95_ms": percentile(window.read_ms, 95),
                "search_p95_ms": percentile(window.search_ms, 95),
                "overview_ms": last_heavy_overview_ms,
                "report_preview_ms": last_heavy_report_ms,
                "ml_anomalies_count": ml_anoms,
                "ml_scored_windows": ml_scored,
            }
            writer.writerow(row)
            csv_file.flush()
            summary["timeseries_rows"] += 1
            if phase in ("baseline", "load", "final_load") and api_rss > 0:
                summary["rss_samples"].append((round(elapsed_s, 1), api_rss))
                summary["cpu_samples"].append(api_cpu)
            print(
                f"[sample] t={row['elapsed_s']}s phase={phase} rss={api_rss:.2f}MiB "
                f"cpu={api_cpu:.1f}% eps={win_eps:.1f} accepted={summary['total_events_accepted']} "
                f"req={summary['total_http_requests']} fail={summary['total_http_failed']} "
                f"pending={sq['pending_queue_depth']} db={sq['db_size_mib']:.1f}MiB "
                f"p50={row['p50_ms']} p95={row['p95_ms']} p99={row['p99_ms']}ms",
                flush=True,
            )
            window.reset()
            return row

        first_batch_replay: list[dict[str, Any]] | None = None
        replay_lock = asyncio.Lock()

        async def producer_worker(producer_id: int) -> None:
            nonlocal first_batch_replay
            rng = random.Random(42 + producer_id)
            seq = 0
            # Spread producers evenly within each 1-second tick to smooth SQLite pending queue.
            offset_s = producer_id / batches_per_sec
            start_mono = load_start_mono
            tick = 0
            while tick < duration_s and not stop_event.is_set():
                if api_proc.poll() is not None:
                    summary["api_crashed"] = True
                    summary["failures"].append(
                        f"API subprocess exited unexpectedly during load (rc={api_proc.returncode})"
                    )
                    stop_event.set()
                    return
                due = start_mono + tick + offset_s
                wait_s = due - time.monotonic()
                if wait_s > 0:
                    try:
                        await asyncio.wait_for(stop_event.wait(), timeout=wait_s)
                        return
                    except TimeoutError:
                        pass
                payload = make_load_batch(run_tag, producer_id, seq, batch_size, rng)
                if first_batch_replay is None:
                    async with replay_lock:
                        if first_batch_replay is None:
                            first_batch_replay = payload
                seq += batch_size
                resp = await tracked_request(
                    "POST",
                    "/api/v1/logs/bulk",
                    "ingest",
                    headers=load_headers,
                    json=payload,
                )
                if resp is not None and 200 <= resp.status_code < 300:
                    try:
                        inserted = int(resp.json().get("inserted", 0))
                        summary["total_events_accepted"] += inserted
                        window.events_accepted += inserted
                    except Exception:
                        pass
                elif resp is not None and resp.status_code in (429, 503):
                    await asyncio.sleep(0.5)
                tick += 1

        async def reader_worker() -> None:
            read_interval = cfg["read_interval_seconds"]
            search_interval = cfg["search_interval_seconds"]
            heavy_interval = cfg["heavy_read_interval_seconds"]
            next_read = load_start_mono + read_interval
            next_search = load_start_mono + search_interval
            first_heavy_delay = (
                min(heavy_interval, max(30, duration_s // 2))
                if duration_s <= 300
                else heavy_interval
            )
            next_heavy = load_start_mono + first_heavy_delay
            end_mono = load_start_mono + duration_s
            while time.monotonic() < end_mono and not stop_event.is_set():
                now = time.monotonic()
                if now >= next_heavy:
                    await tracked_request(
                        "GET",
                        f"/api/v1/analytics/overview?application_id={load_app_id}&days=1",
                        "overview",
                        timeout=120.0,
                    )
                    await tracked_request(
                        "GET",
                        f"/api/v1/reports/preview?application_id={load_app_id}&period=daily",
                        "report",
                        timeout=120.0,
                    )
                    next_heavy = time.monotonic() + heavy_interval
                    next_read = time.monotonic() + read_interval
                elif now >= next_search:
                    await tracked_request(
                        "GET",
                        f"/api/v1/logs/search?application_id={load_app_id}&q=timeout&minutes=5&limit=20",
                        "search",
                        timeout=60.0,
                    )
                    next_search = time.monotonic() + search_interval
                elif now >= next_read:
                    await tracked_request("GET", "/health/ready", "read")
                    await tracked_request(
                        "GET",
                        f"/api/v1/logs?application_id={load_app_id}&limit=20",
                        "read",
                    )
                    next_read = time.monotonic() + read_interval
                await asyncio.sleep(1.0)

        async def sampler_worker() -> float | None:
            last_sample_mono = load_start_mono
            next_sample_mono = load_start_mono + sample_interval_s
            end_mono = load_start_mono + duration_s
            while next_sample_mono < end_mono and not stop_event.is_set():
                wait_s = max(0.0, next_sample_mono - time.monotonic())
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=wait_s)
                    return
                except TimeoutError:
                    pass
                now = time.monotonic()
                await emit_sample("load", now - load_start_mono, now - last_sample_mono)
                last_sample_mono = now
                next_sample_mono += sample_interval_s
            # Wait for load end, then emit final load window sample.
            wait_end = end_mono - time.monotonic()
            if wait_end > 0 and not stop_event.is_set():
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=wait_end)
                except TimeoutError:
                    pass
            return last_sample_mono

        try:
            # Baseline sample right before timed load.
            await emit_sample("baseline", 0.0, 1.0)

            print(
                f"[load] Starting {duration_s}s soak at {target_eps} events/sec "
                f"({batches_per_sec} batches/sec x {batch_size} events)...",
                flush=True,
            )
            load_start_mono = time.monotonic()
            tasks = [
                asyncio.create_task(producer_worker(p)) for p in range(batches_per_sec)
            ]
            tasks.append(asyncio.create_task(reader_worker()))
            tasks.append(asyncio.create_task(sampler_worker()))
            # Wait for in-flight requests before capturing final counts.
            last_sample = (await asyncio.gather(*tasks))[-1] or load_start_mono
            now = time.monotonic()
            summary["elapsed_load_s"] = now - load_start_mono
            await emit_sample("final_load", now - load_start_mono, now - last_sample)

            # 3) Post-load drain, replay dedup test, and reconciliation (if API still alive).
            if api_proc.poll() is None and not stop_event.is_set():
                pending_after_drain = await asyncio.to_thread(
                    wait_pending_drain, db_path, 45.0
                )
                summary["reconciliation"]["pending_after_drain"] = pending_after_drain

                if first_batch_replay is not None:
                    replay_resp = await http.post(
                        "/api/v1/logs/bulk",
                        headers=load_headers,
                        json=first_batch_replay,
                    )
                    summary["reconciliation"]["replay_expected"] = len(
                        first_batch_replay
                    )
                    summary["reconciliation"]["replay_http_status"] = (
                        replay_resp.status_code
                    )
                    if replay_resp.status_code == 200:
                        rj = replay_resp.json()
                        summary["reconciliation"]["replay_inserted"] = rj.get(
                            "inserted"
                        )
                        summary["reconciliation"]["replay_duplicates"] = rj.get(
                            "duplicates"
                        )

                # Reconcile totals against analytics & reports APIs.
                ov_t0 = time.perf_counter()
                ov_resp = await http.get(
                    f"/api/v1/analytics/overview?application_id={load_app_id}&days=2",
                    timeout=120.0,
                )
                ov_ms = round((time.perf_counter() - ov_t0) * 1000.0, 2)
                rp_t0 = time.perf_counter()
                rp_resp = await http.get(
                    f"/api/v1/reports/preview?application_id={load_app_id}&period=weekly",
                    timeout=120.0,
                )
                rp_ms = round((time.perf_counter() - rp_t0) * 1000.0, 2)
                summary["reconciliation"]["analytics_status"] = ov_resp.status_code
                summary["reconciliation"]["report_status"] = rp_resp.status_code
                if ov_resp.status_code == 200:
                    ov = ov_resp.json()
                    summary["reconciliation"]["analytics_total"] = ov.get("total")
                    summary["reconciliation"]["analytics_errors"] = ov.get("errors")
                    summary["reconciliation"]["analytics_ms"] = ov_ms

                if rp_resp.status_code == 200:
                    rp = rp_resp.json()["logs"]
                    summary["reconciliation"]["report_total"] = rp.get("total")
                    summary["reconciliation"]["report_errors"] = rp.get("errors")
                    summary["reconciliation"]["report_ms"] = rp_ms

                # 4) Post-soak live ML anomaly detection probe.
                if ml_probe_enabled and ml_app_id and ml_headers:
                    try:
                        # Inject a fresh completed outage minute 2 minutes ago.
                        probe_min = datetime.now(UTC).replace(
                            second=0, microsecond=0
                        ) - timedelta(minutes=2)
                        fresh_events = make_fresh_anomaly_events(
                            probe_min, ml_seed, run_tag
                        )
                        inj_resp = await http.post(
                            "/api/v1/logs/bulk", headers=ml_headers, json=fresh_events
                        )
                        inj_resp.raise_for_status()
                        await asyncio.to_thread(wait_pending_drain, db_path, 30.0)
                        anoms_after: list[dict[str, Any]] = []
                        st_after: dict[str, Any] = {}
                        deadline = time.monotonic() + 45.0
                        while time.monotonic() < deadline:
                            st_r = await http.get(
                                f"/api/v1/ml/status?application_id={ml_app_id}"
                            )
                            an_r = await http.get(
                                f"/api/v1/anomalies?application_id={ml_app_id}"
                            )
                            st_r.raise_for_status()
                            an_r.raise_for_status()
                            st_after = st_r.json()
                            anoms_after = an_r.json()
                            if len(anoms_after) > ml_initial_anomalies:
                                break
                            await asyncio.sleep(2.0)
                        post_ok = (
                            st_after.get("state") == "trained"
                            and len(anoms_after) > ml_initial_anomalies
                        )
                        summary["ml_probe"]["state_post"] = st_after.get("state")
                        summary["ml_probe"]["scored_post"] = (
                            st_after.get("model") or {}
                        ).get("scored")
                        summary["ml_probe"]["anomalies_post"] = len(anoms_after)
                        summary["ml_probe"]["post_check_passed"] = post_ok
                        summary["ml_probe"]["passed"] = bool(
                            summary["ml_probe"].get("pre_check_passed") and post_ok
                        )
                        print(
                            f"[ml] Post-soak probe: state={st_after.get('state')} "
                            f"anomalies={ml_initial_anomalies} -> {len(anoms_after)} "
                            f"passed={post_ok}",
                            flush=True,
                        )
                        if not post_ok:
                            summary["failures"].append(
                                f"ML post-soak probe failed: anomalies {ml_initial_anomalies} -> {len(anoms_after)}, "
                                f"state={st_after.get('state')}"
                            )
                    except Exception as exc:
                        summary["ml_probe"]["post_check_passed"] = False
                        summary["ml_probe"]["passed"] = False
                        summary["ml_probe"]["post_error"] = (
                            f"{type(exc).__name__}: {exc}"
                        )
                        summary["failures"].append(
                            f"ML post-soak probe exception: {type(exc).__name__}: {exc}"
                        )

                await emit_sample("cooldown", time.monotonic() - load_start_mono, 1.0)
        finally:
            csv_file.close()

    summary["ended_at"] = utc_now_iso()
    summary["load_app_id"] = load_app_id
    summary["ingest_overall_p50_ms"] = percentile(all_ingest_latencies, 50)
    summary["ingest_overall_p95_ms"] = percentile(all_ingest_latencies, 95)
    summary["ingest_overall_p99_ms"] = percentile(all_ingest_latencies, 99)
    summary["ingest_overall_samples"] = len(all_ingest_latencies)
    return summary


def post_shutdown_sqlite_check(
    db_path: Path, load_app_id: int | None, expected_inserted: int
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "db_exists": db_path.is_file(),
        "quick_check": None,
        "foreign_keys_ok": None,
        "persisted_load_logs": None,
        "distinct_load_event_ids": None,
        "pending_logs": None,
        "db_size_mib": 0.0,
        "wal_size_mib": 0.0,
    }
    if not db_path.is_file():
        return out
    out["db_size_mib"] = round(db_path.stat().st_size / MIB, 2)
    wal_path = db_path.with_name(db_path.name + "-wal")
    if wal_path.is_file():
        out["wal_size_mib"] = round(wal_path.stat().st_size / MIB, 2)
    with closing(sqlite3.connect(db_path, timeout=30.0)) as conn:
        if load_app_id is not None:
            cnt, distinct = conn.execute(
                "SELECT count(*), count(distinct event_id) FROM logs WHERE application_id = ?",
                (load_app_id,),
            ).fetchone()
            out["persisted_load_logs"] = cnt
            out["distinct_load_event_ids"] = distinct
            out["count_matches_accepted"] = (
                cnt == expected_inserted and distinct == expected_inserted
            )
        out["pending_logs"] = conn.execute(
            "SELECT count(*) FROM pending_logs"
        ).fetchone()[0]
        qc = conn.execute("PRAGMA quick_check").fetchall()
        out["quick_check"] = qc[0][0] if len(qc) == 1 else str(qc)
        fk = conn.execute("PRAGMA foreign_key_check").fetchone()
        out["foreign_keys_ok"] = fk is None
    return out


def evaluate_pass_fail(summary: dict[str, Any], cfg: dict[str, Any]) -> None:
    rss_pts: list[tuple[float, float]] = summary["rss_samples"]
    if rss_pts:
        values = [p[1] for p in rss_pts]
        summary["rss_initial_mib"] = values[0]
        summary["rss_peak_mib"] = max(values)
        summary["rss_final_mib"] = values[-1]
        summary["rss_delta_mib"] = round(values[-1] - values[0], 2)
        summary["rss_peak_growth_mib"] = round(max(values) - values[0], 2)
        summary["rss_slope_mib_per_hour"] = linear_slope_per_hour(rss_pts)
    else:
        summary["rss_initial_mib"] = None
        summary["rss_peak_mib"] = None
        summary["rss_final_mib"] = None
        summary["rss_delta_mib"] = None
        summary["rss_peak_growth_mib"] = None
        summary["rss_slope_mib_per_hour"] = None

    total_req = summary["total_http_requests"]
    total_fail = summary["total_http_failed"]
    err_ratio = (total_fail / total_req) if total_req else 1.0
    summary["http_error_rate"] = round(err_ratio, 6)
    summary["http_error_rate_pct"] = round(err_ratio * 100.0, 4)

    if total_req == 0:
        summary["failures"].append("No HTTP requests executed.")
    if err_ratio > cfg["max_http_error_rate"]:
        summary["failures"].append(
            f"HTTP error rate {err_ratio * 100:.4f}% exceeded threshold {cfg['max_http_error_rate'] * 100:.3f}%"
        )
    if summary["total_events_accepted"] < 0.95 * summary["total_events_expected"]:
        summary["failures"].append(
            f"Accepted {summary['total_events_accepted']} events < 95% of expected {summary['total_events_expected']}"
        )
    if summary["rss_peak_mib"] is not None:
        if summary["rss_peak_mib"] > cfg["max_absolute_rss_mib"]:
            summary["failures"].append(
                f"Peak API RSS {summary['rss_peak_mib']} MiB exceeded absolute cap {cfg['max_absolute_rss_mib']} MiB"
            )
        if summary["rss_peak_growth_mib"] > cfg["max_rss_growth_mib"]:
            summary["failures"].append(
                f"RSS growth {summary['rss_peak_growth_mib']} MiB exceeded cap {cfg['max_rss_growth_mib']} MiB"
            )
        if cfg["duration_seconds"] >= 1800 and len(rss_pts) >= 6:
            mid = len(rss_pts) // 2
            first_half = statistics.fmean(p[1] for p in rss_pts[:mid])
            second_half = statistics.fmean(p[1] for p in rss_pts[mid:])
            slope = summary["rss_slope_mib_per_hour"] or 0.0
            summary["rss_first_half_mean_mib"] = round(first_half, 2)
            summary["rss_second_half_mean_mib"] = round(second_half, 2)
            if (
                slope > cfg["max_rss_slope_mib_per_hour"]
                and (second_half - first_half) > 64.0
            ):
                summary["failures"].append(
                    f"Sustained RSS drift detected: slope={slope} MiB/hr, "
                    f"second_half ({second_half:.1f}) - first_half ({first_half:.1f}) > 64 MiB"
                )
    sq = summary.get("post_shutdown_sqlite", {})
    if sq.get("quick_check") != "ok":
        summary["failures"].append(
            f"SQLite quick_check failed: {sq.get('quick_check')}"
        )
    if sq.get("foreign_keys_ok") is not True:
        summary["failures"].append("SQLite foreign_key_check failed")
    if sq.get("pending_logs") != 0:
        summary["failures"].append(
            f"Non-zero pending_logs after shutdown: {sq.get('pending_logs')}"
        )
    if sq.get("count_matches_accepted") is not True:
        summary["failures"].append(
            f"SQLite row count mismatch: persisted={sq.get('persisted_load_logs')}, "
            f"distinct={sq.get('distinct_load_event_ids')}, accepted={summary['total_events_accepted']}"
        )
    rec = summary.get("reconciliation", {})
    if summary.get("api_exit_code") != 0:
        summary["failures"].append(
            f"API shutdown failed: {summary.get('api_exit_code')}"
        )
    if len(rss_pts) < 2:
        summary["failures"].append("Insufficient API memory samples")
    if cfg["ml_probe_enabled"] and not all(
        summary.get("ml_probe", {}).get(key) is True
        for key in ("pre_check_passed", "post_check_passed")
    ):
        summary.setdefault("ml_probe", {})["passed"] = False
        summary["failures"].append("ML verification incomplete or failed")
    if not rec:
        summary["failures"].append("No reconciliation evidence collected")
        summary["passed"] = False
        return
    for field in ("replay_http_status", "analytics_status", "report_status"):
        if rec.get(field) != 200:
            summary["failures"].append(f"{field}: expected 200, got {rec.get(field)}")
    expected = rec.get("replay_expected")
    if (
        type(expected) is not int
        or expected <= 0
        or type(rec.get("replay_duplicates")) is not int
        or rec["replay_duplicates"] != expected
    ):
        summary["failures"].append(
            "Replay duplicate count does not match submitted batch"
        )
    if rec.get("pending_after_drain") != 0:
        summary["failures"].append("Pending queue did not drain before reconciliation")
    if type(rec.get("replay_inserted")) is not int or rec["replay_inserted"] != 0:
        summary["failures"].append(
            f"Duplicate replay inserted {rec.get('replay_inserted')} rows"
        )
    if rec.get("analytics_total") != summary["total_events_accepted"]:
        summary["failures"].append(
            f"Analytics total mismatch: {rec.get('analytics_total')} vs accepted {summary['total_events_accepted']}"
        )
    if rec.get("report_total") != summary["total_events_accepted"]:
        summary["failures"].append(
            f"Report total mismatch: {rec.get('report_total')} vs accepted {summary['total_events_accepted']}"
        )
    if type(rec.get("analytics_errors")) is not int or rec.get(
        "analytics_errors"
    ) != rec.get("report_errors"):
        summary["failures"].append("Missing or inconsistent error totals")
    summary["passed"] = len(summary["failures"]) == 0


def release_gaps(summary, cfg):
    """Evaluate sustained mixed-load evidence separately from a diagnostic pass."""
    gaps = []
    if not summary["passed"]:
        gaps.append("Diagnostic checks failed")
    duration = cfg["duration_seconds"]
    elapsed = summary.get("elapsed_load_s", 0)
    if duration < 3600 or elapsed < duration:
        gaps.append("Require at least one hour and the full configured duration")
    if (
        cfg["target_eps"] < 100
        or summary["total_events_accepted"] != duration * cfg["target_eps"]
    ):
        gaps.append("Require the entire target at 100 events/s or higher")
    if elapsed > duration * 1.01:
        gaps.append("Workload overran its scheduled duration by more than 1%")
    if summary["total_http_failed"]:
        gaps.append("Require zero failed timed requests")
    if not cfg["ml_probe_enabled"] or not all(
        summary.get("ml_probe", {}).get(key) is True
        for key in ("pre_check_passed", "post_check_passed")
    ):
        gaps.append("Require successful ML probes before and after load")
    missing = [
        kind
        for kind in ("ingest", "read", "search", "overview", "report")
        if not summary.get("successful_requests", {}).get(kind)
    ]
    if missing:
        gaps.append("Missing successful timed requests for " + ", ".join(missing))
    times = [t for t, _ in summary["rss_samples"]]
    if (
        len(times) < 6
        or times[0] != 0
        or abs(times[-1] - elapsed) > 0.2
        or any(not 0 < b - a <= 90 for a, b in zip(times, times[1:]))
    ):
        gaps.append(
            "Require baseline through final memory samples with no gaps over 90 seconds"
        )
    return gaps


def finalize_verdict(summary, cfg):
    summary["release_gaps"] = release_gaps(summary, cfg)
    summary["release_verdict"] = "INCOMPLETE" if summary["release_gaps"] else "PASS"
    summary["accepted"] = summary["passed"] and not (
        cfg["require_release"] and summary["release_gaps"]
    )


def render_report(
    summary: dict[str, Any],
    cfg: dict[str, Any],
    versions: dict[str, str],
    api_log_path: Path,
) -> str:
    verdict = "PASS" if summary["accepted"] else "FAIL"
    ml = summary.get("ml_probe", {})
    rec = summary.get("reconciliation", {})
    sq = summary.get("post_shutdown_sqlite", {})
    cpu_avg = (
        round(statistics.fmean(summary["cpu_samples"]), 2)
        if summary["cpu_samples"]
        else None
    )
    cpu_peak = max(summary["cpu_samples"]) if summary["cpu_samples"] else None

    lines = [
        f"# LogMindAI Endurance Test Report — {verdict}",
        "",
        f"- **Verdict**: **{verdict}**",
        f"- **Mode**: {'sustained load required' if cfg['require_release'] else 'diagnostic'}",
        f"- **Sustained-load evidence**: **{summary['release_verdict']}**",
        *(f"  - {reason}" for reason in summary["release_gaps"]),
        f"- **Measured load time**: {summary.get('elapsed_load_s', 0):.2f} seconds",
        f"- **Successful timed requests by type**: {summary.get('successful_requests', {})}",
        f"- **Run tag**: `{summary.get('run_tag')}`",
        f"- **Started (UTC)**: `{summary.get('started_at')}`",
        f"- **Ended (UTC)**: `{summary.get('ended_at')}`",
        "- **Profile**: `low_memory` (`LOGMIND_PENDING_LOG_LIMIT=500`, `LOGMIND_LOG_BATCH_SIZE=50`, `LOGMIND_SQLITE_CACHE_KIB=1024`, `LOGMIND_MODEL_CACHE_ENTRIES=2`, `LOGMIND_ML_TRAINING_ENABLED=false`)",
        f"- **Target load**: `{cfg['target_eps']}` events/sec for `{cfg['duration_seconds']}` s (`{cfg['duration_seconds'] / 3600:.2f}` h), batch size `{cfg['batch_size']}`, `{cfg['sample_interval_seconds']}` s sampling interval",
        f"- **Host**: `{os.cpu_count()}` CPU cores, `{round(psutil.virtual_memory().total / GIB, 2)}` GiB RAM",
        "",
        "## Summary Metrics",
        "",
        "| Metric | Value |",
        "|---|---:|",
        f"| API exit code | {summary.get('api_exit_code')} |",
        f"| Expected events | {summary['total_events_expected']:,} |",
        f"| Accepted events | {summary['total_events_accepted']:,} |",
        f"| Total HTTP requests | {summary['total_http_requests']:,} |",
        f"| Failed HTTP requests | {summary['total_http_failed']:,} ({summary.get('http_error_rate_pct', 0):.4f}%) |",
        f"| HTTP 429 / 503 counts | {summary['http_429_count']} / {summary['http_503_count']} |",
        f"| API RSS initial / peak / final (MiB) | {summary.get('rss_initial_mib')} / {summary.get('rss_peak_mib')} / {summary.get('rss_final_mib')} |",
        f"| API RSS delta / peak growth (MiB) | {summary.get('rss_delta_mib')} / {summary.get('rss_peak_growth_mib')} |",
        f"| API RSS drift slope (MiB/hr) | {summary.get('rss_slope_mib_per_hour')} |",
        f"| API CPU avg / peak (%) | {cpu_avg} / {cpu_peak} |",
        f"| Ingest latency p50 / p95 / p99 (ms) | {summary.get('ingest_overall_p50_ms')} / {summary.get('ingest_overall_p95_ms')} / {summary.get('ingest_overall_p99_ms')} |",
        f"| Final SQLite DB / WAL (MiB) | {sq.get('db_size_mib')} / {sq.get('wal_size_mib')} |",
        f"| Timeseries rows written | {summary.get('timeseries_rows')} |",
        "",
        "## Integrity & Reconciliation",
        "",
        "| Check | Result |",
        "|---|---|",
        f"| Pending queue after drain | `{rec.get('pending_after_drain')}` |",
        f"| Replay duplicate test (`inserted` / `duplicates`) | `{rec.get('replay_inserted')}` / `{rec.get('replay_duplicates')}` |",
        f"| Analytics overview total / errors (`ms`) | `{rec.get('analytics_total')}` / `{rec.get('analytics_errors')}` (`{rec.get('analytics_ms')}` ms) |",
        f"| Report preview total / errors (`ms`) | `{rec.get('report_total')}` / `{rec.get('report_errors')}` (`{rec.get('report_ms')}` ms) |",
        f"| SQLite persisted / distinct load rows | `{sq.get('persisted_load_logs')}` / `{sq.get('distinct_load_event_ids')}` |",
        f"| SQLite pending_logs after shutdown | `{sq.get('pending_logs')}` |",
        f"| SQLite `PRAGMA quick_check` | `{sq.get('quick_check')}` |",
        f"| SQLite `PRAGMA foreign_key_check` clean | `{sq.get('foreign_keys_ok')}` |",
        "",
        "## ML Anomaly Detection Probe",
        "",
    ]
    if ml.get("enabled"):
        lines.extend(
            [
                f"- **Passed**: `{ml.get('passed')}`",
                f"- **Pre-soak**: state=`{ml.get('state_pre')}`, scored=`{ml.get('scored_pre')}`, anomalies=`{ml.get('anomalies_pre')}`, median_infer=`{ml.get('median_infer_ms')}` ms, p95_infer=`{ml.get('p95_infer_ms')}` ms, max_export_error=`{ml.get('max_export_error')}`",
                f"- **Post-soak**: state=`{ml.get('state_post')}`, scored=`{ml.get('scored_post')}`, anomalies=`{ml.get('anomalies_post')}`, passed=`{ml.get('post_check_passed')}`",
            ]
        )
        if ml.get("error"):
            lines.append(f"- **Pre-soak error**: `{ml['error']}`")
        if ml.get("post_error"):
            lines.append(f"- **Post-soak error**: `{ml['post_error']}`")
    else:
        lines.append("- Disabled (`ML_PROBE_ENABLED=0`).")

    lines.extend(["", "## Pass/Fail Thresholds & Findings", ""])
    lines.append(
        f"- Thresholds: HTTP error rate <= `{cfg['max_http_error_rate'] * 100:.3f}%`, "
        f"RSS growth <= `{cfg['max_rss_growth_mib']} MiB`, "
        f"absolute RSS <= `{cfg['max_absolute_rss_mib']} MiB`, "
        f"drift slope <= `{cfg['max_rss_slope_mib_per_hour']} MiB/hr` (runs >= 30 min)."
    )
    if summary["failures"]:
        lines.append("")
        lines.append("### Failures")
        for msg in summary["failures"]:
            lines.append(f"- {msg}")
    else:
        lines.append("- All enabled checks passed.")

    if summary["error_status_counts"]:
        lines.extend(
            [
                "",
                "## HTTP Failure Breakdown",
                "",
                "```json",
                json.dumps(summary["error_status_counts"], indent=2),
                "```",
            ]
        )

    lines.extend(
        [
            "",
            "## Environment Versions",
            "",
            "```json",
            json.dumps(versions, indent=2),
            "```",
            "",
            "## API Log Tail",
            "",
            "```text",
            read_log_tail(api_log_path, 30),
            "```",
            "",
            "## Output Files",
            "",
            "- `endurance_timeseries.csv`",
            "- `ENDURANCE_TEST_REPORT.md`",
            "",
        ]
    )
    return "\n".join(lines)


def parse_args() -> dict[str, Any]:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset-dir", default=os.getenv("DATASET_DIR"))
    parser.add_argument(
        "--output-dir",
        default=os.getenv(
            "OUTPUT_DIR", "/kaggle/working" if Path("/kaggle/working").is_dir() else "."
        ),
    )
    parser.add_argument("--work-dir", default=os.getenv("WORK_DIR", "/tmp"))
    parser.add_argument("--rate", type=int, default=env_int("TARGET_EPS", 200))
    parser.add_argument(
        "--duration", type=int, default=env_int("DURATION_SECONDS", 14400)
    )
    parser.add_argument("--batch-size", type=int, default=env_int("BATCH_SIZE", 100))
    parser.add_argument(
        "--sample-interval", type=int, default=env_int("SAMPLE_INTERVAL_SECONDS", 60)
    )
    parser.add_argument(
        "--read-interval", type=int, default=env_int("READ_INTERVAL_SECONDS", 5)
    )
    parser.add_argument(
        "--search-interval", type=int, default=env_int("SEARCH_INTERVAL_SECONDS", 60)
    )
    parser.add_argument(
        "--heavy-read-interval",
        type=int,
        default=env_int("HEAVY_READ_INTERVAL_SECONDS", 600),
    )
    parser.add_argument("--no-ml-probe", action="store_true")
    parser.add_argument("--skip-pip", action="store_true")
    parser.add_argument(
        "--preflight-only",
        action="store_true",
        help="Check source, memory and local port without staging or starting the API",
    )
    parser.add_argument(
        "--require-release",
        action="store_true",
        help="Require sustained-load evidence for a zero exit status",
    )
    args = parser.parse_args()
    if args.duration < 1 or args.rate < 1 or not 1 <= args.batch_size <= 100:
        parser.error("Use a positive duration and rate, and batch size 1 to 100")
    if args.rate % args.batch_size or args.rate > 8 * args.batch_size:
        parser.error("Choose a rate of 1 to 8 whole batches per second")
    ml_enabled = not args.no_ml_probe and env_bool("ML_PROBE_ENABLED", True)
    if args.require_release and (
        args.rate < 100
        or args.duration < 3600
        or not ml_enabled
        or args.sample_interval > 60
        or max(args.read_interval, args.search_interval, args.heavy_read_interval)
        >= args.duration
    ):
        parser.error(
            "Release checks need >=3600s, >=100 events/s, ML, samples every <=60s and mixed reads during load"
        )
    return {
        "preflight_only": args.preflight_only,
        "require_release": args.require_release,
        "dataset_dir": args.dataset_dir,
        "output_dir": Path(args.output_dir).resolve(),
        "work_dir": Path(args.work_dir).resolve(),
        "target_eps": args.rate,
        "duration_seconds": args.duration,
        "batch_size": args.batch_size,
        "sample_interval_seconds": max(5, args.sample_interval),
        "read_interval_seconds": max(1, args.read_interval),
        "search_interval_seconds": max(10, args.search_interval),
        "heavy_read_interval_seconds": max(30, args.heavy_read_interval),
        "ml_probe_enabled": ml_enabled,
        "skip_pip": args.skip_pip or env_bool("SKIP_PIP", False),
        "max_http_error_rate": env_float("MAX_HTTP_ERROR_RATE", 0.001),
        "max_rss_growth_mib": env_float("MAX_RSS_GROWTH_MIB", 256.0),
        "max_rss_slope_mib_per_hour": env_float("MAX_RSS_SLOPE_MIB_PER_HOUR", 40.0),
        "max_absolute_rss_mib": env_float("MAX_ABSOLUTE_RSS_MIB", 1024.0),
    }


def check_memory(available_bytes):
    available = available_bytes / MIB
    print(
        f"[preflight] Available memory {available:.1f} MiB, floor {MEMORY_FLOOR_MIB} MiB"
    )
    if available < MEMORY_FLOOR_MIB:
        raise SystemExit(
            "Insufficient free memory. Retry on a host with more headroom."
        )


def check_port(port=API_PORT):
    with socket.socket() as probe:
        # Match asyncio's POSIX server behavior after a clean shutdown.
        # Windows SO_REUSEADDR can allow competing listeners, so leave it off.
        if os.name == "posix":
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind((API_HOST, port))
            probe.listen(1)
        except OSError as exc:
            raise SystemExit(f"Cannot use {API_HOST}:{port}: {exc}") from exc


def main() -> None:
    global psutil
    cfg = parse_args()
    dataset_dir = find_dataset_dir(cfg["dataset_dir"])
    check_port()
    if importlib.util.find_spec("psutil") is not None:
        import psutil

        check_memory(psutil.virtual_memory().available)
    elif cfg["skip_pip"] or cfg["preflight_only"]:
        raise SystemExit("Preflight requires psutil in this Python environment.")
    if cfg["preflight_only"]:
        print(
            f"[preflight] Source and port ready. Planned events: {cfg['target_eps'] * cfg['duration_seconds']:,}"
        )
        return
    cfg["output_dir"].mkdir(parents=True, exist_ok=True)
    cfg["work_dir"].mkdir(parents=True, exist_ok=True)
    cfg["work_dir"] = Path(tempfile.mkdtemp(prefix="logmind-", dir=cfg["work_dir"]))
    app_dir = cfg["work_dir"] / "logmind_app"
    data_dir = cfg["work_dir"] / "logmind_data"
    api_log_path = cfg["work_dir"] / "api.log"
    db_path = data_dir / "logmind.sqlite3"
    csv_path = cfg["output_dir"] / "endurance_timeseries.csv"
    report_path = cfg["output_dir"] / "ENDURANCE_TEST_REPORT.md"

    print(
        f"[config] rate={cfg['target_eps']} eps, duration={cfg['duration_seconds']}s, "
        f"batch={cfg['batch_size']}, sample_interval={cfg['sample_interval_seconds']}s, "
        f"ml_probe={cfg['ml_probe_enabled']}, output={cfg['output_dir']}",
        flush=True,
    )

    copy_project_to_tmp(dataset_dir, app_dir, data_dir)

    free_tmp_gib = round(shutil.disk_usage(cfg["work_dir"]).free / GIB, 2)
    free_out_gib = round(shutil.disk_usage(cfg["output_dir"]).free / GIB, 2)
    print(
        f"[disk] free {cfg['work_dir']}={free_tmp_gib} GiB, {cfg['output_dir']}={free_out_gib} GiB",
        flush=True,
    )

    versions: dict[str, str] = {}
    if not cfg["skip_pip"]:
        versions = install_dependencies(cfg["ml_probe_enabled"])

    # Import psutil after optional pip install step.
    import psutil  # type: ignore[no-redef]

    check_memory(psutil.virtual_memory().available)

    backend_dir = app_dir / "backend"
    backend_env = build_backend_env(data_dir)
    run_migrations(backend_dir, backend_env)

    api_proc: subprocess.Popen[bytes] | None = None
    log_handle: Any = None
    summary: dict[str, Any] = {
        "run_tag": "startup-failure",
        "started_at": utc_now_iso(),
        "ended_at": None,
        "total_events_expected": cfg["target_eps"] * cfg["duration_seconds"],
        "total_events_accepted": 0,
        "total_http_requests": 0,
        "total_http_failed": 0,
        "http_429_count": 0,
        "http_503_count": 0,
        "error_status_counts": {},
        "rss_samples": [],
        "cpu_samples": [],
        "timeseries_rows": 0,
        "ml_probe": {"enabled": cfg["ml_probe_enabled"], "passed": False},
        "reconciliation": {},
        "failures": [],
        "passed": False,
    }
    try:
        api_proc, log_handle = start_api_subprocess(
            backend_dir, backend_env, api_log_path
        )
        wait_for_ready(api_proc, api_log_path, timeout_s=60.0)
        summary = asyncio.run(
            run_endurance(cfg, api_proc, backend_dir, db_path, csv_path)
        )
    except BaseException as exc:
        summary["ended_at"] = utc_now_iso()
        summary["failures"].append(
            f"Unhandled runner error: {type(exc).__name__}: {exc}"
        )
        print(f"[error] {type(exc).__name__}: {exc}", flush=True)
    finally:
        rc = stop_api_subprocess(api_proc, log_handle)
        summary["api_exit_code"] = rc
        try:
            summary["post_shutdown_sqlite"] = post_shutdown_sqlite_check(
                db_path,
                summary.get("load_app_id"),
                summary.get("total_events_accepted", 0),
            )
        except Exception as exc:
            summary["post_shutdown_sqlite"] = {
                "quick_check": f"error: {type(exc).__name__}: {exc}"
            }
        evaluate_pass_fail(summary, cfg)
        finalize_verdict(summary, cfg)
        report_md = render_report(summary, cfg, versions, api_log_path)
        report_path.write_text(report_md, encoding="utf-8")
        print(f"\n[output] Wrote {csv_path}", flush=True)
        print(f"[output] Wrote {report_path}", flush=True)

    verdict = "PASS" if summary["accepted"] else "FAIL"
    print(
        f"\n=== FINAL SUMMARY: {verdict} ===\n"
        f"Accepted events: {summary['total_events_accepted']:,} / {summary['total_events_expected']:,}\n"
        f"HTTP requests:   {summary['total_http_requests']:,} (failed={summary['total_http_failed']:,}, "
        f"error_rate={summary.get('http_error_rate_pct', 0):.4f}%)\n"
        f"API RSS (MiB):   initial={summary.get('rss_initial_mib')} peak={summary.get('rss_peak_mib')} "
        f"final={summary.get('rss_final_mib')} slope={summary.get('rss_slope_mib_per_hour')} MiB/hr\n"
        f"Ingest latency:  p50={summary.get('ingest_overall_p50_ms')}ms "
        f"p95={summary.get('ingest_overall_p95_ms')}ms p99={summary.get('ingest_overall_p99_ms')}ms\n"
        f"ML probe passed: {summary.get('ml_probe', {}).get('passed') if cfg['ml_probe_enabled'] else 'disabled'}\n"
        f"SQLite check:    {summary.get('post_shutdown_sqlite', {}).get('quick_check')}",
        flush=True,
    )
    if summary["failures"]:
        print("Failure reasons:", flush=True)
        for reason in summary["failures"]:
            print(f"  - {reason}", flush=True)
    print(f"Sustained-load evidence: {summary['release_verdict']}")
    if cfg["require_release"]:
        for gap in summary["release_gaps"]:
            print(f"  - {gap}")
    raise SystemExit(0 if summary["accepted"] else 1)


if __name__ == "__main__":
    main()
