"""Bounded profiles, cache invalidation, and telemetry correctness."""

import asyncio
import csv
import json
from types import SimpleNamespace

import pytest
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from test_ingestion import BROWSER, client, migrated, provision  # noqa: F401

from app.core.config import ROOT, Settings
from app.main import app, lifespan


def test_validated_profile(monkeypatch):
    monkeypatch.setenv("LOGMIND_PROFILE", "low_memory")
    settings = Settings(_env_file=None)
    assert (settings.pending_log_limit, settings.log_batch_size) == (500, 50)
    assert settings.ml_training_enabled and settings.model_cache_entries == 2
    assert Settings(pending_log_limit=800).pending_log_limit == 800
    for options in (
        {"log_batch_size": 0},
        {"pending_log_limit": 30},
        {"model_cache_entries": 0},
        {"sqlite_cache_kib": -1},
        {"profile": "missing"},
    ):
        with pytest.raises(ValidationError):
            Settings(**options)


@pytest.mark.usefixtures("migrated")
def test_low_memory_connections_and_inference(monkeypatch):
    monkeypatch.setenv("LOGMIND_PROFILE", "low_memory")
    monkeypatch.setenv("LOGMIND_ML_TRAINING_ENABLED", "false")

    async def run():
        async with lifespan(app), client() as http:
            ident, _ = await provision(http, "alice")
            async with AsyncSession(app.state.engine) as db:
                assert await db.scalar(text("pragma cache_size")) == -1024
                assert await db.scalar(text("pragma foreign_keys")) == 1
                assert await db.scalar(text("pragma journal_mode")) == "wal"
                assert await db.scalar(text("pragma synchronous")) >= 1
            response = await http.post(
                f"/api/v1/ml/train?application_id={ident}", headers=BROWSER, json={}
            )
            assert response.status_code == 503
            detector = app.state.detector
            assert detector.task and not detector.task.done()
            calls = []

            async def fetch(query):
                calls.append(query)
                return {"index": len(calls)}

            session = SimpleNamespace(scalar=fetch)
            one = await detector.load_artifact(session, 1)
            assert await detector.load_artifact(session, 1) is one
            await detector.load_artifact(session, 2)
            await detector.load_artifact(session, 3)
            assert list(detector.artifacts) == [2, 3]
            assert len(calls) == 3
        assert not detector.artifacts and detector.task.done()

    asyncio.run(run())


def test_incremental_monitor_and_histogram(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT.parent / "scripts"))
    from memory_audit import Stats
    from resource_monitor import Monitor

    stats = Stats()
    for _ in range(10000):
        stats.observe(0.010, True)
    stats.observe(5, False)
    assert stats.snapshot(10)["p95_ms"] == 10
    assert stats.failed == 1 and len(stats.bins) == 2002
    monitor = Monitor(tmp_path / "samples")
    for i in range(3):
        monitor.sample("test", accepted=i)
        assert len(json.loads((tmp_path / "samples.json").read_text())) == i + 1
    with (tmp_path / "samples.csv").open() as f:
        assert [r["accepted"] for r in csv.DictReader(f)] == ["0", "1", "2"]
