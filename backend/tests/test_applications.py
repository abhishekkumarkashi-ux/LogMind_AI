import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta

import pytest
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import ROOT
from app.core.security import digest, utc_now
from app.main import app, lifespan
from app.manage import assign
from app.models.applications import ApiKey, Application, Service
from app.models.auth import Role

APPS = "/api/v1/applications"
BEAT = "/api/v1/heartbeat"
APP = {"name": "Payments", "environment": "test"}
SERVICE = {"service_name": "worker"}
KEY = {"key_name": "agent", "expires_in_days": 5}
OWNER = {"email": "owner@example.org", "password": "local-only-test-password"}


@pytest.fixture(autouse=True)
def migrated(tmp_path, monkeypatch):
    monkeypatch.setenv("LOGMIND_DATA_DIR", str(tmp_path))
    config = Config(str(ROOT / "alembic.ini"))
    command.upgrade(config, "0002")
    command.upgrade(config, "head")


@asynccontextmanager
async def account(email: str = OWNER["email"]) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://localhost:5175",
        headers={"Origin": "http://localhost:5175", "X-LogMind-Request": "1"},
    ) as http:
        assert (await http.get(APPS)).status_code == 401
        assert (
            await http.post(
                "/api/v1/auth/register", json={**OWNER, "email": email, "full_name": "Test"}
            )
        ).status_code == 201
        yield http


def test_isolation_and_crud():
    async def run():
        async with lifespan(app), account() as owner, account("other@example.org") as other:
            response = await owner.post(APPS, json=APP)
            assert response.status_code == 201
            assert response.json()["status"] == "waiting"
            root = APPS + "/1"
            assert (await owner.post(APPS, json=APP)).status_code == 409
            assert (await owner.patch(root, json={"owner_id": 2})).status_code == 422
            assert (await owner.patch(root, json={"language": "Python"})).json()[
                "name"
            ] == "Payments"
            assert (
                await owner.patch(root, json={"name": "ok"}, headers={"Origin": "null"})
            ).status_code == 403
            assert (await owner.post(root + "/services", json=SERVICE)).status_code == 201
            assert (await owner.post(root + "/services", json=SERVICE)).status_code == 409
            item = root + "/services/1"
            assert (await owner.patch(item, json={"version": "v2"})).json()["version"] == "v2"
            assert (await owner.post(root + "/keys", json=KEY)).status_code == 201
            assert (await other.get(APPS)).json() == []
            assert (await other.post(APPS, json=APP)).status_code == 201
            for path in (root, item, root + "/keys", APPS + "/2/services/1"):
                assert (await other.get(path)).status_code == 404
            assert (await other.delete(root)).status_code == 404
            assert (await other.post(root + "/keys", json=KEY)).status_code == 404
            assert (await other.delete(APPS + "/2/keys/1")).status_code == 404
            assert (await other.post(APPS + "/2/keys/1/rotate", json={})).status_code == 404
            assert (await owner.delete(item)).status_code == 204
            assert (await owner.get(item)).status_code == 404
            await owner.post(root + "/services", json=SERVICE)
            assert (await owner.delete(root)).status_code == 204
            assert (await owner.get(root)).status_code == 404
            assert (await other.get(APPS + "/2")).status_code == 200
            async with AsyncSession(app.state.engine) as db:
                assert await db.scalar(select(Service)) is None
                assert await db.scalar(select(ApiKey)) is None

    asyncio.run(run())


