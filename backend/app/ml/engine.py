import asyncio
import json
import logging
import os
import subprocess
from collections import OrderedDict
from datetime import datetime

from sqlalchemy import event, func, inspect, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import LOCAL, ROOT
from app.core.security import utc_now
from app.ml.features import NAMES, extract
from app.ml.score import decide, score
from app.models.ml import Anomaly, ModelVersion

TRAINER = LOCAL / "LogMindAI" / "ml-venv" / "Scripts" / "python.exe"
logger = logging.getLogger(__name__)


def fit(rows):
    env = {
        **os.environ,
        "OMP_NUM_THREADS": "1",
        "MKL_NUM_THREADS": "1",
        "OPENBLAS_NUM_THREADS": "1",
        "BLIS_NUM_THREADS": "1",
        "NUMEXPR_NUM_THREADS": "1",
        "PYTHONNOUSERSITE": "1",
    }
    env.pop("PYTHONPATH", None)
    process = subprocess.run(
        [TRAINER, "-m", "app.ml.train"],
        cwd=ROOT,
        env=env,
        timeout=150,
        input=json.dumps({"rows": rows, "names": NAMES}, allow_nan=False).encode(),
        capture_output=True,
        check=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    return json.loads(process.stdout)


def infer(model, rows):
    output = []
    for row in rows:
        value = score(model, row["values"])
        trigger, changes = decide(model, row["values"], value)
        output.append((row, value, trigger, changes))
    return output


def anomaly(version, row, value, trigger, changes):
    first = changes[0]["feature"] if changes else "combined pattern"
    return Anomaly(
        application_id=version.application_id,
        window_start=datetime.fromisoformat(row["at"]),
        detected_at=utc_now(),
        anomaly_type=trigger,
        anomaly_score=value,
        severity="HIGH" if value - version.evaluation["threshold"] >= 0.08 else "MEDIUM",
        description=f"Unusual one-minute window · {first.replace('_', ' ')}",
        evidence_json={
            "trigger": trigger,
            "deviations": changes,
            "values": dict(zip(NAMES, row["values"], strict=True)),
            "threshold": version.evaluation["threshold"],
            "dataset": row["dataset"],
        },
        model_version=version.id,
        status="OPEN",
    )


class Detector:
    def __init__(self, engine, cache_entries=4):
        self.cache_entries = cache_entries
        self.artifacts = OrderedDict()
        event.listen(ModelVersion, "after_update", self.invalidate)
        self.engine = engine
        self.training = None
        self.errors = {}
        self.stop = asyncio.Event()
        self.lock = asyncio.Lock()
        self.task = None
        self.checked = None

    def invalidate(self, mapper, connection, version):
        # Normal cursor updates leave the immutable artifact untouched.
        if inspect(version).attrs.artifact.history.has_changes():
            self.artifacts.pop(version.id, None)

    async def load_artifact(self, db, ident):
        if ident in self.artifacts:
            self.artifacts.move_to_end(ident)
            return self.artifacts[ident]
        model = await db.scalar(select(ModelVersion.artifact).where(ModelVersion.id == ident))
        if model is None:
            raise ValueError("Model version unavailable")
        self.artifacts[ident] = model
        if len(self.artifacts) > self.cache_entries:
            self.artifacts.popitem(last=False)
        return model

    async def process(self, ident):
        async with self.lock, AsyncSession(self.engine, expire_on_commit=False) as db:
            version = await db.get(ModelVersion, ident)
            if not version:
                return
            app_id = version.application_id
            if self.training == app_id:
                return
            newest = await db.scalar(
                select(func.max(ModelVersion.id)).where(ModelVersion.application_id == app_id)
            )
            if newest != ident:
                return
            rows = await extract(db, app_id, utc_now(), version.cursor)
            if rows:
                if any(r["dataset"] != version.evaluation["dataset"] for r in rows):
                    raise ValueError("Dataset changed")
                model = await self.load_artifact(db, ident)
                predictions = await asyncio.to_thread(infer, model, rows)
                for row, value, trigger, changes in predictions:
                    if trigger:
                        db.add(anomaly(version, row, value, trigger, changes))
                    version.cursor = datetime.fromisoformat(row["at"])
                    version.scored += 1
                    version.last_score = value
                await db.commit()
            self.errors.pop(app_id, None)

    async def scan(self):
        cursor = 0
        while not self.stop.is_set():
            async with AsyncSession(self.engine) as db:
                ids = (
                    await db.execute(
                        select(ModelVersion.application_id, func.max(ModelVersion.id))
                        .where(ModelVersion.application_id > cursor)
                        .group_by(ModelVersion.application_id)
                        .order_by(ModelVersion.application_id)
                        .limit(64)
                    )
                ).all()
            if not ids:
                break
            for app_id, ident in ids:
                if self.stop.is_set():
                    return
                try:
                    await self.process(ident)
                except Exception:
                    self.errors[app_id] = (
                        "Inference failed. Check dataset identity and model health."
                    )
                    logger.exception("Inference failed for model %s", ident)
            cursor = ids[-1][0]
            if len(ids) < 64:
                break
        self.checked = utc_now()

    async def run(self):
        while not self.stop.is_set():
            try:
                await self.scan()
            except Exception:
                logger.exception("ML scan failed")
            try:
                await asyncio.wait_for(self.stop.wait(), 15)
            except TimeoutError:
                pass

    async def close(self):
        self.stop.set()
        try:
            if self.task:
                await self.task
        finally:
            if event.contains(ModelVersion, "after_update", self.invalidate):
                event.remove(ModelVersion, "after_update", self.invalidate)
            self.artifacts.clear()
