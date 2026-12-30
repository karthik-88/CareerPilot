import contextvars
import json
import logging
import os
from datetime import UTC, datetime
from uuid import uuid4

from prometheus_client import Counter, Histogram, generate_latest

request_id_context: contextvars.ContextVar[str] = contextvars.ContextVar(
    "careerpilot_request_id",
    default="-",
)
http_requests = Counter(
    "careerpilot_http_requests_total",
    "Completed HTTP requests.",
    ("method", "route", "status"),
)
http_request_duration = Histogram(
    "careerpilot_http_request_duration_seconds",
    "HTTP request duration in seconds.",
    ("method", "route"),
)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": request_id_context.get(),
        }
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        for field in (
            "http_method",
            "http_route",
            "http_status",
            "http_duration_seconds",
        ):
            value = getattr(record, field, None)
            if value is not None:
                entry[field] = value
        return json.dumps(entry, ensure_ascii=True)


def configure_logging() -> None:
    if os.environ.get("CAREERPILOT_LOG_FORMAT", "").lower() != "json":
        return
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    logging.basicConfig(
        level=os.environ.get("CAREERPILOT_LOG_LEVEL", "INFO"),
        handlers=[handler],
        force=True,
    )


def route_template(scope: dict) -> str:
    route = scope.get("route")
    return getattr(route, "path", "unmatched")


def record_request(method: str, route: str, status: int, duration: float) -> None:
    http_requests.labels(method, route, str(status)).inc()
    http_request_duration.labels(method, route).observe(duration)


def new_request_id() -> str:
    return str(uuid4())


def prometheus_response_body() -> bytes:
    return generate_latest()
