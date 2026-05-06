"""
Standardised error response format for all exceptions.

Every error — validation, HTTP, rate-limit, unexpected — is serialised as:

    {
        "error": {
            "code":    "<snake_case_code>",
            "message": "<human-readable>",
            "details": {}           # optional extra context
        }
    }
"""

from __future__ import annotations

import logging

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("app.errors")

# ── HTTP status → error code mapping ─────────────────────────────────────────

_STATUS_CODES: dict[int, str] = {
    400: "bad_request",
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    422: "validation_error",
    429: "rate_limit_exceeded",
    500: "internal_error",
    503: "service_unavailable",
}


def _error_response(
    code: str,
    message: str,
    status_code: int,
    details: dict | None = None,
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "code":    code,
                "message": message,
                "details": details or {},
            }
        },
    )


def _request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "-")


# ── Exception handlers ────────────────────────────────────────────────────────

async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    code = _STATUS_CODES.get(exc.status_code, "error")
    if exc.status_code >= 500:
        logger.error(
            "http_exception",
            extra={
                "request_id": _request_id(request),
                "status":     exc.status_code,
                "detail":     str(exc.detail),
                "path":       request.url.path,
            },
        )
    return _error_response(code, str(exc.detail), exc.status_code)


async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    logger.warning(
        "validation_error",
        extra={
            "request_id": _request_id(request),
            "path":       request.url.path,
            "errors":     exc.errors(),
        },
    )
    return _error_response(
        code="validation_error",
        message="Request validation failed",
        status_code=422,
        details={"errors": exc.errors()},
    )


async def rate_limit_handler(request: Request, exc: RateLimitExceeded) -> JSONResponse:
    logger.warning(
        "rate_limit_exceeded",
        extra={
            "request_id": _request_id(request),
            "path":       request.url.path,
            "limit":      str(exc),
        },
    )
    return _error_response(
        code="rate_limit_exceeded",
        message=f"Too many requests. Limit: {exc.detail}",
        status_code=429,
    )


async def sqlalchemy_exception_handler(request: Request, exc: SQLAlchemyError) -> JSONResponse:
    logger.exception(
        "database_error",
        extra={
            "request_id": _request_id(request),
            "path":       request.url.path,
        },
    )
    return _error_response(
        code="database_error",
        message="A database error occurred",
        status_code=503,
    )


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception(
        "unhandled_exception",
        extra={
            "request_id": _request_id(request),
            "path":       request.url.path,
            "exc_type":   type(exc).__name__,
        },
    )
    return _error_response(
        code="internal_error",
        message="An unexpected error occurred",
        status_code=500,
    )
