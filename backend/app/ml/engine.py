import asyncio
import json
import logging
import os
import subprocess
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import LOCAL, ROOT
from app.core.security import utc_now
from app.ml.features import NAMES, extract
from app.ml.score import deviations, score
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
        changes = deviations(model, row["values"])[:4] if value > model["threshold"] else []
        output.append((row, value, changes))
    return output


def anomaly(version, row, value, changes):
    first = changes[0]["feature"] if changes else "combined pattern"
    return Anomaly(
        application_id=version.application_id,
        window_start=datetime.fromisoformat(row["at"]),
        detected_at=utc_now(),
        anomaly_type="isolation_forest",
        anomaly_score=value,
        severity="HIGH" if value - version.evaluation["threshold"] >= 0.08 else "MEDIUM",
        description=f"Unusual one-minute window · {first.replace('_', ' ')}",
        evidence_json={
            "deviations": changes,
            "values": dict(zip(NAMES, row["values"], strict=True)),
            "threshold": version.evaluation["threshold"],
            "dataset": row["dataset"],
        },
        model_version=version.id,
        status="OPEN",
    )


class Detector:
    def __init__(self, engine):
        self.engine = engine
        self.training = None
        self.errors = {}
        self.stop = asyncio.Event()
        self.lock = asyncio.Lock()
        self.task = None
        self.checked = None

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
                model = await db.scalar(
                    select(ModelVersion.artifact).where(ModelVersion.id == ident)
                )
                predictions = await asyncio.to_thread(infer, model, rows)
                for row, value, changes in predictions:
                    if value > version.evaluation["threshold"]:
                        db.add(anomaly(version, row, value, changes))
                    version.cursor = datetime.fromisoformat(row["at"])
                    version.scored += 1
                    version.last_score = value
                await db.commit()
            self.errors.pop(app_id, None)

    async def scan(self):
        async with AsyncSession(self.engine) as db:
            ids = (
                await db.execute(
                    select(ModelVersion.application_id, func.max(ModelVersion.id)).group_by(
                        ModelVersion.application_id
                    )
                )
            ).all()
        for app_id, ident in ids:
            if self.stop.is_set():
                return
            try:
                await self.process(ident)
            except Exception:
                self.errors[app_id] = "Inference failed. Check dataset identity and model health."
                logger.exception("Inference failed for model %s", ident)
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
        await self.task
