"""FastAPI + Starlette SSE MCP server with timing-safe auth and 10MB body-size defense."""

from __future__ import annotations

import asyncio
import contextlib
import hmac
import logging
import re
import signal
import sqlite3
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.responses import JSONResponse
from filelock import FileLock
from starlette.responses import StreamingResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from veritas_claims_rag_mcp import __version__
from veritas_claims_rag_mcp.config import Settings, get_settings
from veritas_claims_rag_mcp.mcp.server_stdio import handle_jsonrpc_line

_API_KEY_QUERY_RE = re.compile(r'([?&]apiKey=)[^&\s"]+', re.IGNORECASE)


class SensitiveQueryParamFilter(logging.Filter):
    """Sanitize ?apiKey=... to ?apiKey=*** in access logs."""

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        if "apiKey=" in message or "apikey=" in message.lower():
            record.msg = _API_KEY_QUERY_RE.sub(r"\1***", message)
            record.args = ()
        return True


def attach_access_log_filter() -> None:
    """Attach SensitiveQueryParamFilter idempotently to uvicorn.access logger."""
    access_logger = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, SensitiveQueryParamFilter) for f in access_logger.filters):
        access_logger.addFilter(SensitiveQueryParamFilter())


class _PayloadTooLargeError(Exception):
    """Internal sentinel raised when streaming request body exceeds max bytes."""


class MaxBodySizeMiddleware:
    """Dual-layer 10MB incoming body-size defense (Content-Length + streaming counter)."""

    def __init__(self, app: ASGIApp, max_body_bytes: int) -> None:
        self.app = app
        self._max_body_bytes = max_body_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = {k.lower(): v for k, v in scope.get("headers", [])}
        content_length_raw = headers.get(b"content-length")
        if content_length_raw is not None:
            try:
                content_length = int(content_length_raw.decode("ascii"))
                if content_length < 0:
                    raise ValueError("negative content-length")
                if content_length > self._max_body_bytes:
                    resp = JSONResponse(
                        status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                        content={"detail": "Payload exceeds 10MB ceiling."},
                    )
                    await resp(scope, receive, send)
                    return
            except ValueError:
                resp = JSONResponse(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    content={"detail": "Invalid Content-Length header."},
                )
                await resp(scope, receive, send)
                return

        received_bytes = 0
        response_started = False

        async def limited_receive() -> Message:
            nonlocal received_bytes
            message = await receive()
            if message["type"] == "http.request":
                body = message.get("body", b"")
                received_bytes += len(body)
                if received_bytes > self._max_body_bytes:
                    raise _PayloadTooLargeError()
            return message

        async def guarded_send(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, guarded_send)
        except _PayloadTooLargeError:
            if not response_started:
                resp = JSONResponse(
                    status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    content={"detail": "Streaming payload exceeds 10MB ceiling."},
                )
                await resp(scope, receive, send)


def _extract_api_key(request: Request) -> str:
    auth_header = request.headers.get("authorization", "")
    if auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip()
    x_api_key = request.headers.get("x-api-key")
    if x_api_key:
        return x_api_key.strip()
    return request.query_params.get("apiKey", "").strip()


def _verify_auth(request: Request, settings: Settings) -> None:
    if not settings.REQUIRE_AUTH and settings.ENVIRONMENT.strip().lower() != "production":
        return
    expected = settings.MCP_API_KEY.strip()
    provided = _extract_api_key(request)
    if not expected or not provided or not hmac.compare_digest(provided, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unauthorized: invalid or missing MCP_API_KEY.",
        )


def wal_checkpoint_truncate(db_path: Path | str) -> bool:
    """Execute PRAGMA wal_checkpoint(TRUNCATE) under FileLock if the SQLite database exists."""
    target = Path(db_path)
    if str(target) == ":memory:" or not target.exists():
        return False
    lock = FileLock(f"{target}.lock", timeout=5.0)
    with lock:
        conn = sqlite3.connect(str(target), timeout=5.0)
        try:
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
            conn.commit()
            return True
        finally:
            conn.close()


def _probe_db_health(db_path: Path | str) -> str:
    if str(db_path) == ":memory:":
        return "ok"
    target = Path(db_path)
    if not target.exists():
        return "uninitialized"
    conn = sqlite3.connect(str(target), timeout=2.0)
    try:
        conn.execute("SELECT 1;").fetchone()
        return "ok"
    finally:
        conn.close()


