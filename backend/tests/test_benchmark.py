import asyncio

import pytest
from httpx import Response
from test_ingestion import client, migrated  # noqa: F401

from app.main import app, lifespan
from scripts import benchmark


@pytest.mark.parametrize("load, free", [(90, 1000), (89, 767), (99, 20)])
def test_pressure(load, free):
    with pytest.raises(benchmark.Pressure):
        benchmark.check_memory(load, free)
    benchmark.check_memory(89, 768)


@pytest.mark.usefixtures("migrated")
def test_benchmark_batch_and_stop(monkeypatch, capsys):
    async def run():
        async with lifespan(app), client() as http:
            folder = app.state.settings.data_dir
            # One small fixture batch, then simulate pressure before the next stage.
            monkeypatch.setattr(benchmark, "STAGES", (100, 200))
            samples = iter([1024] * 12 + [700])

            def sample(path):
                assert path == folder
                available = next(samples)
                benchmark.check_memory(80, available)
                return available

            monkeypatch.setattr(benchmark, "guard", sample)
            post = http.post
            throttled = False

            async def throttle_once(path, **kwargs):
                nonlocal throttled
                if path.endswith("/bulk") and not throttled:
                    throttled = True
                    return Response(429, headers={"Retry-After": "0"})
                return await post(path, **kwargs)

            monkeypatch.setattr(http, "post", throttle_once)
            with pytest.raises(benchmark.Pressure):
                await benchmark.measure(http, app.state, folder, 200)
            assert throttled
            assert '"events": 100' in capsys.readouterr().out
            assert (await http.get("/api/v1/analytics/overview")).json()["total"] == 100

    asyncio.run(run())
