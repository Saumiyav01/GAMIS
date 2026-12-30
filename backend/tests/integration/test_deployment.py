from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from gamis.llm.provider import LLMConfiguration, MockProvider
from gamis.runtime import DEFAULT_OBJECTIVE, LocalRuntime
from gamis.security.signing import verify_object


def _production_environment(monkeypatch, *, cors: str = "") -> None:
    monkeypatch.setenv("GAMIS_ENV", "production")
    monkeypatch.setenv("GAMIS_LLM_PROVIDER", "mock")
    monkeypatch.setenv("GAMIS_DEMO_USERNAME", "gamis-demo")
    monkeypatch.setenv("GAMIS_DEMO_PASSWORD", "a-demo-password-that-is-long-enough")
    monkeypatch.setenv("GAMIS_SESSION_SECRET", "s" * 48)
    monkeypatch.setenv("GAMIS_PRODUCTION_KEY_PASSWORD", "k" * 48)
    monkeypatch.setenv("GAMIS_CORS_ORIGINS", cors)
    monkeypatch.setenv("GAMIS_ACTION_ENABLED", "true")


def _wait_for_complete(client: TestClient, mission_id: str) -> dict:
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        response = client.get(f"/api/missions/{mission_id}")
        assert response.status_code == 200, response.text
        mission = response.json()
        if mission["status"] == "COMPLETE":
            return mission
        if mission["status"] in {"FAILED", "CANCELLED"}:
            raise AssertionError(f"mission ended in {mission['status']}")
        time.sleep(0.05)
    raise AssertionError(f"mission {mission_id} did not complete before timeout")


def test_production_login_protects_mock_missions_and_dashboard_data(tmp_path, monkeypatch):
    _production_environment(monkeypatch, cors="https://dashboard.example")
    runtime = LocalRuntime(tmp_path / "state", configuration=LLMConfiguration(provider="mock"),
                           provider=MockProvider())
    with TestClient(create_app(runtime=runtime), base_url="https://testserver") as client:
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json()["mock_mode"] is True
        assert health.json()["provider_endpoint"] is None
        assert health.json()["action_enabled"] is False
        assert client.get("/api/missions").status_code == 401
        assert client.post("/api/missions", json={"objective": DEFAULT_OBJECTIVE}).status_code == 401
        assert client.get("/docs").status_code == 401
        assert client.get("/api/missions").json()["error"]["code"] == "AUTHENTICATION_REQUIRED"

        rejected = client.post("/api/auth/login", json={
            "username": "gamis-demo", "password": "incorrect",
        })
        assert rejected.status_code == 401

        login = client.post("/api/auth/login", json={
            "username": "gamis-demo", "password": "a-demo-password-that-is-long-enough",
        })
        assert login.status_code == 200
        csrf = login.json()["csrf_token"]
        cookie = login.headers["set-cookie"].lower()
        assert "httponly" in cookie and "secure" in cookie and "samesite=none" in cookie
        assert client.get("/api/missions").status_code == 200

        missing_csrf = client.post("/api/missions", json={"objective": DEFAULT_OBJECTIVE})
        assert missing_csrf.status_code == 403
        assert missing_csrf.json()["error"]["code"] == "CSRF_TOKEN_REQUIRED"
        restricted = client.post("/api/missions", json={
            "objective": DEFAULT_OBJECTIVE, "provider": "ollama",
        }, headers={"X-CSRF-Token": csrf})
        assert restricted.status_code == 403
        ollama_models = client.get("/api/models?provider=ollama")
        assert ollama_models.status_code == 403

        submitted = client.post("/api/missions", json={"objective": DEFAULT_OBJECTIVE, "provider": "mock"},
                                headers={"X-CSRF-Token": csrf})
        assert submitted.status_code == 202, submitted.text
        mission_id = submitted.json()["mission_id"]
        mission = _wait_for_complete(client, mission_id)
        assert mission["task_count"] == mission["completed_tasks"] == 3
        assert client.get(f"/api/missions/{mission_id}/evidence").json()["evidence"]
        assert client.get(f"/api/missions/{mission_id}/receipts").json()["receipts"]
        assert client.get("/api/ledger?limit=1000").json()["events"]
        # A state-changing request without the CSRF token is refused before any route runs...
        assert client.post("/api/gateway/requests", json={}).status_code == 403
        # ...and an authenticated one still cannot submit tool requests directly.
        direct = client.post("/api/gateway/requests", json={}, headers={"X-CSRF-Token": csrf})
        assert direct.status_code == 501
        assert direct.json()["error"]["code"] == "DIRECT_GATEWAY_REQUEST_UNAVAILABLE"
        assert runtime.action_adapter.enabled is False

        allowed = client.options("/api/missions", headers={
            "Origin": "https://dashboard.example",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,x-csrf-token",
        })
        assert allowed.headers["access-control-allow-origin"] == "https://dashboard.example"
        assert allowed.headers["access-control-allow-credentials"] == "true"
        denied = client.options("/api/missions", headers={
            "Origin": "https://attacker.example", "Access-Control-Request-Method": "POST",
        })
        assert "access-control-allow-origin" not in denied.headers

        logout = client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf})
        assert logout.status_code == 200
        assert client.get("/api/missions").status_code == 401


