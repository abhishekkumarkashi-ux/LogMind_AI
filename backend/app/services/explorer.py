import csv
import io
import json
import re
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import Select, case, func, select, text, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import digest, utc_now
from app.models.applications import Application
from app.models.logs import Log
from app.schemas.explorer import Export, Filters, Page, Result, Search, terms
from app.schemas.logs import Detail

SORTS = {
    "timestamp": Log.timestamp,
    "received_at": Log.received_at,
    "status_code": func.coalesce(Log.status_code, -1),
    "response_time_ms": func.coalesce(Log.response_time_ms, -1),
    "service": func.coalesce(Log.service, ""),
    "level": case(
        {"DEBUG": 0, "INFO": 1, "WARNING": 2, "ERROR": 3, "CRITICAL": 4}, value=Log.level
    ),
}


async def has_index(db: AsyncSession) -> bool:
    return bool(
        await db.scalar(
            text(
                "SELECT EXISTS(SELECT 1 FROM sqlite_master WHERE name='log_messages') "
                "AND EXISTS(SELECT 1 FROM pragma_module_list WHERE name='fts5')"
            )
        )
    )


def naive(value: datetime) -> datetime:
    return value.astimezone(UTC).replace(tzinfo=None)


def filtered(query: Select, f: Filters, owner: int, now: datetime, indexed: bool) -> Select:
    query = query.join(Application, Application.id == Log.application_id).where(
        Application.owner_id == owner
    )
    for field in (
        "application_id",
        "service",
        "level",
        "environment",
        "status_code",
        "request_id",
        "trace_id",
        "fingerprint",
    ):
        value = getattr(f, field)
        if value is not None:
            query = query.where(getattr(Log, field) == value)
    if f.minutes:
        query = query.where(Log.timestamp.between(now - timedelta(minutes=f.minutes), now))
    if f.start:
        query = query.where(Log.timestamp >= naive(f.start))
    if f.end:
        query = query.where(Log.timestamp <= naive(f.end))
    if f.min_ms is not None:
        query = query.where(Log.response_time_ms >= f.min_ms)
    if f.max_ms is not None:
        query = query.where(Log.response_time_ms <= f.max_ms)
    if f.q:
        words = terms(f.q)
        if indexed:
            # The user supplies words, never FTS operators or SQL fragments.
            expression = " AND ".join(f'"{word}"*' for word in words)
            query = query.where(
                text(
                    "logs.id IN (SELECT rowid FROM log_messages WHERE log_messages MATCH :words)"
                ).bindparams(words=expression)
            )
        else:
            for word in words:
                query = query.where(Log.message.icontains(word, autoescape=True))
    column = SORTS[f.sort]
    if f.order == "desc":
        return query.order_by(column.desc(), Log.id.desc())
    return query.order_by(column.asc(), Log.id.asc())


async def search(db: AsyncSession, owner: int, f: Search) -> Page:
    indexed = await has_index(db)
    tag = digest(str(owner) + f.model_dump_json(exclude={"cursor"}))[:16]
    column = SORTS[f.sort]
    boundary = None
    if f.cursor:
        match = re.fullmatch(r"(\d{1,19}):(\d{1,19}):(\d{20}):([a-f0-9]{16})", f.cursor)
        if not match or match[4] != tag:
            raise HTTPException(422, "Cursor does not match these filters.")
        ceiling, last = int(match[1]), int(match[2])
        if not 0 < last <= ceiling <= 9223372036854775807:
            raise HTTPException(422, "Invalid cursor.")
        try:
            now = datetime.strptime(match[3], "%Y%m%d%H%M%S%f")
            if now.year < 1970:
                raise ValueError()
        except ValueError:
            raise HTTPException(422, "Invalid cursor time.") from None
        boundary = await db.scalar(
            select(column)
            .select_from(Log)
            .join(Application)
            .where(Application.owner_id == owner, Log.id == last)
        )
        if boundary is None:
            raise HTTPException(422, "Cursor is no longer valid. Run the search again.")
    else:
        now = utc_now()
        ceiling = (
            await db.scalar(
                select(func.max(Log.id)).join(Application).where(Application.owner_id == owner)
            )
            or 0
        )
    fields = [getattr(Log, name) for name in Result.model_fields if name != "application_name"]
    query = filtered(
        select(*fields, Application.name.label("application_name")).select_from(Log),
        f,
        owner,
        now,
        indexed,
    ).where(Log.id <= ceiling)
    if boundary is not None:
        position = tuple_(column, Log.id)
        query = query.where(
            position > (boundary, last) if f.order == "asc" else position < (boundary, last)
        )
    rows = (await db.execute(query.limit(f.limit + 1))).mappings().all()
    cursor = None
    if len(rows) > f.limit:
        cursor = f"{ceiling}:{rows[f.limit - 1]['id']}:{now:%Y%m%d%H%M%S%f}:{tag}"
    return Page(
        items=[Result.model_validate(row) for row in rows[: f.limit]],
        next_cursor=cursor,
        keywords=terms(f.q or ""),
        engine="fts5" if indexed else "like",
    )


def safe_cell(value: object) -> object:
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, str) and (
        value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n"))
    ):
        return "'" + value
    return value


async def download(db: AsyncSession, query: Select, kind: str) -> AsyncIterator[str]:
    stream = await db.stream(query.execution_options(yield_per=32))
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    try:
        if kind == "csv":
            writer.writerow(["application_name", *Detail.model_fields])
            yield output.getvalue()
        else:
            yield "["
        first = True
        async for log, name in stream:
            record = {
                "application_name": name,
                **Detail.model_validate(log).model_dump(mode="json"),
            }
            if kind == "csv":
                output.seek(0)
                output.truncate()
                writer.writerow([safe_cell(value) for value in record.values()])
                yield output.getvalue()
            else:
                yield ("" if first else ",") + json.dumps(record, ensure_ascii=False)
            first = False
        if kind == "json":
            yield "]"
    finally:
        await stream.close()


async def export_query(db: AsyncSession, owner: int, f: Export) -> Select:
    return filtered(
        select(Log, Application.name).select_from(Log), f, owner, utc_now(), await has_index(db)
    )
