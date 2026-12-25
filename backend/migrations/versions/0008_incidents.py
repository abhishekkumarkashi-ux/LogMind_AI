"""Add incidents, scoped evidence links, and immutable incident event history."""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"


def application():
    return sa.Column(
        "application_id",
        sa.Integer,
        sa.ForeignKey("applications.id", ondelete="CASCADE"),
        nullable=False,
    )


def upgrade():
    op.create_table(
        "incidents",
        sa.Column("id", sa.Integer, primary_key=True),
        application(),
        sa.Column("service_id", sa.Integer, sa.ForeignKey("services.id", ondelete="SET NULL")),
        sa.Column("title", sa.String, nullable=False),
        sa.Column("summary", sa.String, nullable=False, server_default=""),
        sa.Column("severity", sa.String, nullable=False),
        sa.Column("status", sa.String, nullable=False),
        sa.Column("root_cause", sa.String),
        sa.Column("resolution", sa.String),
        sa.Column("solution_verified", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("verified_by_id", sa.Integer, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("verified_at", sa.DateTime),
        sa.Column("created_by_id", sa.Integer, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("updated_at", sa.DateTime, nullable=False),
        sa.Column("resolved_at", sa.DateTime),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_incidents_app_id", "incidents", ["application_id", "id"])
    op.create_index("ix_incidents_app_status", "incidents", ["application_id", "status"])

    op.create_table(
        "incident_evidence",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "incident_id",
            sa.Integer,
            sa.ForeignKey("incidents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        application(),
        sa.Column("kind", sa.String, nullable=False),
        sa.Column("ref_id", sa.Integer, nullable=False),
        sa.Column("snapshot", sa.JSON, nullable=False),
        sa.Column("note", sa.String, nullable=False, server_default=""),
        sa.Column("added_by_id", sa.Integer, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.UniqueConstraint("incident_id", "kind", "ref_id"),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_incident_evidence_incident", "incident_evidence", ["incident_id", "id"])

    op.create_table(
        "incident_events",
        sa.Column("id", sa.Integer, primary_key=True),
        application(),
        sa.Column(
            "incident_id",
            sa.Integer,
            sa.ForeignKey("incidents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String, nullable=False),
        sa.Column("severity", sa.String, nullable=False),
        sa.Column("message", sa.String, nullable=False),
        sa.Column("actor_id", sa.Integer, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_incident_events_app", "incident_events", ["application_id", "id"])
    op.create_index("ix_incident_events_incident", "incident_events", ["incident_id", "id"])


def downgrade():
    op.drop_table("incident_events")
    op.drop_table("incident_evidence")
    op.drop_table("incidents")
