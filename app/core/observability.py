"""Structured application logs and Prometheus instruments."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from typing import Any

from prometheus_client import Counter, Gauge, Histogram, generate_latest

HTTP_REQUESTS = Counter(
    "library_lms_http_requests_total",
    "HTTP requests served by Library LMS.",
    ("method", "route", "status"),
)
HTTP_REQUEST_DURATION = Histogram(
    "library_lms_http_request_duration_seconds",
    "HTTP request duration in seconds.",
    ("method", "route"),
)
APP_UP = Gauge("library_lms_app_up", "Whether the application process is running.")
CATALOG_BOOKS = Gauge("library_lms_catalog_books", "Number of books in the library catalog.")
ACTIVE_RESERVATIONS = Gauge(
    "library_lms_active_reservations", "Number of active book reservations."
)
WAITING_READERS = Gauge(
    "library_lms_waiting_readers", "Number of readers waiting in the book queue."
)
BUSINESS_DATA_AVAILABLE = Gauge(
    "library_lms_business_data_available", "Whether business metrics could query PostgreSQL."
)
APP_UP.set(1)


class StructuredFormatter(logging.Formatter):
    """Format app events as one JSON object per line."""

    def format(self, record: logging.LogRecord) -> str:
        event: dict[str, Any] = getattr(record, "event_data", {})
        return json.dumps(
            {
                "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
                "level": record.levelname.lower(),
                **event,
            },
            ensure_ascii=False,
            separators=(",", ":"),
        )


def configure_logging() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(StructuredFormatter())
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(logging.INFO)


def prometheus_payload() -> bytes:
    """Refresh low-cardinality domain gauges and render all metrics."""
    from app.core.database import get_db

    try:
        with get_db() as db:
            CATALOG_BOOKS.set(db.execute("SELECT COUNT(*) AS count FROM books").fetchone()["count"])
            ACTIVE_RESERVATIONS.set(
                db.execute(
                    "SELECT COUNT(*) AS count FROM reservations WHERE status='ACTIVE'"
                ).fetchone()["count"]
            )
            WAITING_READERS.set(
                db.execute(
                    "SELECT COUNT(*) AS count FROM book_queue WHERE status IN ('WAITING', 'NOTIFIED')"
                ).fetchone()["count"]
            )
        BUSINESS_DATA_AVAILABLE.set(1)
    except Exception:
        BUSINESS_DATA_AVAILABLE.set(0)
    return generate_latest()