def test_heartbeat_and_key_lifecycle():
    async def run():
        async with lifespan(app), account() as http:
            await http.post(APPS, json=APP)
            root = APPS + "/1"
            keys = root + "/keys"
            await http.post(root + "/services", json=SERVICE)
            response = await http.post(keys, json=KEY)
            assert response.headers["cache-control"] == "no-store"
            raw = response.json()["api_key"]
            listed = await http.get(keys)
            assert raw not in listed.text and "key_hash" not in listed.text
            assert listed.json()[0]["expires_at"].endswith("Z")
            async with AsyncSession(app.state.engine) as db:
                assert (await db.get(ApiKey, 1)).key_hash == digest(raw)
            assert (await http.post(BEAT, json={})).status_code == 401
            headers = {"X-API-Key": raw}
            assert (
                await http.post(BEAT, json={"application_id": 2}, headers=headers)
            ).status_code == 422
            assert (
                await http.post(BEAT, json={"service": "missing"}, headers=headers)
            ).status_code == 404
            assert (await http.get(root)).json()["status"] == "waiting"
            assert (await http.get(keys)).json()[0]["last_used_at"] is None
            receipt = await http.post(BEAT, json={"service": "worker"}, headers=headers)
            assert receipt.json()["service_id"] == 1
            assert (await http.get(root)).json()["status"] == "connected"
            assert (await http.get(root + "/services")).json()[0]["status"] == "connected"
            async with AsyncSession(app.state.engine) as db:
                await db.execute(
                    update(Application).values(last_seen_at=utc_now() - timedelta(seconds=91))
                )
                await db.commit()
            assert (await http.get(root)).json()["status"] == "stale"
            rotations = await asyncio.gather(
                *(http.post(keys + "/1/rotate", json={}) for _ in range(2))
            )
            assert sorted(r.status_code for r in rotations) == [201, 404]
            assert (await http.post(BEAT, json={}, headers=headers)).status_code == 401
            new = next(r.json()["api_key"] for r in rotations if r.status_code == 201)
            headers = {"X-API-Key": new}
            assert (await http.post(BEAT, json={}, headers=headers)).status_code == 200
            assert (await http.delete(keys + "/2")).status_code == 204
            assert (await http.post(BEAT, json={}, headers=headers)).status_code == 401

    asyncio.run(run())


def test_key_management_requires_owner_and_single_credential():
    async def run():
        async with lifespan(app), account() as owner, account("other@example.org") as other:
            await owner.post(APPS, json=APP)
            keys = APPS + "/1/keys"
            token = (await owner.post(keys, json=KEY)).json()["api_key"]
            assert (await other.get(keys)).status_code == 404
            assert (await other.post(keys + "/1/rotate", json={})).status_code == 404
            assert (await other.delete(keys + "/1")).status_code == 404
            duplicate = [("X-API-Key", token), ("X-API-Key", token)]
            denied = await owner.post(BEAT, json={}, headers=duplicate)
            assert denied.status_code == 401 and token not in denied.text
            assert (await owner.post(BEAT, json={}, headers={"X-API-Key": token})).is_success

    asyncio.run(run())


def test_viewer_and_expiration():
    async def run():
        async with lifespan(app), account() as http:
            await http.post(APPS, json=APP)
            keys = APPS + "/1/keys"
            token = (await http.post(keys, json=KEY)).json()["api_key"]
            headers = {"X-API-Key": token}
            await assign(OWNER["email"], Role.viewer)
            await http.post("/api/v1/auth/login", json=OWNER)
            assert (await http.get(keys)).status_code == 200
            assert (await http.post(keys, json=KEY)).status_code == 403
            assert (await http.post(keys + "/1/rotate", json={})).status_code == 403
            assert (await http.delete(keys + "/1")).status_code == 403
            assert (await http.delete(APPS + "/1")).status_code == 403
            assert (await http.post(BEAT, json={}, headers=headers)).status_code == 401
            await assign(OWNER["email"], Role.admin)
            await http.post("/api/v1/auth/login", json=OWNER)
            assert (await http.post(BEAT, json={}, headers=headers)).status_code == 200
            async with AsyncSession(app.state.engine) as db:
                await db.execute(update(ApiKey).values(expires_at=utc_now() - timedelta(days=1)))
                await db.commit()
            assert (await http.post(BEAT, json={}, headers=headers)).status_code == 401
            assert (await http.get(keys)).json()[0]["status"] == "expired"

    asyncio.run(run())


def test_pagination_restart_and_service_scope():
    async def run():
        async with lifespan(app), account() as http:
            for index in range(21):
                assert (await http.post(APPS, json={"name": f"app-{index}"})).status_code == 201
            first = (await http.get(APPS)).json()
            second = (await http.get(APPS + "?offset=20")).json()
            assert [row["id"] for row in first + second] == list(range(21, 0, -1))
            assert len(first) == 20
            assert (await http.get(APPS + "/99999999999999999999999")).status_code == 422
            await http.post(APPS + "/2/services", json=SERVICE)
            token = (await http.post(APPS + "/1/keys", json=KEY)).json()["api_key"]
        async with (
            lifespan(app),
            AsyncClient(
                transport=ASGITransport(app=app),
                base_url="http://127.0.0.1:8010",
                headers={"X-API-Key": token},
            ) as machine,
        ):
            assert (await machine.post(BEAT, json={"service": "worker"})).status_code == 404
            assert (await machine.post(BEAT, json={})).json()["application_id"] == 1
            async with AsyncSession(app.state.engine) as db:
                assert (await db.get(Service, 1)).last_seen_at is None
                assert (await db.get(Application, 2)).last_seen_at is None

    asyncio.run(run())
