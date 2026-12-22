"""Request duration logging for the backend HTTP API."""

import logging
from collections.abc import AsyncIterator
from unittest.mock import patch

import pytest
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from httpx import ASGITransport, AsyncClient

from app.api.middleware import RequestDurationMiddleware, logger


@pytest.mark.anyio
async def test_streaming_duration(caplog: pytest.LogCaptureFixture) -> None:
    """Log once after the final chunk without exposing query parameters."""
    app: FastAPI = FastAPI()
    app.add_middleware(RequestDurationMiddleware)
    now: float = 10.0

    async def chunks() -> AsyncIterator[bytes]:
        nonlocal now
        yield b"first"
        now += 0.125
        yield b"last"

    @app.get("/api/v1/items")
    async def items() -> StreamingResponse:
        return StreamingResponse(chunks())

    caplog.set_level(logging.INFO, logger=logger.name)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        with patch("app.api.middleware.perf_counter", side_effect=lambda: now):
            assert (await client.get("/api/v1/items?token=secret")).content == b"firstlast"

    assert [r.getMessage() for r in caplog.records if r.name == logger.name] == [
        "GET /api/v1/items status=200 duration_ms=125.00"
    ]


@pytest.mark.anyio
@pytest.mark.parametrize(("path", "status"), [("/api/v1/missing", 404), ("/mcp/v1/error", 500)])
async def test_error_duration(path: str, status: int, caplog: pytest.LogCaptureFixture) -> None:
    """Preserve error responses and log both handled and unhandled failures."""
    app: FastAPI = FastAPI()
    app.add_middleware(RequestDurationMiddleware)

    @app.post("/mcp/v1/error")
    async def fail() -> None:
        raise RuntimeError("failed")

    caplog.set_level(logging.INFO, logger=logger.name)
    transport: ASGITransport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        assert (await client.post(path)).status_code == status

    messages: list[str] = [r.getMessage() for r in caplog.records if r.name == logger.name]
    assert len(messages) == 1
    assert messages[0].startswith(f"POST {path} status={status} duration_ms=")
