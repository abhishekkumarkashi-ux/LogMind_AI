"""Run from backend with python -m scripts.benchmark --max-events 100000."""

import argparse
import asyncio
import ctypes
import json
import os
import shutil
import sqlite3
import tempfile
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter

STAGES = (1000, 5000, 10000, 25000, 50000, 100000)
MIB = 1024**2


class Pressure(RuntimeError):
    pass


class MemoryStatus(ctypes.Structure):
    # MEMORYSTATUSEX (Windows).
    _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32)] + [
        (name, ctypes.c_uint64)
        for name in ("total", "available", "page", "free_page", "virtual", "free_virtual", "extra")
    ]


def check_memory(load, available):
    if load >= 90 or available < 768:
        raise Pressure(f"memory load {load}%, available {available} MiB")


def guard(folder):
    status = MemoryStatus()
    status.length = ctypes.sizeof(status)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        raise ctypes.WinError()
    available = status.available // MIB
    check_memory(status.load, available)
    if shutil.disk_usage(folder).free < 1024 * MIB:
        raise Pressure("less than 1 GiB disk free")
    return available


async def provision(http):
    headers = {"Origin": "http://localhost:5175", "X-LogMind-Request": "1"}

    async def post(route, **data):
        response = await http.post("/api/v1/" + route, headers=headers, json=data)
        return response.raise_for_status().json()

    await post(
        "auth/register",
        full_name="Benchmark",
        email="bench@example.org",
        password="isolated-benchmark-account",
    )
    app_id = (await post("applications", name="Benchmark"))["id"]
    key = await post(f"applications/{app_id}/keys", key_name="load")
    return {"X-API-Key": key["api_key"]}


def batch(offset, size=100):
    stamp = datetime.now(UTC).isoformat()
    return [
        dict(
            event_id=f"bench-{i}",
            timestamp=stamp,
            response_time_ms=i % 100,
            level="ERROR" if i % 10 == 0 else "INFO",
            message="Checkout timeout" if i % 10 == 0 else "Checkout complete",
        )
        for i in range(offset, offset + size)
    ]


async def measure(http, state, folder, maximum):
    headers = await provision(http)
    previous = 0
    for target in STAGES:
        low = guard(folder)
        print(f"Starting {target} events with {low} MiB available", flush=True)
        start = perf_counter()
        for offset in range(previous, target, 100):
            low = min(low, guard(folder))
            response = await http.post("/api/v1/logs/bulk", headers=headers, json=batch(offset))
            if response.status_code == 429:
                # Keep the real API limit in effect and include the pause in throughput.
                for _ in range(int(response.headers["Retry-After"])):
                    await asyncio.sleep(1)
                    low = min(low, guard(folder))
                response = await http.post("/api/v1/logs/bulk", headers=headers, json=batch(offset))
            if response.raise_for_status().json()["inserted"] != 100:
                raise RuntimeError("Incomplete batch")
            await asyncio.wait_for(state.log_worker.queue.join(), timeout=30)
        elapsed = perf_counter() - start
        metrics = dict(events=target, events_per_second=round((target - previous) / elapsed, 1))
        for name, path in [
            ("search", "logs/search?q=timeout"),
            ("overview", "analytics/overview"),
            ("report", "reports/preview"),
        ]:
            timings = []
            for _ in range(3):
                low = min(low, guard(folder))
                start = perf_counter()
                data = (await http.get("/api/v1/" + path)).raise_for_status().json()
                timings.append(round(1000 * (perf_counter() - start), 1))
            metrics[name + "_ms"] = sorted(timings)[1]
            metrics[name + "_samples_ms"] = timings
            if name == "search":
                if not data["items"] or any(r["level"] != "ERROR" for r in data["items"]):
                    raise RuntimeError("Search mismatch")
            else:
                stats = data.get("logs", data)
                if (stats["total"], stats["errors"]) != (target, target // 10):
                    raise RuntimeError("Totals mismatch")
                if stats.get("latency", stats)["p95_ms"] != 94:
                    raise RuntimeError("Percentile mismatch")
        low = min(low, guard(folder))
        with closing(sqlite3.connect(state.settings.database)) as db:
            if db.execute("SELECT count(*) FROM pending_logs").fetchone()[0]:
                raise RuntimeError("Pending jobs remain")
        metrics["min_available_mib"] = low
        metrics["storage_mib"] = round(
            sum(p.stat().st_size for p in folder.glob("logmind.sqlite3*")) / MIB, 2
        )
        print(json.dumps(metrics), flush=True)
        if target == maximum:
            return
        previous = target


async def run(folder, maximum):
    from httpx import ASGITransport, AsyncClient

    from app.main import app, lifespan

    async with (
        lifespan(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost:5175") as http,
    ):
        await measure(http, app.state, folder, maximum)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-events", type=int, choices=STAGES, default=1000)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="logmind-bench-") as directory:
        folder = Path(directory).resolve()
        guard(folder)
        os.environ["LOGMIND_DATA_DIR"] = str(folder)
        from alembic import command
        from alembic.config import Config

        from app.core.config import ROOT, Settings

        if Settings().data_dir != folder:
            raise RuntimeError("Expected isolated storage")
        guard(folder)
        command.upgrade(Config(str(ROOT / "alembic.ini")), "head")
        guard(folder)
        asyncio.run(run(folder, args.max_events))


if __name__ == "__main__":
    try:
        main()
    except Pressure as exc:
        raise SystemExit(f"Benchmark stopped: {exc}") from exc
