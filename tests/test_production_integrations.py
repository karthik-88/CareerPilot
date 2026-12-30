import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.data import job_sources
from app.data.job_repository import list_jobs
from app.data.maintenance import purge_expired_chat
from app.data.models import chat_messages
from app.data.store import connect, database_check
from app.rate_limit import enforce_chat_rate_limit
from sqlalchemy import select


pytestmark = pytest.mark.skipif(
    not os.environ.get("CAREERPILOT_DATABASE_URL", "").startswith("postgresql"),
    reason="PostgreSQL integration service is not configured.",
)


def test_postgres_migrations_and_live_job_repository(monkeypatch):
    database_check()
    monkeypatch.setenv("CAREERPILOT_JOB_DATA_MODE", "live")
    monkeypatch.setattr(
        job_sources,
        "fetch_configured_jobs",
        lambda: [
            {
                "source": "greenhouse",
                "external_id": f"ci:{uuid4()}",
                "role": "CI Test Engineer",
                "company": "CareerPilot CI",
                "location": "Remote",
                "experience": "Not specified",
                "skills": ["Python"],
                "remote": True,
                "url": "https://boards.greenhouse.io/ci/job",
                "description": "Python integration fixture",
                "posted_at": None,
            }
        ],
    )

    assert job_sources.sync_jobs() == 1
    assert list_jobs()[0]["company"] == "CareerPilot CI"


def test_redis_rate_limit_is_shared_and_enforced(monkeypatch):
    redis_url = os.environ.get("CAREERPILOT_TEST_REDIS_URL")
    if not redis_url:
        pytest.skip("Redis integration service is not configured.")
    monkeypatch.setenv("CAREERPILOT_REDIS_URL", redis_url)
    monkeypatch.setenv("CAREERPILOT_CHAT_RATE_LIMIT_PER_MINUTE", "1")
    user_id = f"ci-{uuid4()}"

    enforce_chat_rate_limit(user_id)
    with pytest.raises(HTTPException) as error:
        enforce_chat_rate_limit(user_id)

    assert error.value.status_code == 429


def test_postgres_rate_limit_fallback_is_atomic(monkeypatch):
    monkeypatch.delenv("CAREERPILOT_REDIS_URL", raising=False)
    monkeypatch.setenv("CAREERPILOT_CHAT_RATE_LIMIT_PER_MINUTE", "1")
    user_id = f"ci-postgres-{uuid4()}"

    enforce_chat_rate_limit(user_id)
    with pytest.raises(HTTPException) as error:
        enforce_chat_rate_limit(user_id)

    assert error.value.status_code == 429


def test_postgres_chat_retention_deletes_expired_rows(monkeypatch):
    monkeypatch.setenv("CAREERPILOT_CHAT_RETENTION_DAYS", "90")
    user_id = f"ci-retention-{uuid4()}"
    with connect() as connection:
        connection.execute(
            chat_messages.insert().values(
                user_id=user_id,
                conversation_id=str(uuid4()),
                role="user",
                content="expired",
                created_at=datetime.now(UTC) - timedelta(days=100),
            )
        )

    purge_expired_chat()
    with connect() as connection:
        remaining = connection.execute(
            select(chat_messages.c.id).where(chat_messages.c.user_id == user_id)
        ).first()

    assert remaining is None
