import hashlib
import html
import json
import logging
import os
import re
import time
from datetime import UTC, datetime
from typing import Any

import httpx
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy import text

from app.data.models import jobs as jobs_table
from app.data.store import connect
from app.tools.skill_extractor import extract_skills

logger = logging.getLogger(__name__)
SOURCE_TIMEOUT_SECONDS = 15
_BOARD_NAME = re.compile(r"^[A-Za-z0-9_-]{1,100}$")


def _configured_boards(name: str) -> list[str]:
    raw = os.environ.get(name, "")
    try:
        values = json.loads(raw) if raw.strip().startswith("[") else [
            item.strip() for item in raw.split(",") if item.strip()
        ]
    except json.JSONDecodeError as error:
        raise RuntimeError(
            f"{name} must be a comma-separated list or JSON array."
        ) from error
    if not isinstance(values, list) or any(
        not isinstance(value, str) or not _BOARD_NAME.fullmatch(value)
        for value in values
    ):
        raise RuntimeError(f"{name} contains an invalid board identifier.")
    return list(dict.fromkeys(values))


def _plain_text(value: str) -> str:
    without_tags = re.sub(r"<[^>]*>", " ", value or "")
    return " ".join(html.unescape(without_tags).split())


def _job_id(source: str, external_id: str) -> int:
    digest = hashlib.sha256(f"{source}:{external_id}".encode()).digest()
    return (1 << 32) + int.from_bytes(digest[:6], "big")


def _date(value: Any) -> datetime | None:
    if not value:
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value / 1000, tz=UTC)
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
    return None


def _remote(value: str) -> bool:
    return "remote" in value.casefold() or "work from home" in value.casefold()


def _request_json(
    client: httpx.Client,
    url: str,
    *,
    params: dict[str, str],
) -> Any:
    for attempt in range(3):
        try:
            response = client.get(url, params=params)
        except httpx.TransportError:
            if attempt == 2:
                raise
            time.sleep(2**attempt)
            continue

        if response.status_code not in {429, 500, 502, 503, 504}:
            response.raise_for_status()
            return response.json()
        if attempt == 2:
            response.raise_for_status()
        retry_after = response.headers.get("Retry-After")
        try:
            delay = min(5, max(0, int(retry_after))) if retry_after else 2**attempt
        except ValueError:
            delay = 2**attempt
        time.sleep(delay)
    raise RuntimeError("Job source request failed after retries.")


def _greenhouse_jobs(board: str, client: httpx.Client) -> list[dict[str, Any]]:
    payload = _request_json(
        client,
        f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs",
        params={"content": "true"},
    )
    if not isinstance(payload, dict) or not isinstance(payload.get("jobs"), list):
        raise ValueError(f"Greenhouse returned an invalid response for board {board}.")

    normalized = []
    for raw in payload["jobs"]:
        if not isinstance(raw, dict) or not raw.get("id") or not raw.get("title"):
            continue
        location = raw.get("location") or {}
        location_name = location.get("name", "") if isinstance(location, dict) else ""
        description = _plain_text(raw.get("content", ""))
        normalized.append({
            "source": "greenhouse",
            "external_id": f"{board}:{raw['id']}",
            "role": str(raw["title"])[:500],
            "company": board,
            "location": str(location_name)[:500] or "Not specified",
            "experience": "Not specified",
            "skills": extract_skills(description),
            "remote": _remote(f"{location_name} {description[:500]}"),
            "url": str(raw.get("absolute_url", "")),
            "description": description[:100_000],
            "posted_at": _date(raw.get("updated_at")),
        })
    return normalized


def _lever_jobs(site: str, client: httpx.Client) -> list[dict[str, Any]]:
    payload = _request_json(
        client,
        f"https://api.lever.co/v0/postings/{site}",
        params={"mode": "json"},
    )
    if not isinstance(payload, list):
        raise ValueError(f"Lever returned an invalid response for site {site}.")

    normalized = []
    for raw in payload:
        if not isinstance(raw, dict) or not raw.get("id") or not raw.get("text"):
            continue
        categories = raw.get("categories") or {}
        location = (
            categories.get("location", "")
            if isinstance(categories, dict)
            else ""
        )
        description = str(
            raw.get("descriptionPlain")
            or _plain_text(raw.get("description", ""))
        )
        workplace = str(raw.get("workplaceType", ""))
        normalized.append({
            "source": "lever",
            "external_id": f"{site}:{raw['id']}",
            "role": str(raw["text"])[:500],
            "company": site,
            "location": str(location)[:500] or "Not specified",
            "experience": "Not specified",
            "skills": extract_skills(description),
            "remote": _remote(f"{workplace} {location}"),
            "url": str(raw.get("hostedUrl", "")),
            "description": description[:100_000],
            "posted_at": _date(raw.get("createdAt")),
        })
    return normalized


def fetch_configured_jobs() -> list[dict[str, Any]]:
    greenhouse_boards = _configured_boards("CAREERPILOT_GREENHOUSE_BOARDS")
    lever_sites = _configured_boards("CAREERPILOT_LEVER_SITES")
    if not greenhouse_boards and not lever_sites:
        raise RuntimeError(
            "Configure CAREERPILOT_GREENHOUSE_BOARDS and/or "
            "CAREERPILOT_LEVER_SITES before syncing live jobs."
        )

    timeout = httpx.Timeout(SOURCE_TIMEOUT_SECONDS, connect=5)
    with httpx.Client(timeout=timeout, follow_redirects=False) as client:
        jobs = [
            job
            for board in greenhouse_boards
            for job in _greenhouse_jobs(board, client)
        ]
        jobs.extend(
            job
            for site in lever_sites
            for job in _lever_jobs(site, client)
        )
    if any(not job["url"].startswith("https://") for job in jobs):
        raise ValueError("A job source returned a listing without an HTTPS URL.")
    return jobs


def sync_jobs() -> int:
    fetched_jobs = fetch_configured_jobs()
    now = datetime.now(UTC)
    with connect() as connection:
        connection.execute(text("UPDATE jobs SET active = false"))
        for job in fetched_jobs:
            insert = (
                postgresql_insert
                if connection.dialect.name == "postgresql"
                else sqlite_insert
            )
            statement = insert(jobs_table).values(
                **job,
                id=_job_id(job["source"], job["external_id"]),
                last_seen_at=now,
                active=True,
            )
            statement = statement.on_conflict_do_update(
                index_elements=[jobs_table.c.source, jobs_table.c.external_id],
                set_={
                    column: getattr(statement.excluded, column)
                    for column in (
                        "role",
                        "company",
                        "location",
                        "experience",
                        "skills",
                        "remote",
                        "url",
                        "description",
                        "posted_at",
                        "last_seen_at",
                        "active",
                    )
                },
            )
            connection.execute(statement)
    logger.info("Synchronized %d live listings", len(fetched_jobs))
    return len(fetched_jobs)


def run_sync_loop(interval_seconds: int = 3600) -> None:
    while True:
        try:
            sync_jobs()
        except Exception:
            logger.exception("Live job synchronization failed")
        time.sleep(interval_seconds)
