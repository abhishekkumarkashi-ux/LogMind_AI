from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.dependencies import CurrentUser, Database
from app.api.v1.auth import WRITE_SCHEMA
from app.models.logs import SavedFilter
from app.schemas.explorer import Export, Page, Save, Saved, Search
from app.services import explorer
from app.services.applications import owned

router = APIRouter(prefix="/api/v1/logs", tags=["Log Explorer"])


@router.get("/search")
async def search(filters: Annotated[Search, Query()], user: CurrentUser, db: Database) -> Page:
    if filters.application_id:
        await owned(db, user, filters.application_id)
    return await explorer.search(db, user.id, filters)


@router.get("/export", response_class=StreamingResponse)
async def export(
    filters: Annotated[Export, Query()], user: CurrentUser, db: Database
) -> StreamingResponse:
    if filters.application_id:
        await owned(db, user, filters.application_id)
    query = await explorer.export_query(db, user.id, filters)
    return StreamingResponse(
        explorer.download(db, query, filters.format),
        media_type="text/csv" if filters.format == "csv" else "application/json",
        headers={
            "Content-Disposition": f'attachment; filename="logmind-logs.{filters.format}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/filters", response_model=list[Saved])
async def saved(user: CurrentUser, db: Database):
    return (
        await db.scalars(
            select(SavedFilter)
            .where(SavedFilter.user_id == user.id)
            .order_by(SavedFilter.id.desc())
            .limit(50)
        )
    ).all()


@router.post("/filters", response_model=Saved, status_code=201, openapi_extra=WRITE_SCHEMA)
async def save(data: Save, user: CurrentUser, db: Database) -> SavedFilter:
    if data.filters.application_id:
        await owned(db, user, data.filters.application_id)
    if await db.scalar(
        select(SavedFilter.id).where(SavedFilter.user_id == user.id).offset(49).limit(1)
    ):
        raise HTTPException(409, "Remove a saved filter before adding another.")
    item = SavedFilter(
        name=data.name,
        user_id=user.id,
        application_id=data.filters.application_id,
        filters=data.filters.model_dump(mode="json", exclude_none=True),
    )
    db.add(item)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            409, "Choose a unique filter name for an existing application."
        ) from exc
    return item


@router.delete("/filters/{filter_id}", status_code=204, openapi_extra=WRITE_SCHEMA)
async def remove(
    filter_id: Annotated[int, Path(gt=0, le=9223372036854775807)], user: CurrentUser, db: Database
) -> None:
    item = await db.scalar(
        select(SavedFilter).where(SavedFilter.id == filter_id, SavedFilter.user_id == user.id)
    )
    if not item:
        raise HTTPException(404, "Saved filter not found.")
    await db.delete(item)
    await db.commit()
