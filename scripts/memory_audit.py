"""Isolated resource audit. See LOW_MEMORY_SETUP.md. All normal runs stay on loopback."""

import argparse
import asyncio
import json
import math
import os
import random
import secrets
import sqlite3
import sys
import tempfile
import time
from collections import deque
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

from resource_monitor import ROOT, Monitor

sys.path.insert(0, str(ROOT / "backend"))
from scripts.benchmark import Pressure, guard  # noqa: E402

STAGES = ((30, 5), (60, 10), (120, 20), (300, 20), (300, 50), (300, 100))
WRITE = {"Origin": "http://localhost:5175", "X-LogMind-Request": "1"}


class Stats:
    def __init__(self):
        self.bins = [0] * 2002
        self.count = self.failed = self.inserted = self.rejected = self.duplicates = 0
        self.total = 0.0

    def observe(self, elapsed, ok):
        ms = elapsed * 1000
        self.total += ms
        self.count += 1
        self.failed += int(not ok)
        self.bins[min(2001, math.ceil(ms))] += 1

    def snapshot(self, duration):
        rank = math.ceil(self.count * 0.95)
        for i, n in enumerate(self.bins):
            rank -= n
            if rank <= 0:
                break
        return dict(
            requests=self.count,
            failed=self.failed,
            accepted=self.inserted,
            rejected_events=self.rejected,
            duplicates=self.duplicates,
            avg_ms=round(self.total / max(1, self.count), 2),
            p95_ms=i,
            requests_s=round(self.count / max(0.001, duration), 3),
        )


def record(path, row):
    with path.open("a", encoding="utf8") as f:
        f.write(json.dumps(row, default=str) + "\n")
    print(json.dumps(row, default=str), flush=True)


def verify(db, expected):
    count, distinct, errors = db.execute(
        "select count(*),count(distinct event_id),sum(level='ERROR') from logs"
    ).fetchone()
    pending = db.execute("select count(*) from pending_logs").fetchone()[0]
    if (count, distinct, pending) != (expected, expected, 0):
        raise RuntimeError(f"Durability mismatch: {count=}, {distinct=}, {expected=}, {pending=}")
    if (
        db.execute("pragma integrity_check").fetchall() != [("ok",)]
        or db.execute("pragma foreign_key_check").fetchone()
    ):
        raise RuntimeError("SQLite integrity failed")
    plans = {}
    for name, sql in {
        "recent": "SELECT id FROM logs WHERE application_id=1 ORDER BY id DESC LIMIT 50",
        "history": (
            "SELECT level,count(*) FROM logs "
            "WHERE application_id=1 AND timestamp>'2020' GROUP BY level"
        ),
        "ml": (
            "SELECT timestamp,level FROM logs WHERE application_id=1 "
            "AND timestamp>'2020' ORDER BY timestamp LIMIT 50001"
        ),
        "latency": (
            "SELECT response_time_ms FROM logs WHERE application_id=1 "
            "AND response_time_ms IS NOT NULL AND timestamp>'2020' "
            "ORDER BY response_time_ms LIMIT 1 OFFSET 100"
        ),
        "dedup": "SELECT event_id FROM logs WHERE application_id=1 AND event_id='audit-1'",
        "pending": (
            "SELECT logs.id FROM logs JOIN pending_logs ON logs.id=pending_logs.log_id "
            "ORDER BY pending_logs.log_id LIMIT 50"
        ),
    }.items():
        plans[name] = [r[-1] for r in db.execute("EXPLAIN QUERY PLAN " + sql)]
    return dict(
        persisted=count,
        distinct=distinct,
        errors=errors,
        pending=pending,
        plans=plans,
        integrity="ok",
        journal=db.execute("pragma journal_mode").fetchone()[0],
    )


def safety(folder, floor):
    available = guard(folder)
    if available < floor:
        raise Pressure(f"{available} MiB below configured reserve {floor} MiB")
    return available


async def provision(http):
    suffix = secrets.token_hex(8)

    async def post(path, **body):
        res = await http.post("/api/v1/" + path, headers=WRITE, json=body)
        return res.raise_for_status().json()

    await post(
        "auth/register",
        email=f"audit-{suffix}@example.org",
        full_name="Resource Audit",
        password=secrets.token_urlsafe(30),
    )
    ident = (await post("applications", name="Memory audit"))["id"]
    key = await post(f"applications/{ident}/keys", key_name="temporary")
    return {"X-API-Key": key["api_key"]}


