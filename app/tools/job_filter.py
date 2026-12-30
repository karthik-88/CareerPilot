
import re

from app.data.job_repository import list_jobs


_EXPERIENCE_RANGE = re.compile(
    r"^(\d+(?:\.\d+)?)\s*(?:-|to|–|—)\s*"
    r"(\d+(?:\.\d+)?)\s*(?:years?|yrs?)?$",
    re.IGNORECASE,
)


def _experience_matches(requested: str, actual: str) -> bool:
    requested_value = " ".join(requested.casefold().split())
    actual_value = " ".join(actual.casefold().split())

    if requested_value in {"fresher", "entry level", "entry-level"}:
        actual_range = _EXPERIENCE_RANGE.fullmatch(actual_value)
        return actual_range is not None and float(actual_range.group(1)) == 0

    requested_range = _EXPERIENCE_RANGE.fullmatch(requested_value)
    actual_range = _EXPERIENCE_RANGE.fullmatch(actual_value)
    if requested_range and actual_range:
        return (
            float(requested_range.group(1)) == float(actual_range.group(1))
            and float(requested_range.group(2)) == float(actual_range.group(2))
        )

    return requested_value == actual_value


def filter_jobs(
    role=None,
    location=None,
    experience=None,
    skills=None,
    remote=None
):
    """Filter the configured job catalog using optional criteria."""

    if role is not None and (
        not isinstance(role, str) or not role.strip()
    ):
        raise ValueError("Role must be a non-empty string")

    if location is not None and (
        not isinstance(location, str) or not location.strip()
    ):
        raise ValueError("Location must be a non-empty string")

    if experience is not None and (
        not isinstance(experience, str) or not experience.strip()
    ):
        raise ValueError("Experience must be a non-empty string")

    if skills is not None:
        if not isinstance(skills, list) or not skills:
            raise ValueError("Skills must be a non-empty list")

        if any(not isinstance(s, str) or not s.strip() for s in skills):
            raise ValueError("Every skill must be a non-empty string")

    if remote is not None and not isinstance(remote, bool):
        raise ValueError("Remote must be a boolean")

    if all(value is None for value in (
        role, location, experience, skills, remote
    )):
        raise ValueError("At least one filter must be provided")

    results = []

    for job in list_jobs():
        if role and role.strip().casefold() not in job["role"].casefold():
            continue

        if (
            location
            and location.strip().casefold() not in job["location"].casefold()
        ):
            continue

        if experience:
            if not _experience_matches(experience, job["experience"]):
                continue

        if skills:
            available_skills = {
                skill.strip().casefold() for skill in job["skills"]
            }

            required_skills = {
                skill.strip().casefold() for skill in skills
            }

            if not required_skills.issubset(available_skills):
                continue

        if remote is not None and job["remote"] != remote:
            continue

        results.append(job)

    return results
