import os
import threading
from collections.abc import Generator
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from typing import Any

from sqlalchemy import Connection, create_engine, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.pool import StaticPool

from app.data.models import metadata

_initialized_databases: set[str] = set()
_initialization_lock = threading.Lock()


def database_path() -> str:
    path = os.environ.get("CAREERPILOT_DATABASE_PATH", "careerpilot.sqlite3")
    if path == ":memory:":
        raise RuntimeError(
            "CAREERPILOT_DATABASE_PATH must be file-backed for persistence."
        )
    return str(Path(path).expanduser())


def database_url() -> str:
    configured_url = os.environ.get("CAREERPILOT_DATABASE_URL")
    if configured_url:
        return configured_url
    return "sqlite:///" + str(Path(database_path()).resolve())


@lru_cache(maxsize=8)
def _engine_for(url: str) -> Engine:
    if url.startswith("sqlite:///"):
        path = url.removeprefix("sqlite:///")
        if path != ":memory:":
            database_file = Path(path)
            database_file.parent.mkdir(
                parents=True,
                exist_ok=True,
                mode=0o700,
            )
            try:
                descriptor = os.open(
                    path,
                    os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                    0o600,
                )
            except FileExistsError:
                os.chmod(path, 0o600)
            else:
                os.close(descriptor)
        options: dict[str, Any] = {
            "connect_args": {"check_same_thread": False, "timeout": 10},
        }
        if path == ":memory:":
            options["poolclass"] = StaticPool
        return create_engine(url, **options)
    return create_engine(url, pool_pre_ping=True, pool_recycle=1800)


def _ensure_local_schema(engine: Engine, url: str) -> None:
    if not url.startswith("sqlite:///") and os.environ.get(
        "CAREERPILOT_AUTO_CREATE_SCHEMA"
    ) != "true":
        return
    with _initialization_lock:
        if url not in _initialized_databases:
            metadata.create_all(engine)
            _initialized_databases.add(url)


@contextmanager
def connect() -> Generator[Connection, None, None]:
    url = database_url()
    engine = _engine_for(url)
    _ensure_local_schema(engine, url)
    with engine.begin() as connection:
        yield connection


def database_check() -> None:
    url = database_url()
    engine = _engine_for(url)
    _ensure_local_schema(engine, url)
    required_tables = {
        "shortlist_entries",
        "chat_messages",
        "rate_limit_buckets",
        "jobs",
    }
    missing = required_tables - set(inspect(engine).get_table_names())
    if missing:
        raise RuntimeError("Database schema is not migrated.")
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))


def clear_user_data(user_id: str) -> None:
    with connect() as connection:
        connection.execute(
            text("DELETE FROM shortlist_entries WHERE user_id = :user_id"),
            {"user_id": user_id},
        )
        connection.execute(
            text("DELETE FROM chat_messages WHERE user_id = :user_id"),
            {"user_id": user_id},
        )
        connection.execute(
            text("DELETE FROM rate_limit_buckets WHERE user_id = :user_id"),
            {"user_id": user_id},
        )
