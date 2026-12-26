"""Guarded local HTTP load with two independent producer processes and two account sessions."""

import argparse
import asyncio
import json
import multiprocessing
import os
import sqlite3
import tempfile
from contextlib import closing
from math import ceil
from pathlib import Path
from time import monotonic

from scripts.benchmark import Pressure, batch, guard

WRITE = {"Origin": "http://localhost:5175", "X-LogMind-Request": "1"}


def summary(times):
    values = sorted(times)
    return {
        "requests": len(values),
        **{
            f"p{q}_ms": round(values[ceil(len(values) * q / 100) - 1] * 1000, 1)
            for q in (50, 95, 99)
        },
    }


def producer(port, key, ident, start, seconds, batch_size, stop, sender):
    from http.client import HTTPConnection

    samples = []
    count = 0
    with closing(HTTPConnection("127.0.0.1", port, timeout=15)) as http:
        while not stop.is_set() and monotonic() < start + seconds:
            if stop.wait(max(0, start + len(samples) - monotonic())):
                return
            if monotonic() >= start + seconds:
                break
            data = batch(ident * 100000000 + count, batch_size)
            before = monotonic()
            http.request(
                "POST",
                "/api/v1/logs/bulk",
                body=json.dumps(data),
                headers={**key, "Content-Type": "application/json"},
            )
            response = http.getresponse()
            payload = response.read()
            if response.status != 200:
                raise RuntimeError(f"Ingestion HTTP {response.status}")
            samples.append(monotonic() - before)
            if json.loads(payload)["inserted"] != len(data):
                raise RuntimeError("Incorrect inserted count")
            count += len(data)
    sender.send((count, summary(samples)))
    sender.close()


async def setup(http, ident):
    async def post(path, **data):
        response = await http.post("/api/v1/" + path, headers=WRITE, json=data)
        return response.raise_for_status().json()

    import secrets

    await post(
        "auth/register",
        full_name=f"Load {ident}",
        email=f"load{ident}@example.org",
        password=secrets.token_urlsafe(24),
    )
    app_id = (await post("applications", name=f"Load {ident}"))["id"]
    key = await post(f"applications/{app_id}/keys", key_name="local")
    return app_id, {"X-API-Key": key["api_key"]}


