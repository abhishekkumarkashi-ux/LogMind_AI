from datetime import UTC, datetime
from typing import Literal

from sqlalchemy import Integer, cast, func, literal, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.applications import Application
from app.models.logs import Log
from app.services.analytics import ERROR
from app.services.ranking import Candidate, Sample, SlidingWindow

Metric = Literal["errors", "applications", "services", "endpoints", "http"]
MAX_EVENTS = 4096


def samples(owner: int, application_id: int | None, metric: Metric, start: datetime, end: datetime):
    conditions = [Application.owner_id == owner, Log.timestamp >= start, Log.timestamp < end]
    if application_id is not None:
        conditions.append(Application.id == application_id)
    app = Log.application_id
    micros = literal(0)
    if metric == "http":
        conditions.append(Log.status_code >= 400)
        app = literal(0)
        key = func.printf("%d", Log.status_code)
    elif metric == "endpoints":
        key = func.json_extract(Log.metadata_json, "$.endpoint")
        conditions.extend(
            [
                Log.response_time_ms.is_not(None),
                func.json_type(Log.metadata_json, "$.endpoint") == "text",
                key.startswith("/"),
                func.length(key) <= 200,
                func.instr(key, "?") == 0,
                func.instr(key, "#") == 0,
                func.instr(key, " ") == 0,
            ]
        )
        micros = cast(func.round(Log.response_time_ms * 1000), Integer)
    else:
        conditions.append(ERROR)
        if metric == "errors":
            app = literal(0)
            key = Log.fingerprint
            conditions.append(key.is_not(None))
        elif metric == "services":
            key = Log.service
            conditions.append(key.is_not(None))
        else:
            key = literal("")
    return (
        select(
            Log.timestamp.label("at"),
            app.label("app"),
            key.label("key"),
            micros.label("micros"),
            Log.id.label("row_id"),
        )
        .select_from(Log)
        .join(Application)
        .where(*conditions)
    )


async def historical(db, source, ends, width, k, latency):
    c = source.subquery().c
    counts = select(*(func.count().filter(c.at >= end - width, c.at < end) for end in ends))
    series = list((await db.execute(counts)).one())
    score = func.avg(c.micros) / 1000.0 if latency else func.count()
    query = (
        select(c.app, c.key, func.count(), score, func.max(c.row_id))
        .where(c.at >= ends[-1] - width)
        .group_by(c.app, c.key)
        .order_by(score.desc(), c.app, c.key)
        .limit(k)
    )
    return [Candidate((a, b), n, s, i) for a, b, n, s, i in await db.execute(query)], series


def rolling(rows, ends, width, k, latency):
    window = SlidingWindow(width)
    index = 0
    series = []
    for end in ends:
        while index < len(rows) and rows[index].at < end:
            row = rows[index]
            window.add(Sample(row.at, (row.app, row.key), row.micros, row.row_id))
            index += 1
        window.advance(end)
        series.append(len(window.events))
    return window.rank(k, latency), series


async def describe(db, groups, metric):
    if not groups:
        return []
    query = (
        select(
            Log.id,
            Application.name,
            Application.environment,
            func.substr(Log.normalized_message, 1, 200),
            Log.error_type,
        )
        .select_from(Log)
        .join(Application)
        .where(Log.id.in_([g.example for g in groups]))
    )
    labels = {
        i: (f"{name} · {env}", message, error)
        for i, name, env, message, error in await db.execute(query)
    }
    items = []
    for group in groups:
        application, key = group.key
        app, message, error = labels[group.example]
        label = key
        if metric == "errors":
            label = f"{error} · {message}" if error else message
        elif metric == "applications":
            label = app
        elif metric == "http":
            label = "HTTP " + key
        items.append(
            dict(
                label=label,
                application=app if application else None,
                application_id=application or None,
                key=key,
                count=group.count,
                average_ms=round(group.score, 3) if metric == "endpoints" else None,
            )
        )
    return items


async def rankings(
    db: AsyncSession,
    owner: int,
    application_id: int | None,
    metric: Metric,
    start: datetime,
    end: datetime,
    k: int,
    calendar: bool,
):
    width = end - start
    # Seven overlapping windows, from the previous period through the current one.
    ends = [start + width * i / 6 for i in range(7)]
    source = samples(owner, application_id, metric, start - width, end)
    latency = metric == "endpoints"
    use_sql = calendar
    if not calendar:
        size = await db.scalar(
            select(func.count()).select_from(source.limit(MAX_EVENTS + 1).subquery())
        )
        use_sql = size > MAX_EVENTS
    if use_sql:
        groups, series = await historical(db, source, ends, width, k, latency)
    else:
        rows = (await db.execute(source.order_by(Log.timestamp, Log.id))).all()
        groups, series = rolling(rows, ends, width, k, latency)
    return dict(
        metric=metric,
        k=k,
        engine="sqlite" if use_sql else "heap",
        start=start.replace(tzinfo=UTC),
        end=end.replace(tzinfo=UTC),
        total=series[-1],
        windows=[
            dict(end=t.replace(tzinfo=UTC), count=n) for t, n in zip(ends, series, strict=True)
        ],
        items=await describe(db, groups, metric),
    )
