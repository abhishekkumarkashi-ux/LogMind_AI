from datetime import datetime, timedelta

from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.security import utc_now
from app.models.auth import Base


class Monitored:
    created_at: Mapped[datetime] = mapped_column(default=utc_now)
    last_seen_at: Mapped[datetime | None]

    @property
    def status(self) -> str:
        if not self.last_seen_at:
            return "waiting"
        return "connected" if utc_now() - self.last_seen_at <= timedelta(seconds=90) else "stale"


class Application(Monitored, Base):
    __tablename__ = "applications"
    __table_args__ = (
        UniqueConstraint("owner_id", "name", "environment"),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str]
    environment: Mapped[str]
    description: Mapped[str]
    language: Mapped[str]
    framework: Mapped[str]
    updated_at: Mapped[datetime] = mapped_column(default=utc_now)


class Service(Monitored, Base):
    __tablename__ = "services"
    __table_args__ = (
        UniqueConstraint("application_id", "service_name"),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    service_name: Mapped[str]
    service_type: Mapped[str]
    version: Mapped[str]


class ApiKey(Base):
    __tablename__ = "api_keys"
    __table_args__ = {"sqlite_autoincrement": True}

    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), index=True
    )
    key_name: Mapped[str]
    key_prefix: Mapped[str]
    key_hash: Mapped[str] = mapped_column(unique=True)
    created_at: Mapped[datetime] = mapped_column(default=utc_now)
    expires_at: Mapped[datetime]
    last_used_at: Mapped[datetime | None]
    revoked_at: Mapped[datetime | None]

    @property
    def status(self) -> str:
        if self.revoked_at:
            return "revoked"
        return "expired" if self.expires_at <= utc_now() else "active"
