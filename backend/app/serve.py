"""Single-worker Windows development server with a process-specific shutdown signal."""

import asyncio
import logging
import os

import uvicorn

from app.core.config import ROOT


class StripQuery(logging.Filter):
    """Access logs should retain paths and status codes without search contents."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple) and len(record.args) == 5:
            client, method, path, version, status = record.args
            record.args = (client, method, str(path).partition("?")[0], version, status)
        return True


async def run() -> None:
    isolated = os.getenv("LOGMIND_BROWSER_TEST") == "isolated"
    runtime = ROOT.parent / ".runtime"
    signal = (runtime / "e2e" if isolated else runtime) / f"stop-{os.getpid()}"
    signal.unlink(missing_ok=True)
    port = 8011 if isolated else 8010
    server = uvicorn.Server(
        uvicorn.Config(
            "app.main:app", host="127.0.0.1", port=port, workers=1, ws_max_size=4096, ws_max_queue=4
        )
    )
    logging.getLogger("uvicorn.access").addFilter(StripQuery())
    task = asyncio.create_task(server.serve())
    try:
        while not task.done():
            if signal.exists():
                server.should_exit = True
                break
            await asyncio.sleep(0.4)
        await task
    finally:
        signal.unlink(missing_ok=True)


if __name__ == "__main__":
    asyncio.run(run())
