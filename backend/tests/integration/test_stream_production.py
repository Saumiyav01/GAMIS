"""The SSE stream behind production session auth: login gate, proxy-safe headers and credentialed CORS."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from gamis.llm.provider import LLMConfiguration, MockProvider
from gamis.runtime import LocalRuntime

PASSWORD = "a-demo-password-that-is-long-enough"
FRONTEND = "https://frontend.example"
OBJECTIVE = "Assess whether the impossible-travel login on the workstation is a genuine incident."


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMIS_ENV", "production")
    monkeypatch.setenv("GAMIS_LLM_PROVIDER", "mock")
    monkeypatch.setenv("GAMIS_DEMO_USERNAME", "gamis-demo")
    monkeypatch.setenv("GAMIS_DEMO_PASSWORD", PASSWORD)
    monkeypatch.setenv("GAMIS_SESSION_SECRET", "s" * 48)
    monkeypatch.setenv("GAMIS_PRODUCTION_KEY_PASSWORD", "k" * 48)
    monkeypatch.setenv("GAMIS_CORS_ORIGINS", FRONTEND)
    runtime = LocalRuntime(tmp_path / "state", configuration=LLMConfiguration(provider="mock"),
                           provider=MockProvider())
    with TestClient(create_app(runtime=runtime), base_url="https://testserver") as c:
        yield c


def sign_in(client: TestClient) -> str:
    response = client.post("/api/auth/login", json={"username": "gamis-demo", "password": PASSWORD})
    assert response.status_code == 200, response.text
    return response.json()["csrf_token"]


def submit(client: TestClient, csrf: str) -> str:
    response = client.post("/api/missions", json={"objective": OBJECTIVE, "provider": "mock", "case_id": "ENG-08"},
                           headers={"X-CSRF-Token": csrf, "Origin": FRONTEND})
    assert response.status_code == 202, response.text
    return response.json()["mission_id"]


def test_stream_requires_a_session(client):
    # Unknown mission: the auth gate answers before the route can reveal whether the mission exists.
    response = client.get("/api/missions/does-not-exist/stream")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"

    # Real mission, but the session cookie is gone (expired or signed out).
    mission_id = submit(client, sign_in(client))
    client.cookies.clear()
    response = client.get(f"/api/missions/{mission_id}/stream", headers={"Origin": FRONTEND})
    assert response.status_code == 401
    assert response.headers["content-type"].startswith("application/json")
    # The browser can read the 401 from the hosted frontend, so it can show the sign-in form.
    assert response.headers["access-control-allow-origin"] == FRONTEND
    assert response.headers["access-control-allow-credentials"] == "true"


def test_session_endpoint_reports_login_state_without_auth(client):
    before = client.get("/api/auth/session")
    assert before.status_code == 200
    assert before.json() == {"authentication_required": True, "authenticated": False, "csrf_token": ""}
    csrf = sign_in(client)
    after = client.get("/api/auth/session").json()
    assert after["authenticated"] is True and after["csrf_token"] == csrf


def test_authenticated_stream_is_unbuffered_and_credentialed(client):
    mission_id = submit(client, sign_in(client))
    with client.stream("GET", f"/api/missions/{mission_id}/stream", params={"poll": 0.05},
                       headers={"Origin": FRONTEND}) as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        # Render's proxy must not buffer frames, and the security middleware must not overwrite no-cache.
        assert response.headers["cache-control"] == "no-cache"
        assert response.headers["x-accel-buffering"] == "no"
        # EventSource({ withCredentials: true }) needs an exact origin plus allow-credentials.
        assert response.headers["access-control-allow-origin"] == FRONTEND
        assert response.headers["access-control-allow-credentials"] == "true"
        body = "".join(response.iter_text())
    assert "event: grant_issued" in body
    assert "event: complete" in body
