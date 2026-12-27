"""Optional telemetry for the original two-producer soak. No HTTP bodies are retained."""

import asyncio
import os
import sqlite3
from collections import deque
from contextlib import closing
from datetime import datetime
from time import monotonic

from memory_audit import Stats
from resource_monitor import ROOT, Monitor
from scripts.benchmark import Pressure, guard


class Observer:
    def __init__(self, app, folder, batch_size):
        self.app = app
        self.folder = folder
        self.stats = Stats()
        self.size = batch_size
        self.stop = asyncio.Event()
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        self.monitor = Monitor(ROOT / ".runtime" / "audit" / f"soak-{batch_size}-{stamp}")
        self.begin = None
        self.points = deque(maxlen=13)
        print(self.monitor.base, flush=True)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or self.begin is None or self.stop.is_set():
            await self.app(scope, receive, send)
            return
        before = monotonic()
        ok = False

        async def forward(message):
            nonlocal ok
            if message["type"] == "http.response.start":
                ok = 200 <= message["status"] < 300
            await send(message)

        try:
            await self.app(scope, receive, forward)
        finally:
            self.stats.observe(monotonic() - before, ok)
            if scope["path"] == "/api/v1/logs/bulk":
                if ok:
                    self.stats.inserted += self.size
                else:
                    self.stats.rejected += self.size

    async def watch(self, start):
        await asyncio.sleep(max(0, start - monotonic()))
        self.begin = start
        deadline = start
        state = self.app.state
        pool = state.engine.pool
        path = self.folder / "logmind.sqlite3"
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=2)) as db:
            while True:
                guard(self.folder)
                pending = db.execute("select count(*) from pending_logs").fetchone()[0]
                if pending >= state.settings.pending_log_limit:
                    raise Pressure("Pending log limit reached")
                row = await asyncio.to_thread(
                    self.monitor.sample,
                    "finished" if self.stop.is_set() else "load",
                    backend=os.getpid(),
                    generator=-1,
                    db=path,
                    connections=pool.checkedin() + pool.checkedout(),
                    checked_out=pool.checkedout(),
                    websockets=state.streams.connections,
                    queue_depth=state.log_worker.queue.qsize(),
                    pending=pending,
                    persisted=db.execute("select count(*) from logs").fetchone()[0],
                    **self.stats.snapshot(monotonic() - start),
                )
                self.points.append(row["backend_private_mib"])
                if len(self.points) == 13 and self.points[-1] - self.points[0] > 128:
                    raise Pressure("Private memory grew over 128 MiB in one minute")
                if self.stop.is_set():
                    return
                deadline += 5
                try:
                    await asyncio.wait_for(self.stop.wait(), max(0, deadline - monotonic()))
                except TimeoutError:
                    pass
