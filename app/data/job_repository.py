import json
import os
from typing import Any

from sqlalchemy import text

from app.data.sample_jobs import jobs as sample_jobs
from app.data.store import connect
from app.tools.errors import ResourceNotFoundError


def job_data_mode() -> str:
    mode = os.environ.get("CAREERPILOT_JOB_DATA_MODE", "demo").strip().lower()
    if mode not in {"demo", "live"}:
        raise RuntimeError("CAREERPILOT_JOB_DATA_MODE must be 'demo' or 'live'.")
    return mode


def _job_from_row(row: Any, include_description: bool = False) -> dict:
    skills = row["skills"]
    if isinstance(skills, str):
        skills = json.loads(skills)
    job = {
        "id": row["id"],
        "role": row["role"],
        "company": row["company"],
        "location": row["location"],
        "experience": row["experience"],
        "skills": skills,
        "remote": row["remote"],
        "source": row["source"],
        "url": row["url"],
    }
    if include_description:
        job["description"] = row["description"]
    return job


def list_jobs() -> list[dict]:
    if job_data_mode() == "demo":
        return [dict(job) for job in sample_jobs]
    with connect() as connection:
        rows = connection.execute(
            text("""
            SELECT id, source, role, company, location, experience, skills,
                   remote, url
            FROM jobs
            WHERE active = true
            ORDER BY posted_at DESC NULLS LAST, id
            """)
        ).mappings().all()
    return [_job_from_row(row) for row in rows]


def get_job(job_id: int) -> dict:
    if job_data_mode() == "demo":
        for job in sample_jobs:
            if job["id"] == job_id:
                return dict(job)
    else:
        with connect() as connection:
            row = connection.execute(
                text("""
                SELECT id, source, role, company, location, experience, skills,
                       remote, url, description
                FROM jobs
                WHERE id = :job_id AND active = true
                """),
                {"job_id": job_id},
            ).mappings().first()
        if row is not None:
            return _job_from_row(row, include_description=True)
    raise ResourceNotFoundError(f"Job with ID {job_id} not found")
