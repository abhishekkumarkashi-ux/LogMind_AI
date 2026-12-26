from sqlalchemy import URL, event
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.core.config import Settings


def make_engine(settings: Settings) -> AsyncEngine:
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    engine = create_async_engine(
        URL.create("sqlite+aiosqlite", database=str(settings.database)),
        hide_parameters=True,
        pool_size=2,
        execution_options={"log_batch_size": settings.log_batch_size},
        max_overflow=0,
        pool_timeout=4,
    )

    @event.listens_for(engine.sync_engine, "connect")
    def configure(dbapi_connection, _) -> None:
        with_cursor = dbapi_connection.cursor()
        try:
            with_cursor.execute(f"PRAGMA busy_timeout={settings.busy_timeout_ms}")
            with_cursor.execute("PRAGMA foreign_keys=ON")
            with_cursor.execute(f"PRAGMA cache_size=-{settings.sqlite_cache_kib}")
            with_cursor.execute("PRAGMA journal_mode=WAL")
            with_cursor.fetchone()
        finally:
            with_cursor.close()

    return engine
