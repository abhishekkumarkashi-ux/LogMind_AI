import asyncio
import json
import logging
import sys
import threading
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI

from logmind_sdk import LogMind, LogMindHandler, LogMindMiddleware


@pytest.fixture
def calls(monkeypatch):
    requests = []

    def post(self, path, body):
        data = json.loads(body)
        requests.append((path, data))
        if path == "heartbeat":
            return 200, {"received_at": "now"}
        return 200, {"inserted": len(data), "duplicates": 0}

    monkeypatch.setattr(LogMind, "_post", post)
    return requests


def test_batches_and_structured_fields(calls):
    with LogMind("local", batch_size=3, flush_interval=30) as client:
        ids = [client.info("Order", trace_id="order-1", index=i) for i in range(7)]
        assert client.flush()
        assert [len(data) for _, data in calls] == [3, 3, 1]
        rows = [r for _, data in calls for r in data]
        assert ids == [r["event_id"] for r in rows] and len(set(ids)) == 7
        assert rows[-1]["metadata"] == {"index": 6}
        assert rows[-1]["trace_id"] == "order-1"
        assert client.stats["sent"] == 7
    assert client.close()
    assert client.info("late") is None
    assert client.stats["dropped"] == 1


def test_invalid_and_large_events(calls):
    with LogMind("local", batch_size=100) as client:
        cycle = {}
        cycle["repeat"] = cycle
        for bad in [
            {"status_code": 999},
            {"metadata": cycle},
            {"x": float("nan")},
            {"x": "x" * 17000},
            {"event_id": "invalid id"},
            {"x": object()},
        ]:
            assert client.error("Bad", **bad) is None
        for _ in range(30):
            assert client.info("x" * 8192, stack_trace="t" * 16000)
    assert client.stats["dropped"] == 6
    assert client.stats["sent"] == 30 and len(calls) == 2
    assert all(len(json.dumps(batch).encode()) <= 524288 for _, batch in calls)


def test_secrets_and_exceptions(calls):
    with LogMind("local") as client:
        client.warning("Authorization: Bearer hidden", metadata={"nested": [{"api_key": "hidden"}]})
        try:
            raise RuntimeError("password=hidden")
        except RuntimeError:
            client.exception("Failed")
    rows = calls[0][1]
    assert "hidden" not in json.dumps(rows)
    assert rows[1]["error_type"] == "RuntimeError"
    assert "Traceback" in rows[1]["stack_trace"]


def test_overflow_and_timeouts(monkeypatch):
    release = threading.Event()

    def block(*args):
        release.wait(2)
        return 200, {"inserted": 1, "duplicates": 0}

    monkeypatch.setattr(LogMind, "_post", block)
    with LogMind("local", capacity=1) as client:
        assert client.info("first")
        assert client.info("overflow") is None
        assert not client.flush(0.01)
        assert not client.close(0.01)
        assert client.stats["pending"] == 1
        release.set()
    assert client.stats["dropped"] == 1 and client.stats["pending"] == 0


def test_retries_keep_ids(monkeypatch):
    bodies = []
    delays = []

    def post(self, path, body):
        bodies.append(body)
        if len(bodies) == 1:
            raise TimeoutError
        if len(bodies) == 2:
            return 503, {}
        return 200, {"inserted": 0, "duplicates": 1}

    monkeypatch.setattr(LogMind, "_post", post)
    monkeypatch.setattr("logmind_sdk.client.time.sleep", delays.append)
    with LogMind("local") as client:
        client.error("Retry")
    assert len(bodies) == 3 and len(set(bodies)) == 1
    assert 0.125 <= delays[0] <= 0.25 and 0.25 <= delays[1] <= 0.5
    assert client.stats["duplicates"] == 1 and client.stats["retries"] == 2


