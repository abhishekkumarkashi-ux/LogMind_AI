import asyncio
import logging
from datetime import datetime, timedelta

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select

from app.api.dependencies import CurrentUser, Database
from app.api.v1.applications import Writer
from app.api.v1.auth import WRITE_SCHEMA
from app.api.v1.logs import BoundedId
from app.core.security import utc_now
from app.ml.engine import TRAINER, fit
from app.ml.features import MAX_ROWS, MAX_WINDOWS, MIN_WINDOWS, extract, minute
from app.models.auth import AuditLog
from app.models.logs import Log
from app.models.ml import Anomaly, ModelVersion
from app.schemas.applications import Timestamp
from app.services.applications import owned

router = APIRouter(prefix="/api/v1", tags=["Machine learning"])
logger = logging.getLogger(__name__)


class Version(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    created_at: Timestamp
    cursor: Timestamp
    scored: int
    last_score: float | None
    evaluation: dict


class Finding(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    application_id: int
    window_start: Timestamp
    detected_at: Timestamp
    anomaly_score: float
    anomaly_type: str
    status: str
    severity: str
    description: str
    evidence_json: dict
    model_version: int


@router.get("/ml/status")
async def status(application_id: BoundedId, user: CurrentUser, db: Database, request: Request):
    await owned(db, user, application_id)
    worker = request.app.state.detector
    version = await db.scalar(
        select(ModelVersion)
        .where(ModelVersion.application_id == application_id)
        .order_by(ModelVersion.id.desc())
        .limit(1)
    )
    end = minute(utc_now())
    recent = (
        select(Log.timestamp)
        .where(
            Log.application_id == application_id,
            Log.timestamp < end,
            Log.timestamp >= end - timedelta(days=30),
        )
        .order_by(Log.timestamp.desc())
        .limit(MAX_ROWS)
        .subquery()
    )
    count = await db.scalar(
        select(func.count(func.distinct(func.substr(recent.c.timestamp, 1, 16))))
    )
    failure = worker.errors.get(application_id)
    state = (
        "training"
        if worker.training == application_id
        else "degraded"
        if failure
        else "trained"
        if version
        else "insufficient_data"
        if count < MIN_WINDOWS
        else "untrained"
    )
    return dict(
        state=state,
        available=min(count, MAX_WINDOWS),
        minimum=MIN_WINDOWS,
        trainer_available=request.app.state.settings.ml_training_enabled and TRAINER.is_file(),
        error=failure,
        checked_at=worker.checked.isoformat() + "Z" if worker.checked else None,
        model=Version.model_validate(version) if version else None,
    )


@router.get("/ml/evaluation", response_model=list[Version])
async def history(
    application_id: BoundedId, user: CurrentUser, db: Database, before_id: BoundedId | None = None
):
    await owned(db, user, application_id)
    query = select(ModelVersion).where(ModelVersion.application_id == application_id)
    if before_id:
        query = query.where(ModelVersion.id < before_id)
    return (await db.scalars(query.order_by(ModelVersion.id.desc()).limit(20))).all()


@router.post("/ml/train", response_model=Version, openapi_extra=WRITE_SCHEMA)
async def train(application_id: BoundedId, user: Writer, db: Database, request: Request):
    await owned(db, user, application_id)
    worker = request.app.state.detector
    if not request.app.state.settings.ml_training_enabled:
        raise HTTPException(
            503, "Training disabled by the local profile. Inference remains enabled."
        )
    if worker.training is not None:
        raise HTTPException(409, "Another training run is in progress.")
    worker.training = application_id
    try:
        try:
            rows = await extract(db, application_id, utc_now())
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        if len(rows) < MIN_WINDOWS:
            raise HTTPException(422, "Insufficient data. Collect 60 complete, nonempty minutes.")
        if len({r["dataset"] for r in rows}) != 1:
            raise HTTPException(
                422, "Keep synthetic datasets separate from each other and live data."
            )
        if not TRAINER.is_file():
            raise HTTPException(503, "Training environment missing. Run scripts/setup-ml.ps1.")
        await db.close()
        try:
            result = await asyncio.to_thread(fit, rows)
        except Exception as exc:
            logger.exception("Training process failed")
            raise HTTPException(
                503, "Training failed. Check the local training environment."
            ) from exc
        if "error" in result:
            raise HTTPException(422, result["error"])
        async with worker.lock:
            await owned(db, user, application_id)
            version = ModelVersion(
                application_id=application_id,
                created_at=utc_now(),
                evaluation=result["evaluation"],
                artifact=result["model"],
                cursor=datetime.fromisoformat(rows[-1]["at"]),
            )
            db.add(version)
            await db.flush()
            db.add(
                AuditLog(
                    user_id=user.id,
                    entity_type="ml_models",
                    entity_id=version.id,
                    action="train_model",
                    timestamp=utc_now(),
                )
            )
            await db.commit()
            worker.errors.pop(application_id, None)
            return version
    finally:
        worker.training = None


@router.get("/anomalies", response_model=list[Finding])
async def anomalies(
    application_id: BoundedId, user: CurrentUser, db: Database, before_id: BoundedId | None = None
):
    await owned(db, user, application_id)
    query = select(Anomaly).where(Anomaly.application_id == application_id)
    if before_id:
        query = query.where(Anomaly.id < before_id)
    return (await db.scalars(query.order_by(Anomaly.id.desc()).limit(30))).all()
