from sqlalchemy import text

from app.data.store import connect
from app.tools.job_details import get_job_details
from app.tools.errors import ResourceNotFoundError

LOCAL_USER_ID = "local"


def add_to_shortlist(job_id: int, user_id: str = LOCAL_USER_ID) -> str:
    get_job_details(job_id)

    with connect() as connection:
        cursor = connection.execute(
            text("""
            INSERT INTO shortlist_entries (user_id, job_id)
            VALUES (:user_id, :job_id)
            ON CONFLICT (user_id, job_id) DO NOTHING
            """),
            {"user_id": user_id, "job_id": job_id},
        )

    if cursor.rowcount == 0:
        return "Job already shortlisted"

    return "Job added successfully"


def view_shortlist(user_id: str = LOCAL_USER_ID) -> list[dict]:
    with connect() as connection:
        rows = connection.execute(
            text("""
            SELECT job_id FROM shortlist_entries
            WHERE user_id = :user_id
            ORDER BY created_at, job_id
            """),
            {"user_id": user_id},
        ).mappings().all()

    return [get_job_details(row["job_id"]) for row in rows]


def remove_from_shortlist(
    job_id: int,
    user_id: str = LOCAL_USER_ID,
) -> str:
    get_job_details(job_id)

    with connect() as connection:
        cursor = connection.execute(
            text("""
            DELETE FROM shortlist_entries
            WHERE user_id = :user_id AND job_id = :job_id
            """),
            {"user_id": user_id, "job_id": job_id},
        )

    if cursor.rowcount == 0:
        raise ResourceNotFoundError(
            f"Job {job_id} is not in the shortlist."
        )

    return "Job removed successfully"


def clear_shortlist(user_id: str = LOCAL_USER_ID) -> None:
    with connect() as connection:
        connection.execute(
            text("DELETE FROM shortlist_entries WHERE user_id = :user_id"),
            {"user_id": user_id},
        )
