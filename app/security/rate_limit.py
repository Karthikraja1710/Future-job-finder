"""Simple in-memory sliding-window rate limiter middleware."""

from __future__ import annotations

import time
from collections import defaultdict, deque

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Lightweight per-IP rate limiter for API endpoints."""

    def __init__(self, app, requests_per_minute: int = 120) -> None:
        super().__init__(app)
        self.rpm = requests_per_minute
        self.buckets: dict[str, deque[float]] = defaultdict(deque)

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if not path.startswith("/api/"):
            return await call_next(request)

        ip = request.client.host if request.client else "unknown"
        now = time.monotonic()
        window_start = now - 60.0
        bucket = self.buckets[ip]
        while bucket and bucket[0] < window_start:
            bucket.popleft()

        if len(bucket) >= self.rpm:
            return JSONResponse(
                status_code=429,
                content={
                    "error": {
                        "code": "rate_limit_exceeded",
                        "message": f"Rate limit exceeded ({self.rpm} requests/minute). Please retry shortly.",
                    }
                },
            )
        bucket.append(now)
        return await call_next(request)
