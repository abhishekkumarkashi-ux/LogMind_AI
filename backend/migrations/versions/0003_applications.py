"""Owner-scoped applications, services and credentials."""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"


def child_link() -> sa.Column:
    return sa.Column(
        "application_id",
        sa.Integer,
        sa.ForeignKey("applications.id", ondelete="CASCADE"),
        nullable=False,
    )


def upgrade() -> None:
    op.create_table(
        "applications",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "owner_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        *(
            sa.Column(field, sa.String, nullable=False)
            for field in ("name", "environment", "description", "language", "framework")
        ),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("updated_at", sa.DateTime, nullable=False),
        sa.Column("last_seen_at", sa.DateTime),
        sa.UniqueConstraint("owner_id", "name", "environment"),
        sqlite_autoincrement=True,
    )
    op.create_table(
        "services",
        sa.Column("id", sa.Integer, primary_key=True),
        child_link(),
        *(
            sa.Column(field, sa.String, nullable=False)
            for field in ("service_name", "service_type", "version")
        ),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("last_seen_at", sa.DateTime),
        sa.UniqueConstraint("application_id", "service_name"),
        sqlite_autoincrement=True,
    )
    op.create_table(
        "api_keys",
        sa.Column("id", sa.Integer, primary_key=True),
        child_link(),
        sa.Column("key_name", sa.String, nullable=False),
        sa.Column("key_prefix", sa.String, nullable=False),
        sa.Column("key_hash", sa.String, unique=True, nullable=False),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("expires_at", sa.DateTime, nullable=False),
        sa.Column("last_used_at", sa.DateTime),
        sa.Column("revoked_at", sa.DateTime),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_api_keys_application_id", "api_keys", ["application_id"])


def downgrade() -> None:
    op.drop_table("api_keys")
    op.drop_table("services")
    op.drop_table("applications")
