from collections.abc import Sequence
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query, Request, Security
from fastapi.security import APIKeyHeader
from sqlalchemy import select
from sqlalchemy.orm import load_only

from app.api.dependencies import CurrentUser, Database
from app.models.applications import Application
from app.models.logs import Log
from app.schemas.logs import Batch, Detail, Event, Ingested, Summary
from app.services.applications import owned
from app.services.ingestion import ingest

router = APIRouter(prefix="/api/v1/logs", tags=["Logs"])
Credential = Annotated[str | None, Security(APIKeyHeader(name="X-API-Key", auto_error=False))]
BoundedId = Annotated[int, Query(gt=0, le=9223372036854775807)]


@router.post("")
async def single(data: Event, request: Request, token: Credential) -> Ingested:
    state = request.app.state
    result = await ingest(
        state.engine, state.log_worker, token, [data], state.settings.pending_log_limit
    )
    if result.inserted:
        state.streams.notify(result.application_id)
    return result


@router.post("/bulk")
async def bulk(data: Batch, request: Request, token: Credential) -> Ingested:
    state = request.app.state
    result = await ingest(
        state.engine, state.log_worker, token, data, state.settings.pending_log_limit
    )
    if result.inserted:
        state.streams.notify(result.application_id)
    return result


@router.get("", response_model=list[Summary])
async def recent(
    application_id: BoundedId,
    user: CurrentUser,
    db: Database,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    before_id: BoundedId | None = None,
    after_id: Annotated[int, Query(ge=0, le=9223372036854775807)] | None = None,
    through_id: BoundedId | None = None,
) -> Sequence[Log]:
    app = await owned(db, user, application_id)
    if before_id is not None and after_id is not None:
        raise HTTPException(422, "Choose one cursor direction.")
    query = summaries(app.id)
    if through_id is not None:
        query = query.where(Log.id <= through_id)
    if after_id is not None:
        query = query.where(Log.id > after_id).order_by(Log.id)
    else:
        if before_id is not None:
            query = query.where(Log.id < before_id)
        query = query.order_by(Log.id.desc())
    return (await db.scalars(query.limit(limit))).all()


def summaries(application_id: int):
    return (
        select(Log)
        .options(
            load_only(
                Log.id,
                Log.application_id,
                Log.event_id,
                Log.timestamp,
                Log.received_at,
                Log.level,
                Log.service,
                Log.message,
                Log.fingerprint,
            )
        )
        .where(Log.application_id == application_id)
    )


@router.get("/{log_id:int}", response_model=Detail)
async def details(
    log_id: Annotated[int, Path(gt=0, le=9223372036854775807)], user: CurrentUser, db: Database
) -> Log:
    item = await db.scalar(
        select(Log).join(Application).where(Log.id == log_id, Application.owner_id == user.id)
    )
    if item is None:
        raise HTTPException(404, "Log not found.")
    return item
