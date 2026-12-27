import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from alembic.script import ScriptDirectory
from fastapi import FastAPI, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from starlette.middleware.base import RequestResponseEndpoint
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.v1 import (
    alerts,
    analytics,
    applications,
    assistant,
    auth,
    explorer,
    health,
    incidents,
    logs,
    ml,
    reports,
    streams,
)
from app.core.config import ROOT, Settings
from app.core.security import AttemptWindow, Passwords
from app.database.connection import make_engine
from app.ml.engine import Detector
from app.services.alerts import AlertMonitor
from app.workers import reports as scheduler
from app.workers.logs import LogWorker


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    app.state.head = ScriptDirectory(str(ROOT / "migrations")).get_current_head()
    app.state.settings = Settings()
    app.state.passwords = Passwords()
    app.state.attempts = AttemptWindow()
    app.state.heartbeats = AttemptWindow(600)
    app.state.log_attempts = AttemptWindow(600)
    app.state.streams = streams.Hub()
    app.state.log_requests = 0
    app.state.engine = make_engine(app.state.settings)
    app.state.log_worker = LogWorker(app.state.engine)
    app.state.log_worker.start()
    monitor = app.state.monitor = AlertMonitor(app.state.engine, app.state.streams)
    monitor.task = asyncio.create_task(monitor.run())
    detector = app.state.detector = Detector(
        app.state.engine, app.state.settings.model_cache_entries
    )
    detector.task = asyncio.create_task(detector.run())
    stop = asyncio.Event()
    report_task = asyncio.create_task(scheduler.run(app.state.engine, stop))
    try:
        yield
    finally:
        stop.set()
        await report_task
        await detector.close()
        await monitor.close()
        await app.state.log_worker.close()
        await app.state.engine.dispose()


app = FastAPI(title="LogMind AI", version="0.14.0", lifespan=lifespan)


@app.middleware("http")
async def protect_api(request: Request, call_next: RequestResponseEndpoint) -> Response:
    path = request.url.path.rstrip("/")
    if not path.startswith("/api/v1/"):
        return await call_next(request)
    response = await dispatch_api(request, call_next, path)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    return response


async def dispatch_api(request: Request, call_next: RequestResponseEndpoint, path: str) -> Response:
    writing_logs = request.method == "POST" and path in {"/api/v1/logs", "/api/v1/logs/bulk"}
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        origin = request.headers.get("origin")
        machine = writing_logs or path == "/api/v1/heartbeat"
        if not machine and (
            origin not in streams.ORIGINS
            or len(request.headers.getlist("origin")) != 1
            or request.headers.getlist("x-logmind-request") != ["1"]
        ):
            return JSONResponse({"detail": "Untrusted request origin or missing header."}, 403)
        if machine and len(request.headers.getlist("x-api-key")) > 1:
            return JSONResponse({"detail": "Provide a single API key."}, 401)
        maximum = (
            524288 if writing_logs and path.endswith("/bulk") else 65536 if writing_logs else 8192
        )
        length = request.headers.get("content-length", "0" if request.method == "DELETE" else "")
        if (
            not length.isdecimal()
            or len(length) > 6
            or int(length) > maximum
            or ("transfer-encoding" in request.headers)
        ):
            return JSONResponse({"detail": f"Provide a body of at most {maximum} bytes."}, 413)
        if writing_logs:
            if not request.app.state.log_attempts.allow():
                return JSONResponse(
                    {"detail": "Log request limit exceeded."}, 429, headers={"Retry-After": "60"}
                )
            if request.app.state.log_requests >= 8:
                return JSONResponse(
                    {"detail": "Log ingestion busy."}, 503, headers={"Retry-After": "1"}
                )
        elif machine and not request.app.state.heartbeats.allow():
            return JSONResponse(
                {"detail": "Heartbeat limit exceeded."}, 429, headers={"Retry-After": "60"}
            )
        if path in {"/api/v1/auth/login", "/api/v1/auth/register", "/api/v1/auth/change-password"}:
            if not request.app.state.attempts.allow():
                return JSONResponse(
                    {"detail": "Too many attempts. Wait one minute."},
                    429,
                    headers={"Retry-After": "60"},
                )
    if writing_logs:
        request.app.state.log_requests += 1
    try:
        return await call_next(request)
    finally:
        if writing_logs:
            request.app.state.log_requests -= 1


@app.exception_handler(RequestValidationError)
async def invalid_body(request: Request, exc: RequestValidationError) -> Response:
    if request.url.path.startswith("/api/v1/logs"):
        errors = [
            {
                "field": [
                    str(key)
                    for key in issue["loc"]
                    if isinstance(key, int)
                    or key
                    in {
                        "body",
                        "event_id",
                        "timestamp",
                        "service",
                        "level",
                        "message",
                        "source",
                        "environment",
                        "error_type",
                        "metadata",
                        "trace_id",
                        "request_id",
                        "span_id",
                        "response_time_ms",
                        "stack_trace",
                        "status_code",
                        "application_id",
                        "limit",
                        "before_id",
                    }
                ],
                "code": issue["type"],
            }
            for issue in exc.errors()[:10]
        ]
        return JSONResponse({"detail": "Invalid log request.", "errors": errors}, 422)
    if request.url.path.startswith("/api/v1/auth"):
        return JSONResponse(
            {"detail": "Check the fields. New passwords require 15–128 characters."},
            422,
            headers={"Cache-Control": "no-store"},
        )
    if request.url.path.startswith("/api/v1/"):
        return JSONResponse(
            {"detail": "Invalid request. Check required fields, lengths and values."}, 422
        )
    return await request_validation_exception_handler(request, exc)


app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
app.include_router(ml.router)
app.include_router(reports.router)
app.include_router(assistant.router)
app.include_router(incidents.router)
app.include_router(alerts.router)
app.include_router(analytics.router)
app.include_router(streams.router)
app.include_router(health.router)
app.include_router(explorer.router)
app.include_router(logs.router)
app.include_router(auth.router)
app.include_router(applications.router)
app.include_router(applications.heartbeat_router)
