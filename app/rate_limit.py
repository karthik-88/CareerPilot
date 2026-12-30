import hashlib
import logging
import os
import time
from functools import lru_cache

import redis
from fastapi import HTTPException
from sqlalchemy import text

from app.data.store import connect

logger = logging.getLogger(__name__)

@lru_cache(maxsize=4)
def _redis_client(url: str) -> redis.Redis:
    return redis.Redis.from_url(url, decode_responses=True, socket_timeout=2)


def _configured_limit() -> int:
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
    return limit


def enforce_chat_rate_limit(user_id: str) -> None:
    limit = _configured_limit()
    now = time.time()
    bucket = int(now // 60)
    remaining = max(1, 60 - int(now % 60))
    redis_url = os.environ.get("CAREERPILOT_REDIS_URL")

    if redis_url:
        user_hash = hashlib.sha256(user_id.encode("utf-8")).hexdigest()
        key = f"careerpilot:chat:{user_hash}:{bucket}"
        try:
            client = _redis_client(redis_url)
            client.set(key, 0, nx=True, ex=120)
            count = client.incr(key)
        except (redis.RedisError, ValueError) as error:
            logger.exception("Shared chat rate limiter is unavailable")
            raise HTTPException(
                status_code=503,
                detail="Chat rate limiting is temporarily unavailable.",
            ) from error
    else:
        with connect() as connection:
            row = connection.execute(
                text("""
                INSERT INTO rate_limit_buckets (user_id, bucket, request_count)
                VALUES (:user_id, :bucket, 1)
                ON CONFLICT (user_id, bucket)
                DO UPDATE SET request_count = rate_limit_buckets.request_count + 1
                RETURNING request_count
                """),
                {"user_id": user_id, "bucket": bucket},
            ).mappings().one()
            connection.execute(
                text("DELETE FROM rate_limit_buckets WHERE bucket < :oldest"),
                {"oldest": bucket - 1},
            )
            count = row["request_count"]

    if count > limit:
        raise HTTPException(
            status_code=429,
            detail="Chat rate limit exceeded. Try again next minute.",
            headers={"Retry-After": str(remaining)},
        )


def rate_limit_backend_ready() -> bool:
    try:
        _configured_limit()
    except RuntimeError:
        logger.exception("Chat rate limit configuration is invalid")
        return False
    redis_url = os.environ.get("CAREERPILOT_REDIS_URL")
    if not redis_url:
        return os.environ.get("CAREERPILOT_DATABASE_URL", "sqlite:").startswith(
            "sqlite:"
        )
    try:
        return bool(_redis_client(redis_url).ping())
    except (redis.RedisError, ValueError):
        logger.exception("Shared chat rate limiter readiness check failed")
        return False
