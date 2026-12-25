from datetime import datetime

from sqlalchemy import JSON, ForeignKey, Index, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.auth import Base


class ModelVersion(Base):
    __tablename__ = "ml_models"
    __table_args__ = (Index("ix_ml_app", "application_id", "id"), {"sqlite_autoincrement": True})
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    created_at: Mapped[datetime]
    evaluation: Mapped[dict] = mapped_column(JSON)
    artifact: Mapped[dict] = mapped_column(JSON, deferred=True)
    cursor: Mapped[datetime]
    scored: Mapped[int] = mapped_column(default=0)
    last_score: Mapped[float | None]


class Anomaly(Base):
    __tablename__ = "anomalies"
    __table_args__ = (
        UniqueConstraint("application_id", "window_start"),
        Index("ix_anomaly_app_time", "application_id", "detected_at"),
        {"sqlite_autoincrement": True},
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    service_id: Mapped[int | None] = mapped_column(ForeignKey("services.id", ondelete="SET NULL"))
    detected_at: Mapped[datetime]
    window_start: Mapped[datetime]
    anomaly_type: Mapped[str]
    anomaly_score: Mapped[float]
    severity: Mapped[str]
    description: Mapped[str]
    evidence_json: Mapped[dict] = mapped_column(JSON)
    model_version: Mapped[int] = mapped_column(ForeignKey("ml_models.id", ondelete="CASCADE"))
    status: Mapped[str]
