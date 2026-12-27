import asyncio
import logging
from typing import Any

from fastapi import HTTPException
from sqlalchemy import func, insert, select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import OperationalError, TimeoutError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.core.security import utc_now
from app.models.applications import Application, Service
from app.models.logs import Log, PendingLog
from app.schemas.logs import Event, Ingested
from app.services.applications import authorize_key
from app.services.log_processing import redact, sanitize
from app.workers.logs import LogWorker

logger = logging.getLogger(__name__)


def prepare(events: list[Event]) -> dict[str, dict[str, Any]]:
    rows = {}
    received = utc_now()
    for event in events:
        if redact(event.event_id) != event.event_id:
            raise HTTPException(422, "Use a non-sensitive event ID.")
        if event.event_id in rows:
            continue
        values = event.model_dump(exclude={"metadata", "timestamp"})
        row = {
            key: redact(value) if isinstance(value, str) else value for key, value in values.items()
        }
        row.update(
            timestamp=event.timestamp.replace(tzinfo=None),
            received_at=received,
            metadata_json=sanitize(event.metadata),
        )
        rows[event.event_id] = row
    return rows


async def persist(
    db: AsyncSession, token: str | None, rows: dict[str, dict[str, Any]], size: int, limit: int
) -> Ingested:
    # The key update serializes SQLite writers before checking the pending budget.
    app_id = await authorize_key(db, token)
    existing = set(
        await db.scalars(
            select(Log.event_id).where(Log.application_id == app_id, Log.event_id.in_(rows.keys()))
        )
    )
    fresh = [row for key, row in rows.items() if key not in existing]
    ids = []
    if fresh:
        pending = await db.scalar(select(func.count()).select_from(PendingLog))
        if pending + len(fresh) > limit:
            raise HTTPException(
                503, "Log processing backlog full. Retry later.", headers={"Retry-After": "2"}
            )
        env = await db.scalar(select(Application.environment).where(Application.id == app_id))
        names = {row["service"] for row in fresh if row["service"]}
        services = {}
        if names:
            services = dict(
                (
                    await db.execute(
                        select(Service.service_name, Service.id).where(
                            Service.application_id == app_id, Service.service_name.in_(names)
                        )
                    )
                ).all()
            )
            if names != services.keys():
                raise HTTPException(422, "Register each named service in this application first.")
        # Prepared dictionaries belong to this request. Refresh these fields on retry.
        inherited = [row for row in fresh if not row["environment"]]
        environment = redact(env)
        for row in fresh:
            row.update(application_id=app_id, service_id=services.get(row["service"]))
            row["environment"] = row["environment"] or environment
        statement = (
            sqlite_insert(Log.__table__)
            .on_conflict_do_nothing(index_elements=["application_id", "event_id"])
            .returning(Log.id)
        )
        try:
            ids = list(await db.scalars(statement, fresh))
        finally:
            for row in inherited:
                row["environment"] = None
        if ids:
            await db.execute(insert(PendingLog), [{"log_id": key} for key in ids])
    await db.commit()
    return Ingested(application_id=app_id, inserted=len(ids), duplicates=size - len(ids), ids=ids)


async def ingest(
    engine: AsyncEngine, worker: LogWorker, token: str | None, events: list[Event], limit: int
) -> Ingested:
    if not token:
        raise HTTPException(401, "Invalid API key.")
    if worker.closing:
        raise HTTPException(503, "Shutting down.", headers={"Retry-After": "2"})
    rows = await asyncio.to_thread(prepare, events)
    for attempt in range(3):
        try:
            async with AsyncSession(engine) as db:
                result = await persist(db, token, rows, len(events), limit)
                if result.inserted:
                    worker.notify()
                return result
        except (OperationalError, TimeoutError) as exc:
            if attempt == 2 or (
                isinstance(exc, OperationalError) and "locked" not in str(exc.orig).lower()
            ):
                logger.warning("Log storage unavailable (%s)", type(exc).__name__)
                raise HTTPException(
                    503,
                    "Storage unavailable. Retry with the same event IDs.",
                    headers={"Retry-After": "2"},
                ) from None
            await asyncio.sleep(0.05 * (2**attempt))
    raise RuntimeError("Unreachable retry state")
