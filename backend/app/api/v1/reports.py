from datetime import date
from typing import Literal

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.api.dependencies import CurrentUser, Database
from app.api.v1.applications import ResourceId, Writer
from app.api.v1.auth import WRITE_SCHEMA
from app.api.v1.logs import BoundedId
from app.core.security import utc_now
from app.models.auth import AuditLog
from app.models.reports import ReportSchedule
from app.schemas.applications import Input, Timestamp
from app.services.applications import owned
from app.services.reports import (
    build_report,
    next_period_start,
    render_csv,
    render_json,
    render_pdf,
)

router = APIRouter(prefix="/api/v1/reports", tags=["Reports"])

Period = Literal["daily", "weekly", "monthly"]
ExportFormat = Literal["pdf", "json", "csv"]


class ScheduleInput(Input):
    name: str = Field(min_length=1, max_length=80)
    application_id: int | None = Field(default=None, gt=0, le=9223372036854775807)
    period: Period = "weekly"
    format: ExportFormat = "pdf"
    enabled: bool = True

    @field_validator("name")
    @classmethod
    def trim_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Enter a schedule name.")
        return cleaned


class ScheduleView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    application_id: int | None
    name: str
    period: Period
    format: ExportFormat
    enabled: bool
    created_at: Timestamp
    last_run_at: Timestamp | None
    next_run_at: Timestamp
    snapshot_at: Timestamp | None


@router.get("/preview")
async def preview(
    db: Database,
    user: CurrentUser,
    application_id: BoundedId | None = None,
    period: Period | None = None,
    start: date | None = None,
    end: date | None = None,
):
    return await build_report(db, user.id, application_id, period, start, end)


@router.get("/export")
async def export_report(
    db: Database,
    user: CurrentUser,
    format: ExportFormat = "json",
    application_id: BoundedId | None = None,
    period: Period | None = None,
    start: date | None = None,
    end: date | None = None,
):
    report = await build_report(db, user.id, application_id, period, start, end)
    return download(report, format)


def download(report, format):
    if format == "json":
        payload, media = render_json(report), "application/json"
    elif format == "csv":
        payload, media = render_csv(report), "text/csv; charset=utf-8"
    else:
        payload, media = render_pdf(report), "application/pdf"
    return Response(
        content=payload,
        media_type=media,
        headers={
            "Content-Disposition": f'attachment; filename="logmind-report.{format}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


@router.get("/schedules/{schedule_id}/latest")
async def latest(schedule_id: ResourceId, db: Database, user: CurrentUser):
    row = (
        await db.execute(
            select(ReportSchedule.snapshot, ReportSchedule.format).where(
                ReportSchedule.owner_id == user.id, ReportSchedule.id == schedule_id
            )
        )
    ).first()
    if not row or not row.snapshot:
        raise HTTPException(404, "No saved report.")
    return download(row.snapshot, row.format)


@router.get("/schedules", response_model=list[ScheduleView])
async def list_schedules(db: Database, user: CurrentUser):
    return (
        await db.scalars(
            select(ReportSchedule)
            .where(ReportSchedule.owner_id == user.id)
            .order_by(ReportSchedule.id.desc())
            .limit(50)
        )
    ).all()


@router.post("/schedules", response_model=ScheduleView, status_code=201, openapi_extra=WRITE_SCHEMA)
async def create_schedule(data: ScheduleInput, db: Database, user: Writer):
    if data.application_id is not None:
        await owned(db, user, data.application_id)
    count = await db.scalar(
        select(func.count()).select_from(ReportSchedule).where(ReportSchedule.owner_id == user.id)
    )
    if count >= 50:
        raise HTTPException(409, "Schedule limit reached (50 per account).")
    now = utc_now()
    schedule = ReportSchedule(
        owner_id=user.id,
        application_id=data.application_id,
        name=data.name,
        period=data.period,
        format=data.format,
        enabled=data.enabled,
        created_at=now,
        next_run_at=next_period_start(now, data.period),
    )
    db.add(schedule)
    try:
        await db.flush()
        db.add(
            AuditLog(
                user_id=user.id,
                entity_type="report_schedules",
                entity_id=schedule.id,
                action="create_report_schedule",
                timestamp=now,
            )
        )
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(409, "Schedule name already in use.") from exc
    return schedule


@router.patch("/schedules/{schedule_id}", response_model=ScheduleView, openapi_extra=WRITE_SCHEMA)
async def update_schedule(schedule_id: ResourceId, data: ScheduleInput, db: Database, user: Writer):
    schedule = await db.scalar(
        select(ReportSchedule).where(
            ReportSchedule.id == schedule_id, ReportSchedule.owner_id == user.id
        )
    )
    if not schedule:
        raise HTTPException(404, "Schedule not found.")
    if data.application_id is not None:
        await owned(db, user, data.application_id)
    now = utc_now()
    if (schedule.application_id, schedule.period) != (data.application_id, data.period):
        schedule.snapshot = None
        schedule.snapshot_at = None
        schedule.last_run_at = None
    schedule.name = data.name
    schedule.application_id = data.application_id
    schedule.period = data.period
    schedule.format = data.format
    schedule.enabled = data.enabled
    schedule.next_run_at = next_period_start(now, data.period)
    try:
        db.add(
            AuditLog(
                user_id=user.id,
                entity_type="report_schedules",
                entity_id=schedule.id,
                action="update_report_schedule",
                timestamp=now,
            )
        )
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(409, "Schedule name already in use.") from exc
    return schedule


@router.delete("/schedules/{schedule_id}", status_code=204, openapi_extra=WRITE_SCHEMA)
async def delete_schedule(schedule_id: ResourceId, db: Database, user: Writer):
    schedule = await db.scalar(
        select(ReportSchedule).where(
            ReportSchedule.id == schedule_id, ReportSchedule.owner_id == user.id
        )
    )
    if not schedule:
        raise HTTPException(404, "Schedule not found.")
    await db.delete(schedule)
    db.add(
        AuditLog(
            user_id=user.id,
            entity_type="report_schedules",
            entity_id=schedule_id,
            action="delete_report_schedule",
            timestamp=utc_now(),
        )
    )
    await db.commit()


@router.post("/schedules/{schedule_id}/run", openapi_extra=WRITE_SCHEMA)
async def run_schedule(schedule_id: ResourceId, db: Database, user: Writer):
    schedule = await db.scalar(
        select(ReportSchedule).where(
            ReportSchedule.id == schedule_id, ReportSchedule.owner_id == user.id
        )
    )
    if not schedule:
        raise HTTPException(404, "Schedule not found.")
    now = utc_now()
    report = await build_report(db, user.id, schedule.application_id, schedule.period, None, None)
    schedule.snapshot = report
    schedule.snapshot_at = now
    schedule.last_run_at = now
    schedule.next_run_at = next_period_start(now, schedule.period)
    db.add(
        AuditLog(
            user_id=user.id,
            entity_type="report_schedules",
            entity_id=schedule.id,
            action="run_report_schedule",
            timestamp=now,
        )
    )
    await db.commit()
    return {
        "schedule": ScheduleView.model_validate(schedule),
        "report": report,
    }
