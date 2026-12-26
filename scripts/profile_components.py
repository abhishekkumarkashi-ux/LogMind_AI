"""Measure standalone generator, backend and saved model allocations, outside timed loads."""

import asyncio
import json
import os
import statistics
import sys
import tempfile
import time
import tracemalloc
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

from resource_monitor import ROOT, Monitor

sys.path.insert(0, str(ROOT / "backend"))
from scripts.benchmark import batch, guard  # noqa: E402


def training_rows():
    from app.ml.features import Bucket
    from scripts.synthetic import generate

    start = datetime(2026, 1, 1, tzinfo=UTC)
    buckets = [Bucket() for _ in range(150)]
    for event in generate(start, 150):
        at = datetime.fromisoformat(event["timestamp"])
        meta = event["metadata"]
        buckets[int((at - start).total_seconds() // 60)].add(
            SimpleNamespace(
                level=event["level"],
                response_time_ms=event["response_time_ms"],
                fingerprint=event["message"],
                dataset=meta["logmind_dataset"],
                truth=meta["logmind_truth"],
                **meta,
            )
        )
    return [b.finish(start + timedelta(minutes=i)) for i, b in enumerate(buckets)]


async def profile(folder, monitor, output):
    from app.main import app, lifespan
    from app.ml.engine import fit, infer
    from app.models.ml import ModelVersion
    from sqlalchemy import select
    from sqlalchemy.ext.asyncio import AsyncSession

    pid = os.getpid()
    async with lifespan(app):
        for _ in range(2):
            monitor.sample("backend_idle", backend=pid)
            await asyncio.sleep(5)
        guard(folder)
        rows = training_rows()
        training = asyncio.create_task(asyncio.to_thread(fit, rows))
        while not training.done():
            monitor.sample("training_separate", backend=pid)
            await asyncio.wait([training], timeout=5)
        fitted = await training
        # Store the synthetic artifact outside the measured process heap between scans.
        artifact = folder / "fixture.json"
        artifact.write_text(json.dumps(fitted.pop("model")), encoding="utf8")
        from app.models.applications import Application
        from app.models.auth import Role, User

        async with AsyncSession(app.state.engine) as db:
            now = datetime.now(UTC).replace(tzinfo=None)
            db.add(
                User(
                    id=1,
                    full_name="Profile",
                    email="profile@example.org",
                    password_hash="!",
                    created_at=now,
                    updated_at=now,
                    role=Role.developer,
                    is_active=False,
                )
            )
            await db.flush()
            db.add(
                Application(
                    id=1,
                    owner_id=1,
                    name="Profile",
                    environment="local",
                    description="",
                    language="",
                    framework="",
                    updated_at=now,
                )
            )
            await db.flush()
            db.add(
                ModelVersion(
                    id=1,
                    application_id=1,
                    created_at=now,
                    cursor=now,
                    evaluation=fitted["evaluation"],
                    artifact=json.loads(artifact.read_text()),
                )
            )
            await db.commit()
        monitor.sample("model_unloaded", backend=pid)
        detector = app.state.detector

        async def read(db):
            if hasattr(detector, "load_artifact"):
                return await detector.load_artifact(db, 1)
            return await db.scalar(select(ModelVersion.artifact).where(ModelVersion.id == 1))

        times = []
        async with AsyncSession(app.state.engine) as db:
            tracemalloc.start(1)
            before = tracemalloc.take_snapshot()
            model = await read(db)
            after = tracemalloc.take_snapshot()
            delta = sum(s.size_diff for s in after.compare_to(before, "filename"))
            tracemalloc.stop()
            del before, after
            monitor.sample("model_loaded", backend=pid)
            for _ in range(50):
                t = time.perf_counter()
                model = await read(db)
                infer(model, rows[-1:])
                times.append((time.perf_counter() - t) * 1000)
            await asyncio.sleep(5)
            monitor.sample("model_repeated", backend=pid)
        data = dict(
            evaluation=fitted["evaluation"],
            load_traced_bytes=delta,
            serialized_bytes=artifact.stat().st_size,
            median_load_infer_ms=statistics.median(times),
            p95_load_infer_ms=sorted(times)[47],
        )
        output.write_text(json.dumps(data, indent=2))
        print(data, flush=True)
    await asyncio.sleep(5)
    monitor.sample("backend_closed", backend=pid)


def main():
    from scripts.benchmark import Pressure

    out = ROOT / ".runtime" / "audit" / ("components-" + datetime.now().strftime("%H%M%S"))
    out.mkdir(parents=True)
    print(out, flush=True)
    monitor = Monitor(out / "components")
    with tempfile.TemporaryDirectory(prefix="lm-profile-") as tmp:
        folder = Path(tmp).resolve()
        os.environ["LOGMIND_DATA_DIR"] = str(folder)
        guard(folder)
        import httpx

        with httpx.Client(trust_env=False) as client:
            for i in range(3):
                client.build_request(
                    "POST", "http://127.0.0.1/api/v1/logs/bulk", json=batch(i * 100)
                )
                monitor.sample("generator_only", generator=os.getpid())
                if i < 2:
                    time.sleep(5)
        guard(folder)
        from alembic import command
        from alembic.config import Config
        from app.core.config import Settings

        if Settings().data_dir != folder:
            raise Pressure("Expected isolated storage")
        command.upgrade(Config(str(ROOT / "backend" / "alembic.ini")), "head")
        asyncio.run(profile(folder, monitor, out / "inference.json"))


if __name__ == "__main__":
    main()
