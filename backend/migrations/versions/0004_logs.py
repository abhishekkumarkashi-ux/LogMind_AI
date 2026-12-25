"""Persist sanitized events and their pending processing markers."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade() -> None:
    op.create_table(
        "logs",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("event_id", sa.String, nullable=False),
        sa.Column(
            "application_id",
            sa.Integer,
            sa.ForeignKey("applications.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("service_id", sa.Integer, sa.ForeignKey("services.id", ondelete="SET NULL")),
        sa.Column("timestamp", sa.DateTime, nullable=False),
        sa.Column("received_at", sa.DateTime, nullable=False),
        sa.Column("level", sa.String, nullable=False),
        sa.Column("message", sa.String, nullable=False),
        sa.Column("environment", sa.String, nullable=False),
        *(
            sa.Column(name, sa.String)
            for name in (
                "service",
                "normalized_message",
                "error_type",
                "fingerprint",
                "source",
                "request_id",
                "trace_id",
                "span_id",
                "stack_trace",
            )
        ),
        sa.Column("response_time_ms", sa.Float),
        sa.Column("status_code", sa.Integer),
        sa.Column("metadata_json", sa.JSON, nullable=False),
        sa.UniqueConstraint("application_id", "event_id"),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_logs_service_id", "logs", ["service_id"])
    op.create_index("ix_logs_recent", "logs", ["application_id", "id"])
    op.create_index("ix_logs_time", "logs", ["application_id", "timestamp", "id"])
    op.create_index("ix_logs_errors", "logs", ["application_id", "fingerprint", "timestamp"])
    op.create_table(
        "pending_logs",
        sa.Column(
            "log_id", sa.Integer, sa.ForeignKey("logs.id", ondelete="CASCADE"), primary_key=True
        ),
    )


def downgrade() -> None:
    op.drop_table("pending_logs")
    op.drop_table("logs")
