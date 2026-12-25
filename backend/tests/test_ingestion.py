import asyncio
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta

import pytest
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import ROOT, Settings
from app.main import app, lifespan
from app.models.logs import Log, PendingLog
from app.services.log_processing import derive, redact, sanitize
from app.workers import logs as worker

PATH = "/api/v1/logs"
APPS = "/api/v1/applications"
EVENT = {
    "event_id": "evt-42",
    "level": "ERROR",
    "message": "User 123 not found",
    "timestamp": "2024-02-01T12:00:00+05:30",
}
BROWSER = {"Origin": "http://localhost:5175", "X-LogMind-Request": "1"}


@pytest.fixture
def migrated(tmp_path, monkeypatch):
    monkeypatch.setenv("LOGMIND_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("LOGMIND_BUSY_TIMEOUT_MS", "100")
    monkeypatch.setenv("LOGMIND_PENDING_LOG_LIMIT", "100")
    config = Config(str(ROOT / "alembic.ini"))
    command.upgrade(config, "0003")
    command.upgrade(config, "head")


@asynccontextmanager
async def client() -> AsyncIterator[AsyncClient]:
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://localhost:5175"
    ) as http:
        yield http


async def provision(http: AsyncClient, name: str) -> tuple[int, dict]:
    response = await http.post(
        "/api/v1/auth/register",
        headers=BROWSER,
        json={
            "full_name": name,
            "email": name + "@example.org",
            "password": "local-only-test-password",
        },
    )
    assert response.status_code == 201
    ident = (await http.post(APPS, headers=BROWSER, json={"name": "Demo"})).json()["id"]
    route = f"{APPS}/{ident}"
    await http.post(route + "/services", headers=BROWSER, json={"service_name": "worker"})
    response = await http.post(route + "/keys", headers=BROWSER, json={"key_name": "client"})
    return ident, {"X-API-Key": response.json()["api_key"]}


def test_redaction_and_grouping():
    for text in [
        "password='hidden secret'",
        "Authorization: Bearer hidden",
        "postgresql://user:hidden@localhost/db",
        "Cookie: session=hidden",
        "api_key=hidden",
        "access_token=hidden",
        "refresh-token: hidden",
        "-----BEGIN RSA PRIVATE KEY-----\nhidden\n-----END RSA PRIVATE KEY-----",
    ]:
        assert "hidden" not in redact(text)
    data = sanitize({"nested": [{"privateKey": "hidden", "clientSecret": "hidden", "ok": 3}]})
    assert "hidden" not in str(data) and data["nested"][0]["ok"] == 3
    a = derive("User 123 not found", None)
    assert a[0] == "User <ID> not found"
    assert a == derive("User 456 not found", None)
    assert a != derive("User 123 not found", "OtherError")


def test_bulk_single_duplicate_and_isolation(migrated):
    async def run():
        async with lifespan(app), client() as owner, client() as other:
            app_id, headers = await provision(owner, "one")
            _, second = await provision(other, "two")
            payload = {
                **EVENT,
                "service": "worker",
                "metadata": {"password": "hidden", "action": "submit"},
                "request_id": "req-1",
                "trace_id": "trace-42",
                "span_id": "span-1",
                "stack_trace": "ValueError\nAuthorization: Bearer hidden",
                "source": "api",
                "status_code": 500,
                "response_time_ms": 32.5,
            }
            response = await owner.post(PATH, headers=headers, json=payload)
            assert response.status_code == 200, response.text
            assert response.json() == {
                "application_id": app_id,
                "inserted": 1,
                "duplicates": 0,
                "ids": [1],
            }
            next_event = {**EVENT, "event_id": "evt-43", "message": "User 456 not found"}
            result = await owner.post(
                PATH + "/bulk", headers=headers, json=[EVENT, next_event, next_event]
            )
            assert result.json()["inserted"] == 1 and result.json()["duplicates"] == 2
            assert (await other.post(PATH, headers=second, json=EVENT)).json()["inserted"] == 1
            await asyncio.wait_for(app.state.log_worker.queue.join(), 3)
            detail = await owner.get(PATH + "/1")
            assert detail.status_code == 200
            assert "hidden" not in detail.text and detail.json()["metadata"]["action"] == "submit"
            assert detail.json()["timestamp"] == "2024-02-01T06:30:00Z"
            assert detail.json()["message"] == EVENT["message"]
            assert detail.json()["service_id"] == 1
            assert detail.json()["normalized_message"] == "User <ID> not found"
            assert (
                detail.json()["fingerprint"] == (await owner.get(PATH + "/2")).json()["fingerprint"]
            )
            route = PATH + "?application_id=1"
            assert (await owner.get(route + "&limit=1")).json()[0]["id"] == 2
            assert (await owner.get(route + "&before_id=2")).json()[0]["id"] == 1
            assert (await other.get(route)).status_code == 404
            assert (await other.get(PATH + "/1")).status_code == 404
            assert (await owner.get(APPS + "/1")).json()["status"] == "waiting"
            await owner.delete(APPS + "/1/services/1", headers=BROWSER)
            assert (await owner.get(PATH + "/1")).json()["service"] == "worker"
            assert (await owner.get(PATH + "/1")).json()["service_id"] is None
            assert (await owner.post(PATH, headers=headers, json=payload)).json()["duplicates"] == 1
            await owner.delete(APPS + "/1", headers=BROWSER)
            assert (await owner.get(PATH + "/1")).status_code == 404

    asyncio.run(run())


