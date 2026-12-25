import logging
import sys
import threading
import time
from datetime import UTC, datetime

from .client import LogMind, _local


class LogMindHandler(logging.Handler):
    """Attach to a Python logger. The application owns the shared client."""

    def __init__(self, client: LogMind, level=logging.NOTSET):
        super().__init__(level)
        self.client = client
        self._guard = threading.local()

    def emit(self, record):
        if (
            getattr(_local, "busy", False)
            or getattr(self._guard, "busy", False)
            or record.name.split(".")[0] == "logmind_sdk"
        ):
            return
        self._guard.busy = True
        try:
            level = next(
                (
                    name
                    for threshold, name in (
                        (50, "CRITICAL"),
                        (40, "ERROR"),
                        (30, "WARNING"),
                        (20, "INFO"),
                    )
                    if record.levelno >= threshold
                ),
                "DEBUG",
            )
            self.client.log(
                level,
                record.getMessage(),
                source=record.name,
                timestamp=datetime.fromtimestamp(record.created, UTC),
                exc_info=record.exc_info,
                metadata=getattr(record, "metadata", {}),
            )
        except Exception:
            self.client._count("dropped")
        finally:
            self._guard.busy = False

    def flush(self):
        self.client.flush()


class LogMindMiddleware:
    """Observe ASGI HTTP requests without reading headers, query strings or bodies."""

    def __init__(self, app, client: LogMind):
        self.app = app
        self.client = client

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        start = time.perf_counter()
        status = 500
        failure = None

        async def observe(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, observe)
        except Exception:
            failure = sys.exc_info()
            raise
        finally:
            try:
                route = getattr(scope.get("route"), "path", None)
                method = scope.get("method", "HTTP")
                level = (
                    "ERROR" if failure or status >= 500 else "WARNING" if status >= 400 else "INFO"
                )
                self.client.log(
                    level,
                    f"{method} {route or 'unmatched'}",
                    status_code=status,
                    response_time_ms=round((time.perf_counter() - start) * 1000, 3),
                    metadata={"method": method, "endpoint": route},
                    source="fastapi",
                    exc_info=failure,
                )
            except Exception:
                self.client._count("dropped")
