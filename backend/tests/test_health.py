import asyncio
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from httpx import ASGITransport, AsyncClient, Response
from pydantic import ValidationError

from app.core.config import ROOT, Settings
from app.main import app, lifespan


@pytest.fixture
def database(tmp_path, monkeypatch):
    monkeypatch.setenv("LOGMIND_DATA_DIR", str(tmp_path))
    return Config(str(ROOT / "alembic.ini"))


async def check_server() -> Response:
    async with lifespan(app):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://127.0.0.1:8010"
        ) as client:
            assert (await client.get("/health")).json()["status"] == "ok"
            return await client.get("/health/ready")


def test_missing_schema(database):
    response = asyncio.run(check_server())
    assert response.status_code == 503
    assert response.json()["status"] == "unavailable"
    assert "sqlite3" not in response.text


def test_migration_and_restart(database):
    command.upgrade(database, "head")
    ready = asyncio.run(check_server()).json()
    assert ready["status"] == "ready"
    assert ready["revision"] == ScriptDirectory.from_config(database).get_current_head()
    assert ready["journal"] == "wal"
    assert ready["foreign_keys"] is True
    assert ready["installed_at"].endswith("Z")
    command.upgrade(database, "head")
    assert asyncio.run(check_server()).json()["installed_at"] == ready["installed_at"]
    command.downgrade(database, "base")
    assert asyncio.run(check_server()).status_code == 503


def test_synced_path_rejected():
    with pytest.raises(ValidationError):
        Settings(data_dir=Path("OneDrive - School/data"))
