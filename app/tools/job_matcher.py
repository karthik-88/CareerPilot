from collections.abc import Iterable, Mapping

from app.data.job_repository import job_data_mode, list_jobs
from app.tools.skill_extractor import canonicalize_skill


def match_jobs(
    resume_skills: Iterable[str],
    job_list: Iterable[Mapping] | None = None,
) -> list[dict]:
    """Rank available jobs by the share of required skills matched."""
    normalized_resume_skills = {
        canonicalize_skill(skill).casefold()
        for skill in resume_skills
    }
    results = []

    for job in list_jobs() if job_list is None else job_list:
        required_skills = list(job["skills"])
        matched_skills = [
            skill
            for skill in required_skills
            if canonicalize_skill(skill).casefold()
            in normalized_resume_skills
        ]
        missing_skills = [
            skill
            for skill in required_skills
            if canonicalize_skill(skill).casefold()
            not in normalized_resume_skills
        ]
        score = (
            round(100 * len(matched_skills) / len(required_skills))
            if required_skills
            else 0
        )
        results.append(
            {
                "job": dict(job),
                "score": score,
                "matched_skills": matched_skills,
                "missing_skills": missing_skills,
                "fictional": job_data_mode() == "demo",
            }
        )

    return sorted(results, key=lambda result: result["score"], reverse=True)
