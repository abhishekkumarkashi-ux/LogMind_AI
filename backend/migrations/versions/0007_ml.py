"""Versioned local models and application-level anomaly evidence."""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"


def application():
    return sa.Column(
        "application_id",
        sa.Integer,
        sa.ForeignKey("applications.id", ondelete="CASCADE"),
        nullable=False,
    )


def upgrade():
    op.create_table(
        "ml_models",
        sa.Column("id", sa.Integer, primary_key=True),
        application(),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("evaluation", sa.JSON, nullable=False),
        sa.Column("artifact", sa.JSON, nullable=False),
        sa.Column("cursor", sa.DateTime, nullable=False),
        sa.Column("scored", sa.Integer, nullable=False),
        sa.Column("last_score", sa.Float),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_ml_app", "ml_models", ["application_id", "id"])
    op.create_table(
        "anomalies",
        sa.Column("id", sa.Integer, primary_key=True),
        application(),
        sa.Column("service_id", sa.Integer, sa.ForeignKey("services.id", ondelete="SET NULL")),
        sa.Column("detected_at", sa.DateTime, nullable=False),
        sa.Column("window_start", sa.DateTime, nullable=False),
        sa.Column("anomaly_type", sa.String, nullable=False),
        sa.Column("anomaly_score", sa.Float, nullable=False),
        sa.Column("severity", sa.String, nullable=False),
        sa.Column("description", sa.String, nullable=False),
        sa.Column("evidence_json", sa.JSON, nullable=False),
        sa.Column(
            "model_version",
            sa.Integer,
            sa.ForeignKey("ml_models.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("status", sa.String, nullable=False),
        sa.UniqueConstraint("application_id", "window_start"),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_anomaly_app_time", "anomalies", ["application_id", "detected_at"])


def downgrade():
    op.drop_table("anomalies")
    op.drop_table("ml_models")
