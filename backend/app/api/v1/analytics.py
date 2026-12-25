from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from app.api.dependencies import CurrentUser, Database
from app.api.v1.logs import BoundedId
from app.core.security import utc_now
from app.services.analytics import report, window
from app.services.applications import owned
from app.services.ranking import MAX_K
from app.services.ranking_queries import Metric, rankings

router = APIRouter(prefix="/api/v1/analytics", tags=["Analytics"])


def endpoint(section: str):
    async def read(
        user: CurrentUser,
        db: Database,
        application_id: BoundedId | None = None,
        days: Annotated[int, Query(ge=1, le=366)] = 7,
        start: date | None = None,
        end: date | None = None,
    ):
        """Aggregate stored events by inclusive IST calendar dates. Custom dates override days."""
        period = window(days, start, end)
        # SQLite SAVEPOINT starts a read snapshot even with legacy sqlite3 transaction mode.
        async with db.begin_nested():
            return await report(db, user.id, application_id, period, section)

    return read


for section in ("overview", "top-errors", "trends", "latency", "services"):
    router.add_api_route(
        "/" + section, endpoint(section), methods=["GET"], name="analytics_" + section
    )


@router.get("/rankings")
async def ranked(
    user: CurrentUser,
    db: Database,
    application_id: BoundedId | None = None,
    metric: Metric = "errors",
    k: Annotated[int, Query(ge=1, le=MAX_K)] = 5,
    minutes: int | None = None,
    start: date | None = None,
    end: date | None = None,
):
    """Rank by rolling minutes (default 60) or a pair of inclusive IST calendar dates."""
    calendar = start is not None or end is not None
    if calendar:
        if minutes is not None:
            raise HTTPException(422, "Choose rolling minutes or calendar dates.")
        period = window(1, start, end)
        lower, upper = period.start, period.end
    else:
        if minutes is None:
            minutes = 60
        if minutes not in (5, 15, 60, 1440, 10080):
            raise HTTPException(422, "Unsupported rolling duration.")
        upper = utc_now()
        lower = upper - timedelta(minutes=minutes)
    async with db.begin_nested():
        if application_id is not None:
            await owned(db, user, application_id)
        return await rankings(db, user.id, application_id, metric, lower, upper, k, calendar)
