from datetime import datetime

from sqlalchemy import JSON, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.auth import Base


class Log(Base):
    __tablename__ = "logs"
    __table_args__ = (
        UniqueConstraint("application_id", "event_id"),
        *(
            Index("ix_logs_app_" + name, "application_id", name, "timestamp", "id")
            for name in (
                "trace_id",
                "request_id",
                "level",
                "service",
                "status_code",
                "response_time_ms",
                "environment",
            )
        ),
        Index("ix_logs_recent", "application_id", "id"),
        Index("ix_logs_time", "application_id", "timestamp", "id"),
        Index("ix_logs_errors", "application_id", "fingerprint", "timestamp"),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[str]
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    service_id: Mapped[int | None] = mapped_column(
        ForeignKey("services.id", ondelete="SET NULL"), index=True
    )
    service: Mapped[str | None]
    timestamp: Mapped[datetime]
    received_at: Mapped[datetime]
    level: Mapped[str]
    message: Mapped[str]
    normalized_message: Mapped[str | None]
    error_type: Mapped[str | None]
    fingerprint: Mapped[str | None]
    source: Mapped[str | None]
    environment: Mapped[str]
    request_id: Mapped[str | None]
    trace_id: Mapped[str | None]
    span_id: Mapped[str | None]
    response_time_ms: Mapped[float | None]
    status_code: Mapped[int | None]
    metadata_json: Mapped[dict] = mapped_column(JSON)
    stack_trace: Mapped[str | None]


class PendingLog(Base):
    __tablename__ = "pending_logs"

    log_id: Mapped[int] = mapped_column(ForeignKey("logs.id", ondelete="CASCADE"), primary_key=True)


class SavedFilter(Base):
    __tablename__ = "saved_filters"
    __table_args__ = (UniqueConstraint("user_id", "name"), {"sqlite_autoincrement": True})

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    application_id: Mapped[int | None] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE")
    )
    name: Mapped[str] = mapped_column(String(80))
    filters: Mapped[dict] = mapped_column(JSON)
