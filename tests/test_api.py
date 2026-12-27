from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app.api as api
from app.data.store import database_path
from tests.conftest import API_TOKEN_A, API_TOKEN_B


@pytest.fixture
def client():
    with TestClient(
        api.create_app(cors_origins=["https://frontend.example"]),
    ) as test_client:
        test_client.headers["Authorization"] = f"Bearer {API_TOKEN_A}"
        yield test_client


def test_health_and_demo_data_metadata(client):
    health = client.get("/health")
    metadata = client.get("/meta")

    assert health.status_code == 200
    assert health.json()["status"] == "alive"
    assert health.headers["x-careerpilot-data-mode"] == "demo"
    assert metadata.json()["data_mode"] == "demo"
    assert "fictional" in metadata.json()["data_notice"]


def test_readiness_endpoint(client):
    response = client.get("/health/ready")

    assert response.status_code == 200
    assert response.json()["status"] == "ready"
    assert all(response.json()["checks"].values())


def test_database_file_is_private(client):
    client.get("/health/ready")

    database_permissions = Path(database_path()).stat().st_mode & 0o777

    assert database_permissions == 0o600


def test_get_all_jobs(client):
    response = client.get("/jobs")

    assert response.status_code == 200
    assert len(response.json()) == 4
    assert response.headers["x-careerpilot-data-mode"] == "demo"


def test_filter_jobs_endpoint(monkeypatch, client):
    def mock_filter_jobs(**kwargs):
        return [{"id": 101, "role": "Python Developer"}]

    monkeypatch.setattr(api, "filter_jobs", mock_filter_jobs)

    response = client.get("/jobs?role=Python")

    assert response.status_code == 200
    assert response.json()[0]["id"] == 101


def test_get_jobs_rejects_unknown_filters(client):
    response = client.get("/jobs?locaton=Bengaluru")

    assert response.status_code == 422
    assert "locaton" in response.json()["detail"]


def test_filter_jobs_post_endpoint(monkeypatch, client):
    def mock_filter_jobs(**kwargs):
        assert kwargs["role"] == "Python Developer"
        assert kwargs["remote"] is True
        return [{"id": 104}]

    monkeypatch.setattr(api, "filter_jobs", mock_filter_jobs)

    response = client.post(
        "/jobs/filter",
        json={
            "role": "Python Developer",
            "remote": True,
        },
    )

    assert response.status_code == 200
    assert response.json()[0]["id"] == 104


def test_filter_jobs_without_criteria(client):
    response = client.post("/jobs/filter", json={})

    assert response.status_code == 400


def test_filter_jobs_rejects_unknown_fields(client):
    response = client.post(
        "/jobs/filter",
        json={"role": "Python", "locaton": "Bengaluru"},
    )

    assert response.status_code == 422


def test_get_job_details(monkeypatch, client):
    monkeypatch.setattr(
        api,
        "get_job_details",
        lambda job_id: {"id": job_id, "role": "Python Developer"},
    )

    response = client.get("/jobs/101")

    assert response.status_code == 200
    assert response.json()["id"] == 101


def test_get_missing_job(monkeypatch, client):
    def mock_details(job_id):
        raise api.ResourceNotFoundError("Job not found")

    monkeypatch.setattr(api, "get_job_details", mock_details)

    response = client.get("/jobs/999")

    assert response.status_code == 404


def test_add_view_and_remove_shortlist(client):
    add = client.post("/shortlist/101")
    view = client.get("/shortlist")
    remove = client.delete("/shortlist/101")

    assert add.status_code == 200
    assert view.json()[0]["id"] == 101
    assert remove.status_code == 200
    assert client.get("/shortlist").json() == []


def test_remove_job_not_in_shortlist_returns_404(client):
    response = client.delete("/shortlist/101")

    assert response.status_code == 404
    assert "not in the shortlist" in response.json()["detail"]


def test_shortlists_are_isolated_by_authenticated_user(client):
    client.post("/shortlist/101")
    client.headers["Authorization"] = f"Bearer {API_TOKEN_B}"

    assert client.get("/shortlist").json() == []
    client.post("/shortlist/104")

    client.headers["Authorization"] = f"Bearer {API_TOKEN_A}"
    assert [job["id"] for job in client.get("/shortlist").json()] == [101]