@pytest.mark.parametrize("status,retries", [(401, 0), (302, 0), (429, 2), (500, 2)])
def test_undeliverable(monkeypatch, status, retries):
    monkeypatch.setattr(LogMind, "_post", lambda *args: (status, {}))
    with LogMind("local", max_retries=2, backoff=0.001) as client:
        assert client.critical("Still running")
    assert client.stats["failed"] == 1
    assert client.stats["retries"] == retries


def test_handler_recursion(monkeypatch):
    logger = logging.Logger("app", logging.INFO)

    def post(self, path, body):
        logger.error("Network logging")
        assert len(json.loads(body)) == 1
        return 200, {"inserted": 1, "duplicates": 0}

    monkeypatch.setattr(LogMind, "_post", post)
    with LogMind("local", max_retries=0) as client:
        logger.addHandler(LogMindHandler(client))
        logger.info("Order %d", 2)
        logger.error("invalid %d", "string")
    assert client.stats["sent"] == client.stats["dropped"] == 1


def test_automatic_heartbeat_and_metrics(monkeypatch, calls):
    monkeypatch.setitem(
        sys.modules,
        "psutil",
        SimpleNamespace(
            cpu_percent=lambda interval: 20, virtual_memory=lambda: SimpleNamespace(percent=40)
        ),
    )
    with LogMind("local", service="worker", heartbeat_interval=30, system_metrics=True) as client:
        client.heartbeat()
        assert client.flush()
    assert client.stats["heartbeats"] == 2
    assert calls[0] == ("heartbeat", {"service": "worker"})
    assert calls[1][1][0]["metadata"] == {"cpu_percent": 20, "memory_percent": 40}


def test_asgi_template_and_exception(calls):
    async def run(client):
        app = FastAPI()
        app.add_middleware(LogMindMiddleware, client=client)

        @app.get("/items/{name}")
        async def item(name: str):
            if name == "bad":
                raise LookupError("sample")
            return {"ok": True}

        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://localhost"
        ) as http:
            assert (await http.get("/items/hidden?token=hidden")).json() == {"ok": True}
            with pytest.raises(LookupError):
                await http.get("/items/bad")

    with LogMind("local") as client:
        asyncio.run(run(client))
    rows = [r for _, data in calls for r in data]
    assert "hidden" not in json.dumps(rows[0])
    assert rows[0]["metadata"]["endpoint"] == "/items/{name}"
    assert rows[0]["status_code"] == 200 and rows[0]["response_time_ms"] >= 0
    assert rows[1]["error_type"] == "LookupError" and rows[1]["status_code"] == 500


def test_remote_plaintext_and_config():
    for options in [
        {"base_url": "http://example.org"},
        {"base_url": "https://a@b.invalid"},
        {"capacity": 0},
        {"batch_size": 101},
        {"timeout": 0},
        {"max_retries": 9},
    ]:
        with pytest.raises(ValueError):
            LogMind("local", **options)


def test_concurrent_producers(calls):
    from concurrent.futures import ThreadPoolExecutor

    with LogMind("local", capacity=250, batch_size=17) as client:
        with ThreadPoolExecutor(max_workers=4) as pool:
            ids = set(pool.map(lambda i: client.info("parallel", index=i), range(200)))
        assert client.flush()
    assert len(ids) == 200 and None not in ids
    assert {e["event_id"] for _, batch in calls for e in batch} == ids
    assert all(len(batch) <= 17 for _, batch in calls)


def test_bad_timestamp_cannot_poison_batch(calls):
    from datetime import UTC, datetime, timedelta

    with LogMind("local") as client:
        assert client.info("future", timestamp=datetime.now(UTC) + timedelta(days=1)) is None
        assert client.info("ok")
    assert client.stats["sent"] == 1 and client.stats["dropped"] == 1


def test_missing_metrics_does_not_block_logs(monkeypatch, calls):
    monkeypatch.setitem(sys.modules, "psutil", None)
    with LogMind("local", system_metrics=True) as client:
        client.info("Application remains available")
        assert client.flush()
    assert client.stats["metrics_failures"] == 1
    assert client.stats["sent"] == 1
