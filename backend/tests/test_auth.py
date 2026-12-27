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
from app.core.security import COOKIE, digest, utc_now
from app.main import app, lifespan
from app.manage import assign
from app.models.auth import AuditLog, Role, Session, User

BASE = "http://localhost:5175/api/v1/auth/"
HEADERS = {"Origin": "http://localhost:5175", "X-LogMind-Request": "1"}
CREDENTIALS = {"email": "Alice@example.org", "password": "sample-long-phrase-43"}
ACCOUNT = {**CREDENTIALS, "full_name": " Alice "}


@pytest.fixture(autouse=True)
def migrated(tmp_path, monkeypatch):
    monkeypatch.setenv("LOGMIND_DATA_DIR", str(tmp_path))
    config = Config(str(ROOT / "alembic.ini"))
    command.upgrade(config, "0001")
    command.upgrade(config, "head")


@asynccontextmanager
async def client() -> AsyncIterator[AsyncClient]:
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url=BASE, headers=HEADERS
    ) as http:
        yield http


def test_registration_restart_and_logout():
    async def run():
        async with lifespan(app), client() as http:
            assert (await http.get("me")).status_code == 401
            response = await http.post("register", json=ACCOUNT)
            assert response.status_code == 201
            assert response.json() == dict(
                id=1, email="alice@example.org", full_name="Alice", role="developer"
            )
            assert "HttpOnly" in response.headers["set-cookie"]
            assert "samesite=strict" in response.headers["set-cookie"].lower()
            token = http.cookies[COOKIE]
            async with AsyncSession(app.state.engine) as db:
                user = await db.get(User, 1)
                assert user.password_hash.startswith("$argon2id$")
                assert (await db.get(Session, digest(token))).user_id == user.id
            duplicate = await http.post("register", json={**ACCOUNT, "email": "alice@example.org"})
            assert duplicate.status_code == 409
            assert (await http.get("audit")).status_code == 403
        async with lifespan(app), client() as http:
            http.cookies.set(COOKIE, token)
            assert (await http.get("me")).json()["id"] == 1
            assert (await http.post("logout")).status_code == 204
            assert (await http.get("me")).status_code == 401

    asyncio.run(run())


def test_end_all_sessions_is_scoped_and_audited():
    async def run():
        async with lifespan(app), client() as first, client() as second, client() as other:
            assert (await first.post("logout-all")).status_code == 401
            await first.post("register", json=ACCOUNT)
            await second.post("login", json=CREDENTIALS)
            await other.post("register", json={**ACCOUNT, "email": "bob@example.org"})
            assert (await first.post("logout-all", headers={"Origin": "null"})).status_code == 403
            assert (await second.get("me")).status_code == 200
            assert (await first.post("logout-all")).status_code == 204
            assert COOKIE not in first.cookies
            assert (await second.get("me")).status_code == 401
            assert (await other.get("me")).status_code == 200
            async with AsyncSession(app.state.engine) as db:
                event = await db.scalar(select(AuditLog).where(AuditLog.action == "logout_all"))
                assert event.user_id == 1 and event.details == {}
                assert list(await db.scalars(select(Session.user_id))) == [2]

    asyncio.run(run())


def test_change_password_and_isolation():
    async def run():
        async with lifespan(app), client() as first, client() as second, client() as other:
            await first.post("register", json=ACCOUNT)
            await second.post("login", json=CREDENTIALS)
            await other.post("register", json={**ACCOUNT, "email": "bob@example.org"})
            assert (await other.get("me?user_id=1")).json()["id"] == 2
            change = {"current_password": "wrong", "new_password": "a-different-long-phrase"}
            assert (await first.post("change-password", json=change)).status_code == 400
            change["current_password"] = CREDENTIALS["password"]
            assert (await first.post("change-password", json=change)).status_code == 204
            assert (await first.get("me")).status_code == 401
            assert (await second.get("me")).status_code == 401
            assert (await other.get("me")).status_code == 200
            assert (await first.post("login", json=CREDENTIALS)).status_code == 401
            updated = {**CREDENTIALS, "password": change["new_password"]}
            assert (await first.post("login", json=updated)).status_code == 200
            async with AsyncSession(app.state.engine) as db:
                events = list(await db.scalars(select(AuditLog.action)))
                assert "password_change" in events and "login_failed" in events

    asyncio.run(run())


def test_roles_expiry_and_deactivation():
    async def run():
        async with lifespan(app), client() as http:
            await http.post("register", json=ACCOUNT)
            for role, expected in [(Role.viewer, 403), (Role.admin, 200)]:
                await assign(ACCOUNT["email"], role)
                assert (await http.get("me")).status_code == 401
                assert (await http.post("login", json=CREDENTIALS)).json()["role"] == role
                assert (await http.get("audit")).status_code == expected
            async with AsyncSession(app.state.engine) as db:
                await db.execute(
                    update(Session).values(expires_at=utc_now() - timedelta(seconds=1))
                )
                await db.commit()
                assert (await http.get("me")).status_code == 401
                assert (await http.post("login", json=CREDENTIALS)).status_code == 200
                await db.execute(update(User).values(is_active=False))
                await db.commit()
                assert (await http.get("me")).status_code == 401
                assert (await http.post("login", json=CREDENTIALS)).status_code == 401

    asyncio.run(run())


def test_request_guards_and_rate_limit():
    async def run():
        async with lifespan(app), client() as http:
            for name, value in HEADERS.items():
                repeated = [(name, value), (name, value)]
                assert (await http.post("login", json={}, headers=repeated)).status_code == 403
            for headers in [{"Origin": "https://invalid.example"}, {"X-LogMind-Request": ""}]:
                assert (
                    await http.post("register", json=ACCOUNT, headers=headers)
                ).status_code == 403
            assert (await http.post("login", content="x" * 8193)).status_code == 413
            for payload in [{**ACCOUNT, "role": "admin"}, {**ACCOUNT, "password": "short"}]:
                result = await http.post("register", json=payload)
                assert result.status_code == 422
                assert payload["password"] not in result.text
            for _ in range(18):
                assert (await http.post("login", json={})).status_code == 422
            assert (await http.post("login", json=CREDENTIALS)).status_code == 429
            assert (await http.post("logout")).status_code == 401
            assert (await http.post("logout-all")).status_code == 401

    asyncio.run(run())


def test_private_api_response_policy():
    async def run():
        async with lifespan(app), client() as http:
            responses = [
                await http.get("me"),
                await http.post("register", json=ACCOUNT, headers={"Origin": "http://example.org"}),
                await http.post("register", json={}),
                await http.post("register", json=ACCOUNT),
                await http.get("me"),
            ]
            assert [r.status_code for r in responses] == [401, 403, 422, 201, 200]
            for response in responses:
                assert response.headers["cache-control"] == "no-store"
                assert response.headers["x-content-type-options"] == "nosniff"
                assert response.headers["referrer-policy"] == "no-referrer"
                assert response.headers["x-frame-options"] == "DENY"
                assert CREDENTIALS["password"] not in response.text

    asyncio.run(run())
