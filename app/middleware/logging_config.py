"""
Configure root logging once at application startup.

Call `configure_logging()` before any logger is used.

JSON mode emits one JSON object per line — structured for log aggregators
(Datadog, Loki, CloudWatch, etc.).  Text mode is friendlier for local dev.
"""

from __future__ import annotations

import logging
import sys

from pythonjsonlogger import jsonlogger

from app.config import settings


class _RequestIdFilter(logging.Filter):
    """Ensure every record has a `request_id` field (defaults to '-')."""

    def filter(self, record: logging.LogRecord) -> bool:
        if not hasattr(record, "request_id"):
            record.request_id = "-"  # type: ignore[attr-defined]
        return True


def configure_logging() -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.addFilter(_RequestIdFilter())

    if settings.LOG_FORMAT == "json":
        formatter = jsonlogger.JsonFormatter(
            fmt="%(asctime)s %(name)s %(levelname)s %(message)s",
            rename_fields={
                "asctime":   "timestamp",
                "name":      "logger",
                "levelname": "level",
            },
            datefmt="%Y-%m-%dT%H:%M:%S",
        )
    else:
        formatter = logging.Formatter(
            "%(asctime)s %(levelname)-8s %(name)s — %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%S",
        )

    handler.setFormatter(formatter)

    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO))

    # Silence noisy third-party loggers.
    for noisy in ("uvicorn.access", "sqlalchemy.engine", "apscheduler"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
