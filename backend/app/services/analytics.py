from dataclasses import dataclass
from datetime import date, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import utc_now
from app.models.applications import Application, Service
from app.models.logs import Log

IST = timedelta(minutes=330)
ERROR = Log.level.in_(("ERROR", "CRITICAL"))


async def latency_p95(db: AsyncSession, scope, samples: int) -> float | None:
    """Fetch only the nearest-rank percentile, excluding missing measurements."""
    if not samples:
        return None
    rank = (95 * samples + 99) // 100
    return await db.scalar(
        select(Log.response_time_ms)
        .where(*scope, Log.response_time_ms.is_not(None))
        .order_by(Log.response_time_ms)
        .offset(rank - 1)
        .limit(1)
    )


@dataclass
class Window:
    start: datetime
    end: datetime
    hours: int

    @property
    def step(self):
        return timedelta(hours=self.hours)

    @property
    def key(self):
        return "%Y-%m-%d %H:00" if self.hours == 1 else "%Y-%m-%d"


def window(days: int, start: date | None, end: date | None) -> Window:
    if start is None and end is None:
        end = (utc_now() + IST).date()
        start = end - timedelta(days=days - 1)
    if (
        not start
        or not end
        or start.year < 1970
        or end.year > 9998
        or not 0 <= (end - start).days < 366
    ):
        raise HTTPException(422, "Choose both dates, in order, up to 366 days from 1970.")
    return Window(
        datetime.combine(start, datetime.min.time()) - IST,
        datetime.combine(end, datetime.min.time()) - IST + timedelta(days=1),
        1 if start == end else 24,
    )


def mean(total, samples):
    return round(total / samples, 3) if samples else None


async def trends(db, scope, period):
    # Truncate fractional seconds before strftime so 23:59:59.999999 stays on its day.
    bucket = func.strftime(period.key, func.substr(Log.timestamp, 1, 19), "+330 minutes")
    query = (
        select(
            bucket,
            Log.level,
            func.count(),
            func.count(Log.response_time_ms),
            func.sum(Log.response_time_ms),
        )
        .where(*scope)
        .group_by(bucket, Log.level)
    )
    levels = dict.fromkeys(("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"), 0)
    points = {}
    instant = period.start
    while instant < period.end:
        key = (instant + IST).strftime(period.key)
        points[key] = dict(time=key, total=0, errors=0, warnings=0, samples=0, ms=0)
        instant += period.step
    for key, level, count, samples, ms in await db.execute(query):
        point = points[key]
        levels[level] += count
        point["total"] += count
        if level in ("ERROR", "CRITICAL"):
            point["errors"] += count
        if level == "WARNING":
            point["warnings"] += count
        point["samples"] += samples
        point["ms"] += ms or 0
    samples = sum(p["samples"] for p in points.values())
    average = mean(sum(p["ms"] for p in points.values()), samples)
    for point in points.values():
        point["average_ms"] = mean(point.pop("ms"), point["samples"])
    return list(points.values()), levels, samples, average


async def top_errors(db, scope):
    # Use a representative row to avoid grouping on full message text.
    groups = (
        select(Log.fingerprint, func.count().label("count"), func.max(Log.id).label("latest"))
        .where(*scope, ERROR, Log.fingerprint.is_not(None))
        .group_by(Log.fingerprint)
        .order_by(func.count().desc(), Log.fingerprint)
        .limit(5)
        .subquery()
    )
    query = (
        select(
            groups.c.fingerprint, groups.c.count, func.substr(Log.message, 1, 160).label("message")
        )
        .join(Log, Log.id == groups.c.latest)
        .order_by(groups.c.count.desc(), groups.c.fingerprint)
    )
    return [dict(row) for row in (await db.execute(query)).mappings()]


async def health(db, apps, scope):
    result = {}
    for model, field, name, key in [
        (Application, Log.application_id, Application.name, "applications"),
        (Service, Log.service_id, Service.service_name, "services"),
    ]:
        stats = (
            select(
                field.label("id"),
                func.count().label("total"),
                func.count().filter(ERROR).label("errors"),
                func.avg(Log.response_time_ms).label("average_ms"),
            )
            .where(*scope)
            .group_by(field)
            .subquery()
        )
        app_id = Application.id if model == Application else Service.application_id
        query = (
            select(model, stats.c.total, stats.c.errors, stats.c.average_ms)
            .outerjoin(stats, model.id == stats.c.id)
            .where(app_id.in_(apps))
            .order_by(stats.c.errors.desc(), name, model.id)
        )
        rows = []
        for item, total, errors, avg in await db.execute(query):
            rows.append(
                dict(
                    id=item.id,
                    application_id=item.id if model == Application else item.application_id,
                    name=getattr(item, name.key),
                    status=item.status,
                    total=total or 0,
                    errors=errors or 0,
                    environment=getattr(item, "environment", None),
                    average_ms=round(avg, 3) if avg is not None else None,
                )
            )
        result[key] = rows
    return result


async def report(db: AsyncSession, owner: int, app_id: int | None, period: Window, section: str):
    apps = select(Application.id).where(Application.owner_id == owner)
    if app_id is not None:
        apps = apps.where(Application.id == app_id)
        if await db.scalar(apps) is None:
            raise HTTPException(404, "Application not found.")
    scope = [
        Log.application_id.in_(apps),
        Log.timestamp >= period.start,
        Log.timestamp < period.end,
    ]
    if section == "top-errors":
        return await top_errors(db, scope)
    if section == "services":
        return await health(db, apps, scope)
    points, levels, samples, average = await trends(db, scope, period)
    if section == "trends":
        return points
    p95 = await latency_p95(db, scope, samples)
    latency = dict(samples=samples, average_ms=average, p95_ms=p95)
    if section == "latency":
        return latency
    total = sum(levels.values())
    errors = levels["ERROR"] + levels["CRITICAL"]
    prior = select(func.count(), func.count().filter(ERROR)).where(
        Log.application_id.in_(apps),
        Log.timestamp >= period.start - (period.end - period.start),
        Log.timestamp < period.start,
    )
    previous, prior_errors = (await db.execute(prior)).one()
    inventory = await health(db, apps, scope)
    return dict(
        start=(period.start + IST).date(),
        end=(period.end + IST - timedelta(days=1)).date(),
        total=total,
        errors=errors,
        error_rate=mean(100 * errors, total),
        previous_total=previous,
        previous_errors=prior_errors,
        levels=levels,
        trends=points,
        latency=latency,
        top_errors=await top_errors(db, scope),
        active=sum(a["status"] == "connected" for a in inventory["applications"]),
        **inventory,
    )