def test_invalid_batch_limits_and_revocation(migrated):
    async def run():
        async with lifespan(app), client() as http:
            _, headers = await provision(http, "limits")
            assert (await http.post(PATH, json=EVENT)).status_code == 401
            future = (datetime.now(UTC) + timedelta(hours=1)).isoformat()
            for bad in [
                {"timestamp": "2025-01-01T12:00:00"},
                {"timestamp": future},
                {"level": "WARN"},
                {"event_id": ""},
                {"application_id": 1},
                {"message": " "},
                {"status_code": 700},
                {"metadata": {"key": "a" * 16400}},
                {"metadata": {"items": [{"a": [[[[[["too deep"]]]]]]}]}},
                {"response_time_ms": -2},
                {"service": "unknown"},
                {"password": "hidden"},
            ]:
                response = await http.post(
                    PATH + "/bulk",
                    headers=headers,
                    json=[EVENT, {**EVENT, **bad, "event_id": "second"}]
                    if "event_id" not in bad
                    else [{**EVENT, **bad}],
                )
                assert response.status_code == 422 and "hidden" not in response.text
            assert (
                await http.post(PATH + "/bulk", headers=headers, json=[EVENT] * 101)
            ).status_code == 422
            assert (await http.post(PATH, headers=headers, content=b"x" * 65537)).status_code == 413
            assert (await http.get(PATH + "?application_id=1")).json() == []
            await http.delete(APPS + "/1/keys/1", headers=BROWSER)
            assert (await http.post(PATH, headers=headers, json=EVENT)).status_code == 401

    asyncio.run(run())


def test_backpressure_and_restart(migrated, monkeypatch):
    async def run():
        async with lifespan(app), client() as http:
            _, headers = await provision(http, "recovery")
            await app.state.log_worker.queue.join()
            with monkeypatch.context() as patch:

                async def unavailable(engine):
                    raise sqlite3.OperationalError("temporary")

                patch.setattr(worker, "process_batch", unavailable)
                batch = [{**EVENT, "event_id": str(i)} for i in range(100)]
                assert (await http.post(PATH + "/bulk", headers=headers, json=batch)).json()[
                    "inserted"
                ] == 100
                assert (await http.post(PATH, headers=headers, json=batch[0])).json()[
                    "duplicates"
                ] == 1
                overloaded = await http.post(PATH, headers=headers, json=EVENT)
                assert overloaded.status_code == 503 and "retry-after" in overloaded.headers
                await app.state.log_worker.close()
                async with AsyncSession(app.state.engine) as db:
                    assert await db.scalar(select(func.count()).select_from(PendingLog)) == 100
        async with lifespan(app), client() as http:
            await asyncio.wait_for(app.state.log_worker.queue.join(), 5)
            async with AsyncSession(app.state.engine) as db:
                assert await db.scalar(select(func.count()).select_from(PendingLog)) == 0
                assert await db.scalar(select(func.count(Log.fingerprint))) == 100
            assert (await http.post(PATH, headers=headers, json=EVENT)).json()["inserted"] == 1

    asyncio.run(run())


def test_concurrent_replays_and_lock_retries(migrated):
    async def run():
        async with lifespan(app), client() as http:
            _, headers = await provision(http, "concurrent")
            lock = sqlite3.connect(Settings().database)
            try:
                lock.execute("BEGIN IMMEDIATE")
                pending = asyncio.create_task(http.post(PATH, headers=headers, json=EVENT))
                await asyncio.sleep(0.18)
                lock.rollback()
                assert (await pending).json()["inserted"] == 1
                lock.execute("BEGIN IMMEDIATE")
                assert (await http.post(PATH, headers=headers, json=EVENT)).status_code == 503
            finally:
                lock.close()
            results = await asyncio.gather(
                *(
                    http.post(PATH, headers=headers, json={**EVENT, "event_id": "race"})
                    for _ in range(6)
                )
            )
            assert sum(r.json()["inserted"] for r in results) == 1
            assert sum(r.json()["duplicates"] for r in results) == 5

    asyncio.run(run())


def test_ingestion_rate_and_admission_limits(migrated):
    async def run():
        async with lifespan(app), client() as http:
            _, headers = await provision(http, "guard")
            app.state.log_requests = 8
            response = await http.post(PATH, json=EVENT, headers=headers)
            assert response.status_code == 503 and response.headers["retry-after"] == "1"
            app.state.log_requests = 0
            app.state.log_attempts.limit = 1
            response = await http.post(PATH, json=EVENT, headers=headers)
            assert response.status_code == 429 and response.headers["retry-after"] == "60"
            assert (await http.get(PATH + "?application_id=1")).json() == []

    asyncio.run(run())
