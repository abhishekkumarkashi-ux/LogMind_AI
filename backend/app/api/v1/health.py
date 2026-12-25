import logging
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError

router = APIRouter(tags=["Health"])
logger = logging.getLogger(__name__)


class Health(BaseModel):
    status: Literal["ok", "ready", "unavailable"]
    checked_at: datetime


class Readiness(Health):
    revision: str | None = None
    journal: str | None = None
    foreign_keys: bool | None = None
    fts5: bool | None = None
    installed_at: datetime | None = None


@router.get("/health")
def health(response: Response) -> Health:
    response.headers["Cache-Control"] = "no-store"
    return Health(status="ok", checked_at=datetime.now(UTC))


@router.get("/health/ready", responses={503: {"model": Readiness}})
async def ready(request: Request, response: Response) -> Readiness:
    response.headers["Cache-Control"] = "no-store"
    result = Readiness(status="unavailable", checked_at=datetime.now(UTC))
    try:
        async with request.app.state.engine.connect() as conn:
            result.journal = (await conn.exec_driver_sql("PRAGMA journal_mode")).scalar_one()
            result.foreign_keys = bool((await conn.exec_driver_sql("PRAGMA foreign_keys")).scalar())
            result.fts5 = bool(
                (
                    await conn.exec_driver_sql(
                        "SELECT EXISTS(SELECT 1 FROM pragma_module_list WHERE name='fts5')"
                    )
                ).scalar()
            )
            result.revision = (
                await conn.exec_driver_sql("SELECT version_num FROM alembic_version")
            ).scalar_one()
            created = (
                await conn.exec_driver_sql("SELECT created_at FROM installation WHERE id=1")
            ).scalar_one()
            result.installed_at = datetime.fromisoformat(created).replace(tzinfo=UTC)
            if (
                result.revision == request.app.state.head
                and result.journal == "wal"
                and result.foreign_keys
            ):
                result.status = "ready"
    except (SQLAlchemyError, ValueError, TypeError):
        logger.exception("Readiness probe failed")
    if result.status != "ready":
        response.status_code = 503
    return result