def test_chat_endpoint_persists_conversation_history(monkeypatch, client):
    calls = []

    def mock_agent(prompt, **kwargs):
        calls.append((prompt, kwargs))
        return f"answer to {prompt}"

    monkeypatch.setattr(api, "run_agent", mock_agent)
    first_response = client.post(
        "/chat",
        json={"prompt": "Find Python jobs"},
    )
    conversation_id = first_response.json()["conversation_id"]
    second_response = client.post(
        "/chat",
        json={
            "prompt": "Which one is remote?",
            "conversation_id": conversation_id,
        },
    )

    assert first_response.status_code == second_response.status_code == 200
    assert first_response.json()["data_mode"] == "demo"
    assert "fictional" in first_response.json()["data_notice"]
    assert calls[0][1]["history"] == []
    assert calls[1][1]["history"] == [
        {"role": "user", "content": "Find Python jobs"},
        {"role": "assistant", "content": "answer to Find Python jobs"},
    ]
    assert second_response.json()["conversation_id"] == conversation_id


def test_chat_does_not_allow_access_to_another_users_conversation(
    monkeypatch,
    client,
):
    monkeypatch.setattr(api, "run_agent", lambda prompt, **kwargs: "answer")
    conversation_id = client.post(
        "/chat",
        json={"prompt": "Find jobs"},
    ).json()["conversation_id"]
    client.headers["Authorization"] = f"Bearer {API_TOKEN_B}"

    response = client.post(
        "/chat",
        json={
            "prompt": "Continue",
            "conversation_id": conversation_id,
        },
    )

    assert response.status_code == 404


def test_chat_conversation_can_be_deleted(monkeypatch, client):
    monkeypatch.setattr(api, "run_agent", lambda prompt, **kwargs: "answer")
    conversation_id = client.post(
        "/chat",
        json={"prompt": "Find jobs"},
    ).json()["conversation_id"]

    deleted = client.delete(f"/chat/{conversation_id}")
    continued = client.post(
        "/chat",
        json={"prompt": "Continue", "conversation_id": conversation_id},
    )

    assert deleted.status_code == 204
    assert continued.status_code == 404


def test_chat_rate_limit(monkeypatch, client):
    monkeypatch.setenv("CAREERPILOT_CHAT_RATE_LIMIT_PER_MINUTE", "1")
    monkeypatch.setattr(api, "run_agent", lambda prompt, **kwargs: "answer")

    first = client.post("/chat", json={"prompt": "First"})
    second = client.post("/chat", json={"prompt": "Second"})

    assert first.status_code == 200
    assert second.status_code == 429


def test_chat_rejects_blank_prompt(client):
    response = client.post("/chat", json={"prompt": "   "})

    assert response.status_code == 422


def test_private_routes_require_bearer_token(client):
    del client.headers["Authorization"]

    response = client.get("/shortlist")

    assert response.status_code == 401


def test_cors_preflight_allows_configured_origin(client):
    response = client.options(
        "/chat",
        headers={
            "Origin": "https://frontend.example",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == (
        "https://frontend.example"
    )


def test_cors_does_not_allow_unconfigured_origin(client):
    response = client.options(
        "/chat",
        headers={
            "Origin": "https://attacker.example",
            "Access-Control-Request-Method": "POST",
        },
    )

    assert "access-control-allow-origin" not in response.headers


def test_cors_rejects_wildcard_origins():
    with pytest.raises(RuntimeError, match="wildcard origins are not allowed"):
        api.create_app(cors_origins=["*"])


def test_cors_rejects_origins_with_paths():
    with pytest.raises(RuntimeError, match="exact HTTP"):
        api.create_app(cors_origins=["https://frontend.example/"])


def test_app_startup_rejects_invalid_api_key_configuration(monkeypatch):
    monkeypatch.setenv("CAREERPILOT_API_KEYS", '{"short":"user-1"}')

    with pytest.raises(RuntimeError, match="tokens of at least 32"):
        api.create_app(cors_origins=[])


def test_private_routes_return_503_without_auth_configuration(
    monkeypatch,
    client,
):
    monkeypatch.delenv("CAREERPILOT_API_KEYS")

    response = client.get("/shortlist")

    assert response.status_code == 503