async def exercise(opts, folder, origin, state, monitor, stats, db):
    import httpx

    pid = os.getpid()
    local = state is not None
    start = None
    ended = None
    points = deque(maxlen=13)
    minimum = math.inf

    async def sample(phase):
        nonlocal minimum
        extra = dict(
            connections=None,
            checked_out=None,
            websockets=None,
            queue_depth=None,
            persisted=None,
            pending=None,
        )
        if local:
            pool = state.engine.pool
            extra.update(
                connections=pool.checkedout() + pool.checkedin(),
                checked_out=pool.checkedout(),
                websockets=state.streams.connections,
                queue_depth=state.log_worker.queue.qsize(),
                persisted=db.execute("select count(*) from logs").fetchone()[0],
                pending=db.execute("select count(*) from pending_logs").fetchone()[0],
            )
        duration = (ended or time.monotonic()) - start if start else 0
        row = await asyncio.to_thread(
            monitor.sample,
            phase,
            backend=pid if local else 0,
            frontend=pid if local else 0,
            generator=pid,
            db=folder / "logmind.sqlite3" if local else None,
            **extra,
            **stats.snapshot(duration),
        )
        if start and phase == "load":
            points.append((time.monotonic(), row["sampler_private_mib"]))
            if len(points) == 13 and points[-1][1] - points[0][1] > 128:
                raise Pressure("Private bytes grew more than 128 MiB over one minute")
            if local and extra["pending"] >= state.settings.pending_log_limit:
                raise Pressure("Pending log budget reached")
        if row["available_mib"] < opts.reserve:
            raise Pressure(f"Sample below reserve: {row['available_mib']} MiB")
        minimum = min(minimum, row["available_mib"])
        return row

    async def delay(phase, seconds):
        deadline = time.monotonic()
        for i in range(seconds):
            safety(folder, opts.reserve)
            if i % 5 == 0:
                await sample(phase)
            deadline += 1
            await asyncio.sleep(max(0, deadline - time.monotonic()))

    async with httpx.AsyncClient(
        base_url=origin,
        trust_env=False,
        timeout=12,
        limits=httpx.Limits(
            max_connections=opts.concurrency + 1,
            max_keepalive_connections=opts.concurrency + 1,
        ),
    ) as http:
        await delay("idle", 10)
        if local:
            (await http.get("/health/ready")).raise_for_status()
            (await http.get("/")).raise_for_status()
        key = await provision(http)
        rng = random.Random(opts.seed)
        first = None

        async def request(method, path, **kwargs):
            before = time.monotonic()
            ok = False
            try:
                response = await http.request(method, path, **kwargs)
                response.raise_for_status()
                data = response.json()
                ok = True
                return data
            finally:
                stats.observe(time.monotonic() - before, ok)

        async def send(events):
            try:
                result = await request("POST", "/api/v1/logs/bulk", headers=key, json=events)
            except Exception:
                stats.rejected += len(events)
                raise
            stats.inserted += result["inserted"]
            stats.duplicates += result["duplicates"]
            if result["inserted"] != len(events):
                raise RuntimeError("Batch count mismatch")

        start = time.monotonic()
        for tick in range(opts.duration):
            safety(folder, opts.reserve)
            if tick % 5 == 0:
                await sample("load")
                safety(folder, opts.reserve)
            if tick % 30 == 0:
                print(
                    f"{tick}/{opts.duration}s, {stats.inserted} accepted, min {minimum} MiB",
                    flush=True,
                )
            stamp = datetime.now(UTC).isoformat()
            rows = [
                dict(
                    event_id=f"audit-{opts.seed}-{tick * opts.rate + i}",
                    timestamp=stamp,
                    level="ERROR" if (tick * opts.rate + i) % 10 == 0 else "INFO",
                    message="Checkout timeout"
                    if (tick * opts.rate + i) % 10 == 0
                    else "Checkout complete",
                    response_time_ms=rng.randrange(1, 501),
                )
                for i in range(opts.rate)
            ]
            if first is None:
                first = rows[0]
            route = ("logs/search?q=timeout", "analytics/overview", "reports/preview")[tick % 3]
            async with asyncio.TaskGroup() as group:
                for k in range(min(opts.concurrency, opts.rate)):
                    group.create_task(send(rows[k :: opts.concurrency]))
                group.create_task(request("GET", "/api/v1/" + route))
            lag = time.monotonic() - start - tick - 1
            if lag > 2:
                raise Pressure("Request cycle fell more than two seconds behind")
            await asyncio.sleep(max(0, -lag))
        ended = time.monotonic()
        await sample("load")
        safety(folder, opts.reserve)
        replay = (
            (await http.post("/api/v1/logs/bulk", headers=key, json=[first]))
            .raise_for_status()
            .json()
        )
        stats.duplicates += replay["duplicates"]
        if replay["duplicates"] != 1 or replay["inserted"] != 0:
            raise RuntimeError("Duplicate replay failed")
        if local:
            await asyncio.wait_for(state.log_worker.queue.join(), 20)
        for path in ("analytics/overview", "reports/preview"):
            data = (await http.get("/api/v1/" + path)).raise_for_status().json()
            if data.get("logs", data)["total"] != opts.duration * opts.rate:
                raise RuntimeError("Readback mismatch")
        await delay("cooldown", 10)
        await sample("cooldown")
        return dict(
            **stats.snapshot(ended - start),
            runtime=round(ended - start, 3),
            events_s=round(stats.inserted / (ended - start), 2),
            minimum_mib=minimum,
        )


