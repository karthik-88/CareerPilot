
from app.data.job_repository import get_job


def get_job_details(job_id):
    if not isinstance(job_id, int) or isinstance(job_id, bool) or job_id <= 0:
        raise ValueError("Job ID must be a positive integer")
    return get_job(job_id)