def test_request_size_and_mission_rate_limits(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMIS_ENV", "test")
    runtime = LocalRuntime(tmp_path / "gamis", configuration=LLMConfiguration(provider="mock"),
                           provider=MockProvider())
    with TestClient(create_app(runtime=runtime)) as client:
        oversized = client.post("/api/missions", content=b"x" * (64 * 1024 + 1))
        assert oversized.status_code == 413
        assert oversized.json()["error"]["code"] == "REQUEST_TOO_LARGE"

        for _ in range(5):
            invalid = client.post("/api/missions", json={})
            assert invalid.status_code == 422
        limited = client.post("/api/missions", json={})
        assert limited.status_code == 429
        assert limited.headers["retry-after"] == "60"
        assert client.get("/api/missions").json()["missions"] == []


def test_deployment_keys_and_sqlite_state_survive_runtime_restart(tmp_path, monkeypatch):
    _production_environment(monkeypatch)
    state_dir = tmp_path / "persistent" / "gamis"
    configuration = LLMConfiguration(provider="mock")

    first = LocalRuntime(state_dir, configuration=configuration, provider=MockProvider())
    report = first.submit(DEFAULT_OBJECTIVE)
    mission_id = report.mission_id
    first_key_id = first.keys.current("mission-issuer").key_id
    key_file = next((state_dir / "deployment-keys").glob("mission-issuer.v*.key.pem"))
    assert b"BEGIN ENCRYPTED PRIVATE KEY" in key_file.read_bytes()
    assert first.mission_store.mission(mission_id)["status"] == "COMPLETE"
    first.close()

    second = LocalRuntime(state_dir, configuration=configuration, provider=MockProvider())
    try:
        assert second.keys.current("mission-issuer").key_id == first_key_id
        assert second.mission_store.mission(mission_id)["status"] == "COMPLETE"
        assert second.evidence.list_evidence_ids(mission_id=mission_id)
        assert any(receipt.mission_id == mission_id for receipt in second.gateway_store.list_receipts())
        assert verify_object(second.mission_store.grant(mission_id), second.keys.trust_store,
                             now=second.clock()) is not None
    finally:
        second.close()


def test_production_runtime_rejects_non_mock_provider(tmp_path, monkeypatch):
    _production_environment(monkeypatch)
    with pytest.raises(ValueError, match="requires GAMIS_LLM_PROVIDER=mock"):
        LocalRuntime(tmp_path / "state", configuration=LLMConfiguration(provider="ollama"))