async def exercise(folder, seconds, batch_size, port, state, observer=None):
    import httpx

    origin = f"http://127.0.0.1:{port}"

    ctx = multiprocessing.get_context("spawn")
    stop = ctx.Event()
    processes = []
    low = guard(folder)
    async with (
        httpx.AsyncClient(base_url=origin, trust_env=False, timeout=15) as alice,
        httpx.AsyncClient(base_url=origin, trust_env=False, timeout=15) as bob,
    ):
        clients = [alice, bob]
        accounts = [await setup(http, i) for i, http in enumerate(clients)]
        start = monotonic() + 3
        watcher = asyncio.create_task(observer.watch(start)) if observer else None
        try:
            for i, (_, key) in enumerate(accounts):
                low = min(low, guard(folder))
                receiver, sender = ctx.Pipe(duplex=False)
                child = ctx.Process(
                    target=producer, args=(port, key, i, start, seconds, batch_size, stop, sender)
                )
                child.start()
                sender.close()
                processes.append((child, receiver))
            timings = {"logs/search?q=timeout": [], "analytics/overview": [], "reports/preview": []}

            async def read(i, route):
                before = monotonic()
                res = await clients[i].get("/api/v1/" + route)
                data = res.raise_for_status().json()
                timings[route].append(monotonic() - before)
                if "items" in data:
                    if any(r["application_id"] != accounts[i][0] for r in data["items"]):
                        raise RuntimeError("Unexpected search scope")
                elif [a["id"] for a in data["applications"]] != [accounts[i][0]]:
                    raise RuntimeError("Unexpected aggregate scope")

            tick = 0
            while monotonic() < start + seconds or any(p.is_alive() for p, _ in processes):
                low = min(low, guard(folder))
                if watcher and watcher.done():
                    await watcher
                if any(p.exitcode not in (None, 0) for p, _ in processes):
                    raise RuntimeError("Load producer failed")
                if monotonic() > start + seconds + 30:
                    raise TimeoutError("Producer failed to finish")
                if tick < seconds and monotonic() >= start + tick:
                    await asyncio.gather(
                        *(read(i, list(timings)[(tick + i) % 3]) for i in range(2))
                    )
                    tick += 1
                    if tick % 30 == 0:
                        print(f"{tick}s read cycles, minimum free {low} MiB", flush=True)
                await asyncio.sleep(0.25)
            if tick < 0.95 * seconds:
                raise RuntimeError("Missed more than 5% of read cycles")
            await asyncio.wait_for(state.log_worker.queue.join(), timeout=30)
            if watcher:
                observer.stop.set()
                await watcher
            totals = []
            for i, (_, receiver) in enumerate(processes):
                count, stats = receiver.recv()
                totals.append(count)
                if observer:
                    replay = (
                        await clients[i].post(
                            "/api/v1/logs/bulk",
                            headers=accounts[i][1],
                            json=batch(i * 100000000, batch_size),
                        )
                    ).raise_for_status()
                    if replay.json()["duplicates"] != batch_size or replay.json()["inserted"] != 0:
                        raise RuntimeError("Duplicate replay mismatch")
                if count < batch_size * seconds * 0.95:
                    raise RuntimeError("Missed more than 5% of target volume")
                for route in ("analytics/overview", "reports/preview"):
                    low = min(low, guard(folder))
                    data = (await clients[i].get("/api/v1/" + route)).raise_for_status().json()
                    stats_row = data.get("logs", data)
                    if (stats_row["total"], stats_row["errors"]) != (count, count // 10):
                        raise RuntimeError("Account totals failed reconciliation")
                print(json.dumps({"producer": i, "inserted": count, **stats}), flush=True)
            print(
                json.dumps(
                    {
                        "seconds": seconds,
                        "batch_size": batch_size,
                        "minimum_free_mib": low,
                        "reads": {k: summary(v) for k, v in timings.items()},
                    }
                ),
                flush=True,
            )
            return sum(totals)
        finally:
            stop.set()
            for child, receiver in processes:
                await asyncio.to_thread(child.join, 17)
                if child.is_alive():
                    child.terminate()
                    child.join()
                receiver.close()
            if watcher and not watcher.done():
                watcher.cancel()
                await asyncio.gather(watcher, return_exceptions=True)


async def run(folder, seconds, batch_size, observe=False):
    import uvicorn

    from app.main import app

    observer = None
    if observe:
        import sys

        from app.core.config import ROOT

        sys.path.insert(0, str(ROOT.parent / "scripts"))
        from observe_soak import Observer

        observer = Observer(app, folder, batch_size)
    server = uvicorn.Server(
        uvicorn.Config(
            observer or app,
            host="127.0.0.1",
            port=0,
            ws="none",
            access_log=False,
            log_level="warning",
        )
    )
    task = asyncio.create_task(server.serve())
    try:
        async with asyncio.timeout(30):
            while not server.started:
                if task.done():
                    await task
                    raise RuntimeError("Local API failed to start")
                await asyncio.sleep(0.1)
        port = server.servers[0].sockets[0].getsockname()[1]
        return await exercise(folder, seconds, batch_size, port, app.state, observer)
    finally:
        server.should_exit = True
        await task


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=300)
    parser.add_argument("--batch-size", type=int, choices=(10, 20, 50, 100), default=100)
    parser.add_argument("--observe", action="store_true")
    args = parser.parse_args()
    seconds = args.seconds
    if not 10 <= seconds <= 3600:
        parser.error("Choose 10 to 3600 seconds")
    with tempfile.TemporaryDirectory(prefix="logmind-soak-") as directory:
        folder = Path(directory).resolve()
        guard(folder)
        os.environ["LOGMIND_DATA_DIR"] = str(folder)
        from alembic import command
        from alembic.config import Config

        from app.core.config import ROOT, Settings

        if Settings().data_dir != folder:
            raise RuntimeError("Expected isolated storage")
        command.upgrade(Config(str(ROOT / "alembic.ini")), "head")
        total = asyncio.run(run(folder, seconds, args.batch_size, args.observe))
        guard(folder)
        with closing(sqlite3.connect(Settings().database)) as db:
            if db.execute("select count(*) from logs").fetchone()[0] != total:
                raise RuntimeError("Stored count mismatch")
            if db.execute("select count(*) from pending_logs").fetchone()[0]:
                raise RuntimeError("Pending work")
            if db.execute("pragma quick_check").fetchall() != [("ok",)]:
                raise RuntimeError("SQLite consistency check failed")
        print("Reconciled", total, "events after shutdown")


if __name__ == "__main__":
    try:
        main()
    except Pressure as exc:
        raise SystemExit(f"Load stopped: {exc}") from exc
