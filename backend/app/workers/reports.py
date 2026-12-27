"""One local scheduler. Missed runs coalesce into the latest complete IST period."""

import asyncio
import logging
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import utc_now
from app.models.auth import AuditLog, Role, User
from app.models.reports import ReportSchedule
from app.services.reports import IST, build_report, next_period_start

logger = logging.getLogger(__name__)


def completed_period(now, period):
    today = (now + IST.utcoffset(None)).date()
    if period == "monthly":
        end = today.replace(day=1) - timedelta(days=1)
        return end.replace(day=1), end
    if period == "weekly":
        end = today - timedelta(days=today.weekday() + 1)
        return end - timedelta(days=6), end
    yesterday = today - timedelta(days=1)
    return yesterday, yesterday


async def scan(engine, now):
    s = ReportSchedule
    due = (
        select(s)
        .join(User, User.id == s.owner_id)
        .where(s.enabled, s.next_run_at <= now, User.is_active, User.role != Role.viewer)
    )
    async with AsyncSession(engine) as db:
        ids = (
            await db.scalars(due.with_only_columns(s.id).order_by(s.next_run_at).limit(50))
        ).all()
    for ident in ids:
        try:
            async with AsyncSession(engine) as db:
                row = await db.scalar(due.where(s.id == ident))
                if row is None:
                    continue
                start, end = completed_period(now, row.period)
                report = await build_report(db, row.owner_id, row.application_id, None, start, end)
                report["period"] = row.period
                changed = await db.execute(
                    update(s)
                    .where(
                        s.id == ident,
                        s.enabled,
                        s.next_run_at == row.next_run_at,
                        s.period == row.period,
                        s.application_id == row.application_id,
                        s.format == row.format,
                    )
                    .values(
                        snapshot=report,
                        snapshot_at=now,
                        last_run_at=now,
                        next_run_at=next_period_start(now, row.period),
                    )
                )
                if changed.rowcount:
                    db.add(
                        AuditLog(
                            user_id=row.owner_id,
                            entity_type="report_schedules",
                            entity_id=ident,
                            action="automatic_report",
                            timestamp=now,
                        )
                    )
                    await db.commit()
        except Exception as exc:
            logger.warning("Schedule %s deferred (%s)", ident, type(exc).__name__)


async def run(engine, stop):
    while not stop.is_set():
        try:
            await scan(engine, utc_now())
        except Exception as exc:
            logger.warning("Report scan deferred (%s)", type(exc).__name__)
        try:
            await asyncio.wait_for(stop.wait(), 30)
        except TimeoutError:
            pass
