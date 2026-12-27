import os
import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path


def database_path() -> str:
    path = os.environ.get(
        "CAREERPILOT_DATABASE_PATH",
        "careerpilot.sqlite3",
    )
    if path == ":memory:":
        raise RuntimeError(
            "CAREERPILOT_DATABASE_PATH must be file-backed for persistence."
        )
    return str(Path(path).expanduser())


@contextmanager
def connect() -> Generator[sqlite3.Connection, None, None]:
    path = database_path()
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

    connection = sqlite3.connect(path, timeout=10)
    connection.row_factory = sqlite3.Row
    try:
        initialize(connection)
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def initialize(connection: sqlite3.Connection) -> None:
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS shortlist_entries (
            user_id TEXT NOT NULL,
            job_id INTEGER NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (user_id, job_id)
        );

        CREATE TABLE IF NOT EXISTS chat_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            conversation_id TEXT NOT NULL,
            role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
            content TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE INDEX IF NOT EXISTS chat_messages_owner
            ON chat_messages (user_id, conversation_id, id);

        CREATE TABLE IF NOT EXISTS rate_limit_buckets (
            user_id TEXT NOT NULL,
            bucket INTEGER NOT NULL,
            request_count INTEGER NOT NULL,
            PRIMARY KEY (user_id, bucket)
        );
        """
    )


def clear_user_data(user_id: str) -> None:
    with connect() as connection:
        connection.execute(
            "DELETE FROM shortlist_entries WHERE user_id = ?",
            (user_id,),
        )
        connection.execute(
            "DELETE FROM chat_messages WHERE user_id = ?",
            (user_id,),
        )
