import asyncio
import os
import secrets
from dataclasses import dataclass
from time import monotonic
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import CurrentUser, Database
from app.api.v1.logs import summaries
from app.core.security import COOKIE, digest, utc_now
from app.models.alerts import AlertEvent
from app.models.applications import Application
from app.models.auth import Session, User
from app.models.incidents import IncidentEvent
from app.models.logs import Log
from app.schemas.alerts import EventView
from app.schemas.incidents import IncidentEventView
from app.schemas.logs import Summary
from app.services.applications import owned

router = APIRouter(tags=["Streams"])
ORIGINS = {"http://localhost:5175", "http://127.0.0.1:8010"}
if os.getenv("LOGMIND_BROWSER_TEST") == "isolated":
    ORIGINS = {"http://localhost:5176", "http://127.0.0.1:8011"}
Channel = Literal["logs", "metrics", "alerts", "incidents"]
HEARTBEAT = 10
ACK_TIMEOUT = 15


class Subscription(BaseModel):
    application_id: int = Field(gt=0, le=9223372036854775807)
    channel: Channel


@dataclass
class Grant:
    subscription: Subscription
    session: str
    user_id: int
    expires: float


class Hub:
    """Single event loop. Coalesce signals while a client catches up from SQLite."""

    def __init__(self):
        self.tickets: dict[str, Grant] = {}
        self.listeners: dict[asyncio.Event, Grant] = {}
        self.connections = 0

    def invalidate(self, user_id: int, session: str | None = None) -> None:
        def affected(grant: Grant) -> bool:
            return grant.user_id == user_id and (session is None or grant.session == session)

        self.tickets = {key: grant for key, grant in self.tickets.items() if not affected(grant)}
        for signal, grant in self.listeners.items():
            if affected(grant):
                signal.set()  # Wake idle streams for the database authorization check.

    def alerts(self, application_id: int):
        for signal, grant in self.listeners.items():
            sub = grant.subscription
            if sub.application_id == application_id and sub.channel == "alerts":
                signal.set()

    def incidents(self, application_id: int):
        for signal, grant in self.listeners.items():
            sub = grant.subscription
            if sub.application_id == application_id and sub.channel == "incidents":
                signal.set()

    def notify(self, application_id: int):
        for signal, grant in self.listeners.items():
            sub = grant.subscription
            if sub.application_id == application_id and sub.channel in ("logs", "metrics"):
                signal.set()


@router.post("/api/v1/streams/ticket")
async def ticket(data: Subscription, request: Request, db: Database, user: CurrentUser):
    await owned(db, user, data.application_id)
    hub = request.app.state.streams
    now = monotonic()
    hub.tickets = {k: v for k, v in hub.tickets.items() if v.expires > now}
    if len(hub.tickets) >= 128:
        raise HTTPException(429, "Too many pending connections.")
    token = secrets.token_urlsafe(32)
    hub.tickets[digest(token)] = Grant(data, digest(request.cookies[COOKIE]), user.id, now + 30)
    return {"ticket": token}


async def check(db: AsyncSession, grant: Grant):
    owner = await db.scalar(
        select(User.id)
        .join(Session, Session.user_id == User.id)
        .join(Application, Application.owner_id == User.id)
        .where(
            Session.token_hash == grant.session,
            Session.expires_at > utc_now(),
            User.is_active.is_(True),
            Application.id == grant.subscription.application_id,
        )
    )
    if owner is None:
        raise PermissionError


async def receive(ws: WebSocket, timeout: float):
    async with asyncio.timeout(timeout):
        frame = await ws.receive_json()
    if not isinstance(frame, dict):
        raise ValueError
    return frame


async def exchange(ws: WebSocket, frame: dict, reply: dict, timeout=None):
    timeout = timeout or ACK_TIMEOUT
    async with asyncio.timeout(timeout):
        await ws.send_json(frame)
        if await receive(ws, timeout) != reply:
            raise ValueError


async def idle(ws: WebSocket, signal: asyncio.Event):
    # Watch for disconnect even when the monitored application is completely idle.
    reader = asyncio.create_task(ws.receive())
    wake = asyncio.create_task(signal.wait())
    try:
        done, _ = await asyncio.wait(
            (reader, wake), timeout=HEARTBEAT, return_when=asyncio.FIRST_COMPLETED
        )
        if reader in done:
            if reader.result()["type"] == "websocket.disconnect":
                raise WebSocketDisconnect
            raise ValueError

    finally:
        for task in (reader, wake):
            task.cancel()
        await asyncio.gather(reader, wake, return_exceptions=True)
    if not done:
        await exchange(ws, {"type": "ping"}, {"type": "pong"})


async def stream(ws: WebSocket, grant: Grant, signal: asyncio.Event):
    sub = grant.subscription
    engine = ws.app.state.engine
    logs = sub.channel in ("logs", "metrics")
    model = (
        AlertEvent
        if sub.channel == "alerts"
        else IncidentEvent
        if sub.channel == "incidents"
        else Log
    )
    async with AsyncSession(engine) as db:
        await check(db, grant)
        cursor = (
            await db.scalar(
                select(model.id)
                .where(model.application_id == sub.application_id)
                .order_by(model.id.desc())
                .limit(1)
            )
            or 0
        )
    await exchange(
        ws, {"type": "ready", "through_id": cursor}, {"type": "resume", "after_id": cursor}, 60
    )
    while True:
        signal.clear()
        async with AsyncSession(engine) as db:
            await check(db, grant)
            query = (
                summaries(sub.application_id)
                if logs
                else select(model).where(model.application_id == sub.application_id)
            )
            query = query.where(model.id > cursor).order_by(model.id)
            rows = (await db.scalars(query.limit(50))).all()
        if not rows:
            await idle(ws, signal)
            continue
        cursor = rows[-1].id
        frame = {"type": sub.channel, "through_id": cursor}
        if sub.channel == "alerts":
            frame["items"] = [EventView.model_validate(r).model_dump(mode="json") for r in rows]
        elif sub.channel == "incidents":
            frame["items"] = [
                IncidentEventView.model_validate(r).model_dump(mode="json") for r in rows
            ]
        elif sub.channel == "logs":
            frame["items"] = [Summary.model_validate(r).model_dump(mode="json") for r in rows]
        else:
            frame["received"] = len(rows)
            frame["errors"] = sum(r.level in ("ERROR", "CRITICAL") for r in rows)
        await exchange(ws, frame, {"type": "ack", "through_id": cursor})


@router.websocket("/ws/{channel}")
async def connect(ws: WebSocket, channel: Channel):
    hub = ws.app.state.streams
    if ws.headers.get("origin") not in ORIGINS or hub.connections >= 32:
        await ws.close()
        return
    hub.connections += 1
    signal = asyncio.Event()
    try:
        await ws.accept()
        first = await receive(ws, 5)
        token = first.get("ticket")
        grant = hub.tickets.pop(digest(token), None) if isinstance(token, str) else None
        if not grant or grant.expires <= monotonic() or grant.subscription.channel != channel:
            raise PermissionError
        hub.listeners[signal] = grant
        await stream(ws, grant, signal)
    except WebSocketDisconnect:
        pass
    except PermissionError:
        await ws.close(4401)
    except (ValueError, KeyError, RecursionError):
        await ws.close(4400)
    except TimeoutError:
        await ws.close(4408)
    finally:
        hub.listeners.pop(signal, None)
        hub.connections -= 1
