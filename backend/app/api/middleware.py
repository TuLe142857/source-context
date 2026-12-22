"""HTTP middleware for the backend API."""

import logging
from time import perf_counter
from urllib.parse import quote

from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger: logging.Logger = logging.getLogger(__name__)


class RequestDurationMiddleware:
    """Log elapsed time through the last response chunk, excluding background tasks."""

    def __init__(self, app: ASGIApp) -> None:
        self.app: ASGIApp = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        start: float = perf_counter()
        status_code: int = 500
        completed: bool = False

        def log_duration() -> None:
            duration_ms: float = (perf_counter() - start) * 1000
            logger.info(
                "%s %s status=%d duration_ms=%.2f", scope["method"], quote(scope["path"]), status_code, duration_ms
            )

        async def send_with_timing(message: Message) -> None:
            nonlocal status_code, completed
            if message["type"] == "http.response.start":
                status_code = message["status"]
            await send(message)
            if message["type"] == "http.response.body" and not message.get("more_body", False):
                completed = True
                log_duration()

        try:
            await self.app(scope, receive, send_with_timing)
        finally:
            # Unhandled exceptions reach Starlette's outer error handler after this middleware.
            if not completed:
                log_duration()
