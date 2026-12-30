import json

import pytest


API_TOKEN_A = "test-user-a-token-0123456789abcdef"
API_TOKEN_B = "test-user-b-token-0123456789abcdef"


@pytest.fixture(autouse=True)
def configure_test_environment(tmp_path, monkeypatch):
    monkeypatch.setenv(
        "CAREERPILOT_DATABASE_PATH",
        str(tmp_path / "careerpilot-test.sqlite3"),
    )
    monkeypatch.setenv(
        "CAREERPILOT_API_KEYS",
        json.dumps({
            API_TOKEN_A: "test-user-a",
            API_TOKEN_B: "test-user-b",
        }),
    )
    monkeypatch.setenv("CAREERPILOT_CHAT_RATE_LIMIT_PER_MINUTE", "10")
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
