
import pytest

from app.tools.job_filter import filter_jobs


def test_filter_by_role_and_location():
    results = filter_jobs(
        role="Python Developer",
        location="Bengaluru"
    )

    assert len(results) == 2


def test_filter_by_skills():
    results = filter_jobs(skills=["Python", "FastAPI"])

    assert len(results) == 1
    assert results[0]["id"] == 101


def test_filter_by_remote():
    results = filter_jobs(remote=True)

    assert all(job["remote"] for job in results)


def test_filter_by_experience():
    results = filter_jobs(experience="fresher")

    assert all(job["experience"].startswith("0") for job in results)


def test_filter_by_exact_experience_range():
    results = filter_jobs(experience="1–2 years")

    assert [job["id"] for job in results] == [103]


def test_experience_filter_does_not_use_ambiguous_substrings():
    assert filter_jobs(experience="1") == []


def test_filter_multiple_criteria():
    results = filter_jobs(
        role="Python Developer",
        location="Bengaluru",
        experience="0-1 years",
        skills=["Python", "Django"],
        remote=True
    )

    assert len(results) == 1
    assert results[0]["id"] == 104


def test_filter_returns_empty_for_no_match():
    results = filter_jobs(
        role="Data Scientist",
        location="Bengaluru"
    )

    assert results == []


def test_filter_requires_at_least_one_criterion():
    with pytest.raises(ValueError):
        filter_jobs()


def test_filter_rejects_invalid_remote():
    with pytest.raises(ValueError):
        filter_jobs(remote="yes")


def test_filter_rejects_invalid_skills():
    with pytest.raises(ValueError):
        filter_jobs(skills=["Python", 123])
