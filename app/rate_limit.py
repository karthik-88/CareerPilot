import os
import time

from fastapi import HTTPException

from app.data.store import connect


def enforce_chat_rate_limit(user_id: str) -> None:
    try:
        limit = int(os.environ.get(
            "CAREERPILOT_CHAT_RATE_LIMIT_PER_MINUTE",
            "10",
        ))
    except ValueError as error:
        raise RuntimeError(
            "CAREERPILOT_CHAT_RATE_LIMIT_PER_MINUTE must be an integer."
        ) from error

    if limit < 1:
        raise RuntimeError(
            "CAREERPILOT_CHAT_RATE_LIMIT_PER_MINUTE must be positive."
        )

    bucket = int(time.time() // 60)
    with connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            """
            SELECT request_count
            FROM rate_limit_buckets
            WHERE user_id = ? AND bucket = ?
            """,
            (user_id, bucket),
        ).fetchone()

        if row is not None and row["request_count"] >= limit:
            raise HTTPException(
                status_code=429,
                detail="Chat rate limit exceeded. Try again next minute.",
                headers={"Retry-After": str(60 - int(time.time() % 60))},
            )

        connection.execute(
            """
            INSERT INTO rate_limit_buckets (user_id, bucket, request_count)
            VALUES (?, ?, 1)
            ON CONFLICT(user_id, bucket)
            DO UPDATE SET request_count = request_count + 1
            """,
            (user_id, bucket),
        )
        connection.execute(
            "DELETE FROM rate_limit_buckets WHERE bucket < ?",
            (bucket - 1,),
        )
