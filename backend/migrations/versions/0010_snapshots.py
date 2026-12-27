"""Retain the latest local report snapshot per schedule."""

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"


def upgrade():
    op.add_column("report_schedules", sa.Column("snapshot", sa.JSON()))
    op.add_column("report_schedules", sa.Column("snapshot_at", sa.DateTime()))
    op.create_index("ix_reports_due", "report_schedules", ["enabled", "next_run_at"])


def downgrade():
    op.drop_index("ix_reports_due", table_name="report_schedules")
    op.drop_column("report_schedules", "snapshot_at")
    op.drop_column("report_schedules", "snapshot")
