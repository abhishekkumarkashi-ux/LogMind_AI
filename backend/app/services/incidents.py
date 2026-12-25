import logging

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import utc_now
from app.models.alerts import Alert
from app.models.applications import Application, Service
from app.models.incidents import Incident, IncidentEvent
from app.models.logs import Log
from app.models.ml import Anomaly
from app.services.log_processing import redact

logger = logging.getLogger(__name__)


def clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    return redact(value)


def scoped(model, user, application_id: int | None = None):
    query = select(model).join(Application).where(Application.owner_id == user.id)
    if application_id is not None:
        query = query.where(Application.id == application_id)
    return query


async def check_service(db: AsyncSession, application_id: int, service_id: int | None) -> None:
    if service_id is None:
        return
    exists = await db.scalar(
        select(Service.id).where(Service.id == service_id, Service.application_id == application_id)
    )
    if not exists:
        raise HTTPException(404, "Service not found in this application.")


async def resolve_evidence(db: AsyncSession, application_id: int, kind: str, ref_id: int) -> dict:
    if kind == "log":
        item = await db.scalar(
            select(Log).where(Log.id == ref_id, Log.application_id == application_id)
        )
        if not item:
            raise HTTPException(404, "Log not found in this application.")
        return {
            "timestamp": item.timestamp.isoformat() + "Z",
            "level": item.level,
            "service": item.service,
            "status_code": item.status_code,
            "response_time_ms": item.response_time_ms,
            "trace_id": item.trace_id,
            "fingerprint": item.fingerprint,
            "message": item.message[:300],
        }
    if kind == "alert":
        item = await db.scalar(
            select(Alert).where(Alert.id == ref_id, Alert.application_id == application_id)
        )
        if not item:
            raise HTTPException(404, "Alert not found in this application.")
        return {
            "triggered_at": item.triggered_at.isoformat() + "Z",
            "severity": item.severity,
            "status": item.status,
            "rule_id": item.rule_id,
            "message": item.message[:300],
        }
    if kind == "anomaly":
        item = await db.scalar(
            select(Anomaly).where(Anomaly.id == ref_id, Anomaly.application_id == application_id)
        )
        if not item:
            raise HTTPException(404, "Anomaly not found in this application.")
        return {
            "window_start": item.window_start.isoformat() + "Z",
            "detected_at": item.detected_at.isoformat() + "Z",
            "severity": item.severity,
            "anomaly_score": round(item.anomaly_score, 4),
            "model_version": item.model_version,
            "description": item.description[:300],
        }
    raise HTTPException(422, "Unsupported evidence kind.")


def record_event(
    db: AsyncSession, incident: Incident, kind: str, message: str, actor_id: int | None
) -> None:
    db.add(
        IncidentEvent(
            application_id=incident.application_id,
            incident_id=incident.id,
            kind=kind,
            severity=incident.severity,
            message=redact(message)[:500],
            actor_id=actor_id,
            created_at=utc_now(),
        )
    )


def notify_incidents(hub, application_id: int) -> None:
    # A failed socket wake-up must never roll back a persisted incident change.
    try:
        hub.incidents(application_id)
    except Exception:
        logger.exception("Incident wake-up failed. History remains available.")