def _register_graceful_signals(shutdown_event: asyncio.Event) -> None:
    """Register SIGTERM/SIGINT handlers to trigger clean SSE drainage."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return

    def _on_signal(*_args: object) -> None:
        if not shutdown_event.is_set():
            shutdown_event.set()

    for sig in (signal.SIGINT, getattr(signal, "SIGTERM", None)):
        if sig is None:
            continue
        try:
            loop.add_signal_handler(sig, _on_signal)
        except (NotImplementedError, RuntimeError, ValueError):
            if sys.platform == "win32":
                with contextlib.suppress(ValueError, OSError):
                    signal.signal(sig, _on_signal)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build and configure the FastAPI + SSE MCP server."""
    cfg = settings or get_settings()
    attach_access_log_filter()

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        shutdown_event = asyncio.Event()
        application.state.shutdown_event = shutdown_event
        application.state.active_sse_streams = 0
        _register_graceful_signals(shutdown_event)
        try:
            yield
        finally:
            shutdown_event.set()
            for _ in range(20):
                if application.state.active_sse_streams <= 0:
                    break
                await asyncio.sleep(0.05)
            await asyncio.to_thread(wal_checkpoint_truncate, cfg.DB_PATH)

    app = FastAPI(
        title="Veritas Claims RAG & MCP Server",
        version=__version__,
        lifespan=lifespan,
    )
    app.state.shutdown_event = asyncio.Event()
    app.state.active_sse_streams = 0
    app.add_middleware(MaxBodySizeMiddleware, max_body_bytes=cfg.MAX_PAYLOAD_SIZE_BYTES)

    @app.get("/v1/health")
    @app.get("/health")
    async def health() -> dict[str, Any]:
        db_status = await asyncio.to_thread(_probe_db_health, cfg.DB_PATH)
        return {
            "status": "ok",
            "version": __version__,
            "db_status": db_status,
            "active_sse_streams": int(getattr(app.state, "active_sse_streams", 0)),
        }

    @app.get("/v1/ready")
    @app.get("/ready")
    async def ready() -> dict[str, Any]:
        return {
            "status": "ready",
            "model": cfg.GEMINI_MODEL_NAME,
            "environment": cfg.ENVIRONMENT,
        }

    @app.get("/v1/sse")
    @app.get("/sse")
    async def sse_endpoint(request: Request) -> StreamingResponse:
        _verify_auth(request, cfg)
        keepalive = request.query_params.get("keepalive", "").lower() in {"1", "true", "yes"}
        shutdown_event: asyncio.Event = app.state.shutdown_event

        async def event_stream() -> AsyncIterator[str]:
            app.state.active_sse_streams += 1
            try:
                yield "event: endpoint\ndata: /v1/messages\n\n"
                if keepalive:
                    while not shutdown_event.is_set():
                        if await request.is_disconnected():
                            break
                        try:
                            await asyncio.wait_for(shutdown_event.wait(), timeout=0.1)
                        except TimeoutError:
                            yield ": keepalive\n\n"
            finally:
                app.state.active_sse_streams = max(0, app.state.active_sse_streams - 1)

        return StreamingResponse(event_stream(), media_type="text/event-stream")

    @app.post("/v1/messages")
    @app.post("/messages")
    async def messages_endpoint(request: Request) -> JSONResponse:
        _verify_auth(request, cfg)
        raw_bytes = await request.body()
        try:
            raw_text = raw_bytes.decode("utf-8")
        except UnicodeDecodeError:
            return JSONResponse(
                content={
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32700, "message": "Parse error: invalid UTF-8 sequence."},
                }
            )
        response = await asyncio.to_thread(
            handle_jsonrpc_line,
            raw_text,
            cfg.MAX_PAYLOAD_SIZE_BYTES,
            cfg,
        )
        if response is None:
            return JSONResponse(
                status_code=status.HTTP_202_ACCEPTED,
                content={"status": "accepted"},
            )
        return JSONResponse(content=response)

    return app


__all__ = [
    "MaxBodySizeMiddleware",
    "SensitiveQueryParamFilter",
    "Send",
    "attach_access_log_filter",
    "create_app",
    "wal_checkpoint_truncate",
]
