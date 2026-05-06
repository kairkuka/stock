"""
Structured JSON request-logging middleware.

Each request gets a UUID `request_id` attached to `request.state` and echoed
in the `X-Request-ID` response header.  Every completed request is logged with:
  - request_id, method, path, status, latency_ms
  - client IP (from X-Forwarded-For if behind a proxy, else direct)
"""

from __future__ import annotations

import logging
import time
import uuid

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

logger = logging.getLogger("app.access")


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        request_id = str(uuid.uuid4())
        request.state.request_id = request_id

        # Prefer forwarded IP when behind a reverse proxy.
        client_ip = (
            request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
            or (request.client.host if request.client else "unknown")
        )

        t0 = time.monotonic()
        try:
            response: Response = await call_next(request)
            latency_ms = round((time.monotonic() - t0) * 1000, 2)

            logger.info(
                "request",
                extra={
                    "request_id": request_id,
                    "method":     request.method,
                    "path":       request.url.path,
                    "status":     response.status_code,
                    "latency_ms": latency_ms,
                    "client_ip":  client_ip,
                },
            )
            response.headers["X-Request-ID"] = request_id
            return response

        except Exception as exc:
            latency_ms = round((time.monotonic() - t0) * 1000, 2)
            logger.error(
                "request_error",
                extra={
                    "request_id": request_id,
                    "method":     request.method,
                    "path":       request.url.path,
                    "latency_ms": latency_ms,
                    "client_ip":  client_ip,
                    "error":      str(exc),
                },
            )
            raise
