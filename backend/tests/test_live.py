import asyncio
import json
from contextlib import asynccontextmanager

import pytest
from test_ingestion import BROWSER, EVENT, PATH, client, migrated, provision  # noqa: F401

from app.api.v1 import streams
from app.main import app, lifespan

pytestmark = pytest.mark.usefixtures("migrated")
TICKET = "/api/v1/streams/ticket"


async def issue(http, ident, channel="logs"):
    return await http.post(
        TICKET, headers=BROWSER, json={"application_id": ident, "channel": channel}
    )


@asynccontextmanager
async def socket(channel="logs", origin=BROWSER["Origin"]):
    inbound, outbound = asyncio.Queue(), asyncio.Queue()
    scope = {
        "type": "websocket",
        "path": "/ws/" + channel,
        "query_string": b"",
        "headers": [(b"host", b"localhost"), (b"origin", origin.encode())],
    }
    task = asyncio.create_task(app(scope, inbound.get, outbound.put))

    async def send(data):
        await inbound.put({"type": "websocket.receive", "text": json.dumps(data)})

    async def read():
        event = await asyncio.wait_for(outbound.get(), 2)
        return json.loads(event["text"]) if "text" in event else event

    await inbound.put({"type": "websocket.connect"})
    try:
        yield send, read
    finally:
        await inbound.put({"type": "websocket.disconnect", "code": 1000})
        await asyncio.wait_for(task, 2)
        assert not app.state.streams.listeners and not app.state.streams.connections


def test_permissions_and_revocation():
    async def run():
        async with lifespan(app), client() as http, client() as other:
            assert (await issue(other, 1)).status_code == 401
            ident, headers = await provision(http, "alice")
            await provision(other, "bob")
            assert (await issue(other, ident)).status_code == 404
            async with socket(origin="https://example.org") as (_, read):
                assert (await read())["type"] == "websocket.close"
            ticket = (await issue(http, ident)).json()
            for channel in ["alerts", "logs"]:
                async with socket(channel) as (send, read):
                    await read()
                    await send(ticket)
                    assert (await read())["code"] == 4401
            async with socket() as (send, read):
                await read()
                await send((await issue(http, ident)).json())
                assert (await read())["through_id"] == 0
                await send({"type": "resume", "after_id": 0})
                await http.post("/api/v1/auth/logout", headers=BROWSER, json={})
                await http.post(PATH, headers=headers, json=EVENT)
                assert (await read())["code"] == 4401

    asyncio.run(run())


def test_end_sessions_wakes_idle_stream_and_preserves_other_accounts():
    async def run():
        async with lifespan(app), client() as http, client() as other:
            ident, headers = await provision(http, "alice")
            other_id, _ = await provision(other, "bob")
            async with socket() as (send, read):
                await read()
                await send((await issue(http, ident)).json())
                assert (await read())["through_id"] == 0
                await send({"type": "resume", "after_id": 0})
                await issue(http, ident)
                await issue(other, other_id)
                assert len(app.state.streams.tickets) == 2
                response = await http.post("/api/v1/auth/logout-all", headers=BROWSER, json={})
                assert response.status_code == 204
                assert (await read())["code"] == 4401
                remaining = list(app.state.streams.tickets.values())
                assert [grant.subscription.application_id for grant in remaining] == [other_id]
            assert (await http.post(PATH, headers=headers, json=EVENT)).is_success

    asyncio.run(run())


def test_bulk_and_recovery(monkeypatch):
    async def run():
        async with lifespan(app), client() as http:
            ident, headers = await provision(http, "alice")
            async with socket() as (send, read):
                await read()
                await send((await issue(http, ident)).json())
                assert await read() == {"type": "ready", "through_id": 0}
                events = [{**EVENT, "event_id": str(i)} for i in range(55)]
                result = await http.post(PATH + "/bulk", headers=headers, json=events)
                ids = result.json()["ids"]
                await send({"type": "resume", "after_id": 0})
                frame = await read()
                assert [x["id"] for x in frame["items"]] == ids[:50]
                monkeypatch.setattr(streams, "ACK_TIMEOUT", 0.1)
                await send({"type": "ack", "through_id": ids[49]})
                assert [x["id"] for x in (await read())["items"]] == ids[50:]
                assert (await read())["code"] == 4408
            params = {"application_id": ident, "after_id": ids[49], "through_id": ids[52]}
            assert [r["id"] for r in (await http.get(PATH, params=params)).json()] == ids[50:53]
            params["before_id"] = ids[-1]
            assert (await http.get(PATH, params=params)).status_code == 422

    asyncio.run(run())


def test_idle_channels_and_metrics(monkeypatch):
    monkeypatch.setattr(streams, "HEARTBEAT", 0.08)

    async def run():
        async with lifespan(app), client() as http:
            ident, headers = await provision(http, "alice")
            for channel in ("alerts", "incidents", "metrics"):
                async with socket(channel) as (send, read):
                    await read()
                    await send((await issue(http, ident, channel)).json())
                    assert (await read())["type"] == "ready"
                    await send({"type": "resume", "after_id": 0})
                    assert await read() == {"type": "ping"}
                    await send({"type": "pong"})
                    if channel == "metrics":
                        await http.post(PATH, headers=headers, json=EVENT)
                        async with asyncio.timeout(3):
                            frame = await read()
                            while frame["type"] == "ping":
                                await send({"type": "pong"})
                                frame = await read()
                        assert frame["received"] == frame["errors"] == 1
                        await send({"type": "ack", "through_id": frame["through_id"]})

    asyncio.run(run())
