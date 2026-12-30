import httpx

from app.data import job_sources
from app.data.job_repository import list_jobs


def test_greenhouse_payload_is_normalized():
    response = httpx.Response(
        200,
        request=httpx.Request("GET", "https://boards-api.greenhouse.io"),
        json={
            "jobs": [
                {
                    "id": 42,
                    "title": "Python Engineer",
                    "location": {"name": "Remote"},
                    "absolute_url": "https://boards.greenhouse.io/acme/jobs/42",
                    "content": "<p>Use Python, FastAPI, and SQL</p>",
                    "updated_at": "2026-12-01T10:00:00Z",
                }
            ]
        },
    )

    class FakeClient:
        def get(self, *args, **kwargs):
            return response

    listing = job_sources._greenhouse_jobs("acme", FakeClient())[0]

    assert listing["source"] == "greenhouse"
    assert listing["external_id"] == "acme:42"
    assert listing["skills"] == ["Python", "SQL", "FastAPI"]
    assert listing["remote"] is True
    assert listing["url"].startswith("https://")


def test_lever_payload_is_normalized():
    response = httpx.Response(
        200,
        request=httpx.Request("GET", "https://api.lever.co"),
        json=[
            {
                "id": "posting-1",
                "text": "Backend Developer",
                "categories": {"location": "Bengaluru"},
                "hostedUrl": "https://jobs.lever.co/acme/posting-1",
                "descriptionPlain": "Develop with Python and PostgreSQL.",
                "workplaceType": "remote",
                "createdAt": 1796122800000,
            }
        ],
    )

    class FakeClient:
        def get(self, *args, **kwargs):
            return response

    listing = job_sources._lever_jobs("acme", FakeClient())[0]

    assert listing["source"] == "lever"
    assert listing["external_id"] == "acme:posting-1"
    assert listing["skills"] == ["Python"]
    assert listing["remote"] is True


def test_sync_persists_live_catalog_and_deactivates_removed_jobs(
    monkeypatch,
):
    listings = [
        {
            "source": "greenhouse",
            "external_id": "acme:42",
            "role": "Python Engineer",
            "company": "Acme",
            "location": "Remote",
            "experience": "Not specified",
            "skills": ["Python"],
            "remote": True,
            "url": "https://boards.greenhouse.io/acme/jobs/42",
            "description": "Python",
            "posted_at": None,
        }
    ]
    monkeypatch.setattr(job_sources, "fetch_configured_jobs", lambda: listings)
    monkeypatch.setenv("CAREERPILOT_JOB_DATA_MODE", "live")

    assert job_sources.sync_jobs() == 1
    assert list_jobs()[0]["role"] == "Python Engineer"

    monkeypatch.setattr(job_sources, "fetch_configured_jobs", lambda: [])
    assert job_sources.sync_jobs() == 0
    assert list_jobs() == []
