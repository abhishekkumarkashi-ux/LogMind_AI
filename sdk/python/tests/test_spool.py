import json
import sqlite3
import subprocess
import sys

import pytest

from logmind_sdk import LogMind


def test_abrupt_exit_replays_same_event_once(tmp_path, monkeypatch):
    path = tmp_path / "events.sqlite3"
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
import os, sys
from logmind_sdk import LogMind
client = LogMind("local-key", spool_path=sys.argv[1], flush_interval=3600)
assert client.info("passcode=hidden", event_id="restart-1") == "restart-1"
os._exit(0)
""",
            str(path),
        ],
        check=True,
        timeout=30,
    )
    contents = path.read_bytes()
    assert b"hidden" not in contents and b"local-key" not in contents
    sent = []

    def post(self, route, body):
        sent.extend(json.loads(body))
        return 200, {"inserted": 0, "duplicates": 1}

    monkeypatch.setattr(LogMind, "_post", post)
    with LogMind("local-key", spool_path=path) as client:
        assert client.flush()
        assert client.stats["recovered"] == client.stats["duplicates"] == 1
    with LogMind("local-key", spool_path=path) as client:
        assert client.stats["recovered"] == 0
    assert [item["event_id"] for item in sent] == ["restart-1"]


def test_failed_delivery_is_bounded_and_scoped(tmp_path, monkeypatch):
    path = tmp_path / "events.sqlite3"
    monkeypatch.setattr(LogMind, "_post", lambda *args: (503, {}))
    with LogMind("key", capacity=1, max_retries=0, spool_path=path) as client:
        assert client.info("pending")
        assert client.flush()
        assert not client.info("full")
        with pytest.raises(sqlite3.OperationalError):
            LogMind("key", spool_path=path)
    with pytest.raises(ValueError):
        LogMind("another-key", spool_path=path)
    with LogMind("key", spool_path=path, max_retries=0) as client:
        assert client.stats["recovered"] == 1
