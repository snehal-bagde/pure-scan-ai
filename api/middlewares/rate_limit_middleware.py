"""Middleware: 60 req/min per IP, sliding window, in-memory. Exempts /health."""
import time
from collections import deque, defaultdict

import structlog
from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

logger = structlog.get_logger()

_RATE_LIMIT = 60
_WINDOW_SECONDS = 60
_EXEMPT_PATHS = {"/health", "/metrics"}


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, rate_limit: int = _RATE_LIMIT, window: int = _WINDOW_SECONDS):
        super().__init__(app)
        self._rate_limit = rate_limit
        self._window = window
        # ip -> deque of request timestamps
        self._requests: dict[str, deque] = defaultdict(deque)

    async def dispatch(self, request: Request, call_next) -> Response:
        if request.url.path in _EXEMPT_PATHS:
            return await call_next(request)

        ip = request.client.host if request.client else "unknown"
        now = time.time()
        window_start = now - self._window

        timestamps = self._requests[ip]
        # Drop timestamps older than the window
        while timestamps and timestamps[0] < window_start:
            timestamps.popleft()

        if len(timestamps) >= self._rate_limit:
            logger.warning("rate_limit.exceeded", ip=ip, count=len(timestamps))
            return JSONResponse(
                status_code=429,
                content={"error": "Rate limit exceeded", "code": "RATE_LIMIT_EXCEEDED", "details": {}},
            )

        timestamps.append(now)
        return await call_next(request)
