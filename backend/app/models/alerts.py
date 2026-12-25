from datetime import datetime

from sqlalchemy import ForeignKey, Index, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.security import utc_now
from app.models.auth import Base


class AlertRule(Base):
    __tablename__ = "alert_rules"
    __table_args__ = (
        UniqueConstraint("application_id", "rule_name"),
        {"sqlite_autoincrement": True},
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    rule_name: Mapped[str]
    metric: Mapped[str]
    operator: Mapped[str]
    threshold: Mapped[float]
    time_window_seconds: Mapped[int]
    cooldown_seconds: Mapped[int]
    severity: Mapped[str]
    enabled: Mapped[bool]
    created_at: Mapped[datetime] = mapped_column(default=utc_now)
    last_triggered_at: Mapped[datetime | None]
    in_breach: Mapped[bool] = mapped_column(default=False)


class Alert(Base):
    __tablename__ = "alerts"
    __table_args__ = (
        Index("ix_alerts_app", "application_id", "id"),
        Index("uq_alert_active", "rule_id", unique=True, sqlite_where=text("status != 'RESOLVED'")),
        {"sqlite_autoincrement": True},
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    rule_id: Mapped[int] = mapped_column(ForeignKey("alert_rules.id", ondelete="CASCADE"))
    severity: Mapped[str]
    message: Mapped[str]
    status: Mapped[str]
    triggered_at: Mapped[datetime]
    acknowledged_at: Mapped[datetime | None]
    resolved_at: Mapped[datetime | None]


class AlertEvent(Base):
    __tablename__ = "alert_events"
    __table_args__ = (
        Index("ix_alert_events_app", "application_id", "id"),
        Index("ix_alert_events_alert", "alert_id", "id"),
        {"sqlite_autoincrement": True},
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    alert_id: Mapped[int] = mapped_column(ForeignKey("alerts.id", ondelete="CASCADE"))
    kind: Mapped[str]
    severity: Mapped[str]
    message: Mapped[str]
    created_at: Mapped[datetime]
