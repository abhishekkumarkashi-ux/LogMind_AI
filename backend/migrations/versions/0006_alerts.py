"""Persist alert rules, grouped episodes and notification history."""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"


def application():
    return sa.Column(
        "application_id",
        sa.Integer,
        sa.ForeignKey("applications.id", ondelete="CASCADE"),
        nullable=False,
    )


def upgrade():
    op.create_table(
        "alert_rules",
        sa.Column("id", sa.Integer, primary_key=True),
        application(),
        sa.Column("rule_name", sa.String, nullable=False),
        sa.Column("metric", sa.String, nullable=False),
        sa.Column("operator", sa.String, nullable=False),
        sa.Column("threshold", sa.Float, nullable=False),
        sa.Column("time_window_seconds", sa.Integer, nullable=False),
        sa.Column("cooldown_seconds", sa.Integer, nullable=False),
        sa.Column("severity", sa.String, nullable=False),
        sa.Column("enabled", sa.Boolean, nullable=False),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("last_triggered_at", sa.DateTime),
        sa.Column("in_breach", sa.Boolean, nullable=False),
        sa.UniqueConstraint("application_id", "rule_name"),
        sqlite_autoincrement=True,
    )
    op.create_table(
        "alerts",
        sa.Column("id", sa.Integer, primary_key=True),
        application(),
        sa.Column(
            "rule_id",
            sa.Integer,
            sa.ForeignKey("alert_rules.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("severity", sa.String, nullable=False),
        sa.Column("message", sa.String, nullable=False),
        sa.Column("status", sa.String, nullable=False),
        sa.Column("triggered_at", sa.DateTime, nullable=False),
        sa.Column("acknowledged_at", sa.DateTime),
        sa.Column("resolved_at", sa.DateTime),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_alerts_app", "alerts", ["application_id", "id"])
    op.create_index(
        "uq_alert_active",
        "alerts",
        ["rule_id"],
        unique=True,
        sqlite_where=sa.text("status != 'RESOLVED'"),
    )
    op.create_table(
        "alert_events",
        sa.Column("id", sa.Integer, primary_key=True),
        application(),
        sa.Column(
            "alert_id", sa.Integer, sa.ForeignKey("alerts.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("kind", sa.String, nullable=False),
        sa.Column("severity", sa.String, nullable=False),
        sa.Column("message", sa.String, nullable=False),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_alert_events_app", "alert_events", ["application_id", "id"])
    op.create_index("ix_alert_events_alert", "alert_events", ["alert_id", "id"])


def downgrade():
    for table in ("alert_events", "alerts", "alert_rules"):
        op.drop_table(table)
