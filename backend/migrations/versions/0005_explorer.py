"""Owner-specific saved searches and a synchronized message index."""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
COLUMNS = (
    "trace_id",
    "request_id",
    "level",
    "service",
    "status_code",
    "response_time_ms",
    "environment",
)


def upgrade() -> None:
    op.create_table(
        "saved_filters",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "application_id", sa.Integer, sa.ForeignKey("applications.id", ondelete="CASCADE")
        ),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("filters", sa.JSON, nullable=False),
        sa.UniqueConstraint("user_id", "name"),
        sqlite_autoincrement=True,
    )
    for name in COLUMNS:
        op.create_index("ix_logs_app_" + name, "logs", ["application_id", name, "timestamp", "id"])
    if (
        not op.get_bind()
        .exec_driver_sql("SELECT 1 FROM pragma_module_list WHERE name='fts5'")
        .scalar()
    ):
        return
    op.execute("""CREATE VIRTUAL TABLE log_messages USING fts5(
        message, content='logs', content_rowid='id', tokenize='unicode61 remove_diacritics 0')""")
    op.execute("""CREATE TRIGGER log_messages_insert AFTER INSERT ON logs BEGIN
        INSERT INTO log_messages(rowid,message) VALUES(new.id,new.message);
        END""")
    op.execute("""CREATE TRIGGER log_messages_delete AFTER DELETE ON logs BEGIN
        INSERT INTO log_messages(log_messages,rowid,message) VALUES('delete',old.id,old.message);
        END""")
    op.execute("""CREATE TRIGGER log_messages_update AFTER UPDATE OF message ON logs BEGIN
        INSERT INTO log_messages(log_messages,rowid,message) VALUES('delete',old.id,old.message);
        INSERT INTO log_messages(rowid,message) VALUES(new.id,new.message);
        END""")
    op.execute("INSERT INTO log_messages(log_messages) VALUES('rebuild')")


def downgrade() -> None:
    for name in ("log_messages_insert", "log_messages_delete", "log_messages_update"):
        op.execute("DROP TRIGGER IF EXISTS " + name)
    op.execute("DROP TABLE IF EXISTS log_messages")
    for name in COLUMNS:
        op.drop_index("ix_logs_app_" + name, table_name="logs")
    op.drop_table("saved_filters")
