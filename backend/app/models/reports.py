from datetime import datetime

from sqlalchemy import JSON, ForeignKey, Index, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.security import utc_now
from app.models.auth import Base


class ReportSchedule(Base):
    __tablename__ = "report_schedules"
    __table_args__ = (
        UniqueConstraint("owner_id", "name"),
        Index("ix_reports_due", "enabled", "next_run_at"),
        Index("ix_report_schedules_owner", "owner_id", "id"),
        {"sqlite_autoincrement": True},
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    application_id: Mapped[int | None] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE")
    )
    name: Mapped[str]
    period: Mapped[str]
    format: Mapped[str]
    enabled: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(default=utc_now)
    last_run_at: Mapped[datetime | None]
    next_run_at: Mapped[datetime]
    snapshot: Mapped[dict | None] = mapped_column(JSON, deferred=True)
    snapshot_at: Mapped[datetime | None]