async def run(opts, folder, monitor, stats):
    if opts.target:
        return await exercise(opts, folder, opts.target, None, monitor, stats, None)
    import uvicorn
    from app.main import app
    from fastapi.staticfiles import StaticFiles

    if not any(getattr(r, "name", "") == "audit-dist" for r in app.routes):
        app.mount(
            "/",
            StaticFiles(directory=ROOT / "frontend" / "dist", html=True),
            name="audit-dist",
        )
    server = uvicorn.Server(
        uvicorn.Config(
            app,
            host="127.0.0.1",
            port=0,
            ws="none",
            access_log=False,
            log_level="warning",
            workers=1,
            reload=False,
        )
    )
    task = asyncio.create_task(server.serve())
    try:
        async with asyncio.timeout(25):
            while not server.started:
                if task.done():
                    await task
                    raise RuntimeError("API unavailable")
                await asyncio.sleep(0.1)
        port = server.servers[0].sockets[0].getsockname()[1]
        with closing(sqlite3.connect(folder / "logmind.sqlite3", timeout=2)) as db:
            db.execute("pragma query_only=on")
            return await exercise(
                opts, folder, f"http://127.0.0.1:{port}", app.state, monitor, stats, db
            )
    finally:
        server.should_exit = True
        await task


def stage(opts, out, label):
    stats = Stats()
    monitor = Monitor(out / label)
    result = dict(
        stage=label,
        seconds=opts.duration,
        eps=opts.rate,
        seed=opts.seed,
        concurrency=opts.concurrency,
        profile=os.getenv("LOGMIND_PROFILE", "standard"),
        target="authorized" if opts.target else "isolated",
        passed=False,
    )
    try:
        with tempfile.TemporaryDirectory(prefix="logmind-audit-") as directory:
            folder = Path(directory).resolve()
            safety(folder, opts.reserve)
            if not opts.target:
                os.environ["LOGMIND_DATA_DIR"] = str(folder)
                from alembic import command
                from alembic.config import Config
                from app.core.config import Settings

                if Settings().data_dir != folder:
                    raise RuntimeError("Storage isolation failed")
                command.upgrade(Config(str(ROOT / "backend" / "alembic.ini")), "head")
            safety(folder, opts.reserve)
            try:
                result.update(asyncio.run(run(opts, folder, monitor, stats)))
            finally:
                if not opts.target and (folder / "logmind.sqlite3").is_file():
                    with closing(sqlite3.connect(folder / "logmind.sqlite3")) as db:
                        result["persisted"] = db.execute("select count(*) from logs").fetchone()[0]
                        result["pending"] = db.execute(
                            "select count(*) from pending_logs"
                        ).fetchone()[0]
            if not opts.target:
                with closing(sqlite3.connect(folder / "logmind.sqlite3")) as db:
                    result.update(verify(db, stats.inserted))
            if stats.inserted != opts.duration * opts.rate or stats.failed:
                raise RuntimeError("Target not met")
            result["passed"] = True
    except BaseException as exc:
        while isinstance(exc, BaseExceptionGroup):
            exc = exc.exceptions[0]
        result.update(
            reason=f"{type(exc).__name__}: {exc}",
            requests=stats.count,
            duplicates=stats.duplicates,
            accepted=stats.inserted,
            failed=stats.failed,
            rejected_events=stats.rejected,
        )
        if not isinstance(exc, (Pressure, KeyboardInterrupt)):
            raise
    finally:
        record(out / "results.jsonl", result)
    return result["passed"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--series", action="store_true")
    parser.add_argument("--duration", type=int, default=30)
    parser.add_argument("--rate", type=int, default=5)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--concurrency", type=int, default=2)
    parser.add_argument(
        "--reserve",
        type=int,
        default=int(os.getenv("BENCHMARK_MIN_AVAILABLE_RAM_MB", "768")),
    )
    parser.add_argument("--target")
    parser.add_argument("--authorize-writes", action="store_true")
    args = parser.parse_args()
    if not (
        5 <= args.duration <= 3600
        and 1 <= args.rate <= 100
        and 1 <= args.concurrency <= 4
        and args.reserve >= 768
        and 0 <= args.seed <= 2147483647
    ):
        parser.error(
            "Duration 5-3600, rate 1-100, concurrency 1-4, reserve >=768, seed 0-2147483647"
        )
    if args.target:
        url = urlsplit(args.target)
        if (
            not args.authorize_writes
            or not url.hostname
            or url.username
            or url.password
            or url.query
            or url.fragment
            or url.path not in ("", "/")
            or (
                url.scheme != "https"
                and not (url.scheme == "http" and url.hostname in ("localhost", "127.0.0.1", "::1"))
            )
        ):
            parser.error(
                "An authorized HTTPS or loopback origin and --authorize-writes are required"
            )
    out = ROOT / ".runtime" / "audit" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    out.mkdir(parents=True)
    print(out, flush=True)
    for i, (duration, rate) in enumerate(
        STAGES if args.series else [(args.duration, args.rate)], 1
    ):
        args.rate = rate
        args.duration = duration
        if not stage(args, out, f"stage-{i}"):
            raise SystemExit(1)


if __name__ == "__main__":
    main()
