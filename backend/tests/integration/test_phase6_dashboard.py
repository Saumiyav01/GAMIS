"""Exercise the dashboard boundary with native runtime and protected local intake."""
import csv
import io
import json
import sqlite3
import threading
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from app.dashboard import _spreadsheet_cell
from app.main import create_app
from gamis.llm.provider import LLMConfiguration
from gamis.runtime import DEFAULT_OBJECTIVE, LocalRuntime

from .test_phase5_ingestion import CASE, DATASET, enroll, event, registration, signed_proof

LOGIN = {"username": "dashboard-test", "password": "test-fixture-password-for-dashboard"}
ROLES = {"evidence-reader": ["syslog"], "intel-analyst": ["forwarded"], "responder": ["alternate"]}


@pytest.fixture
def dashboard(tmp_path, monkeypatch):
    for key, value in {
        "GAMIS_ENV": "test", "GAMIS_LLM_PROVIDER": "mock", "GAMIS_WORKER_MODE": "contained",
        "GAMIS_DEMO_USERNAME": LOGIN["username"], "GAMIS_DEMO_PASSWORD": LOGIN["password"],
        "GAMIS_SESSION_SECRET": "disposable-test-fixture-signing-secret",
    }.items():
        monkeypatch.setenv(key, value)
    datasets = tmp_path / "datasets"
    with LocalRuntime(datasets, configuration=LLMConfiguration(provider="mock"), enable_intake=True) as runtime:
        repo = runtime.intake
        for source in ("syslog", "forwarded", "alternate"):
            repo.register_source(registration(source))
        key = enroll(repo)
    api = create_app(state_dir=tmp_path / "synthetic", dataset_state_dir=datasets)
    with TestClient(api, client=("127.0.0.1", 44000)) as client:
        yield client, datasets, key


def login(client):
    response = client.post("/api/auth/login", json=LOGIN)
    assert response.status_code == 200
    return {"X-CSRF-Token": response.json()["csrf_token"]}


def upload(client, headers, source, data, format):
    return client.post("/api/datasets/import", params={"dataset": DATASET, "source": source, "format": format},
                       content=data, headers=headers | {"Content-Type": "application/octet-stream"})


def test_p6_09_21_27_private_intake_requires_local_session_and_csrf(dashboard):
    client, _, _ = dashboard
    assert client.get("/api/datasets/catalog").status_code == 401
    assert client.get("/api/datasets/missions/MIS-separate/dashboard").status_code == 401
    assert client.post("/api/dashboard/demos/04_unauthorized").status_code == 401
    headers = login(client)
    assert len(client.get("/api/datasets/catalog").json()["sources"]) == 3
    assert upload(client, {}, "syslog", b"{}", "json").status_code == 403
    assert client.post("/api/datasets/import", params={"format": "json", "dataset": DATASET, "source": "syslog"},
                       headers=headers | {"Content-Length": str(16 * 1024**2 + 1)}).status_code == 413
    assert upload(client, headers, "unknown", b"{}", "json").status_code == 422
    assert client.post("/api/missions", headers=headers, json={"objective": "Read the fixture", "max_tokens": 100001}).status_code == 422


def test_p6_03_05_10_11_12_14_15_19_25_26_27_28_governed_private_investigation(dashboard):
    client, state, key = dashboard
    headers = login(client)
    marker = "<script data-fixture=untrusted></script>"
    raw = event(message=marker + " Authorization: Bearer sensitive-fixture-token-value", record_id="record-1")
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=tuple(raw))
    writer.writeheader()
    writer.writerow(raw)
    first = upload(client, headers, "syslog", stream.getvalue().encode(), "csv")
    assert first.status_code == 200, first.text
    batch = first.json()["batch"]
    assert batch["accepted"] == 1
    assert first.json()["timestamps"] == "UTC"
    copied = upload(client, headers, "forwarded", json.dumps(raw).encode(), "json")
    assert copied.json()["batch"]["duplicates"] == 1
    assert upload(client, headers, "alternate", json.dumps(event(record_id="record-2")).encode(), "json").json()["batch"]["accepted"] == 1
    assert client.get("/api/datasets/batches/" + batch["batch_id"]).json()["rows"][0]["reference"] == "lines:2-2"
    article = client.app.state.dataset_workspace.runtime.intake
    captured = article.event(first.json()["rows"][0]["event_id"])
    witness = signed_proof(key, captured)
    assert client.post("/api/datasets/receipts", params={"case_id": "different"}, headers=headers,
                       json=witness.model_dump(mode="json")).status_code == 422
    payload = {"objective": "Compare scoped observations of the test event", "provider": "mock", "dataset_id": DATASET,
               "case_id": CASE, "host": "host-1", "focus": "session", "sources": ROLES, "max_tool_calls": 4,
               "max_tokens": 10000}
    response = client.post("/api/datasets/missions", json=payload, headers=headers)
    assert response.status_code == 202, response.text
    mission = response.json()["mission_id"]
    client.app.state.dataset_workspace.jobs[mission].future.result(timeout=15)
    prefix = f"/api/datasets/missions/{mission}"
    data = client.get(prefix + "/dashboard").json()
    assert data["mission"]["status"] == "COMPLETE", data
    assert data["usage"]["case_cap"] == 4 and data["usage"]["case_calls"] == 3
    assert data["mission"]["budgets"]["tokens_limit"] == 10_000
    assert data["grant_signature"] == "VERIFIED" and len(data["workers"]) == 3
    assert all(row["assignment"]["signature_status"] == "VERIFIED" for row in data["workers"])
    assert any(observed["landlock_abi"] >= 3 and observed["resident_bytes"] > 0 for observed in data["runtime"]["observations"])
    assert data["decision"]["family_rules"][0]["family_id"] == registration().family_id
    assert len(data["decision"]["family_rules"]) == 1 and not data["decision"]["independent_families"]
    assert data["decision"]["dual_evidence"]["pending_observations"]
    assert not data["conflicts"] and len(data["correlations"]) == 1
    assert all(claim["verification_status"] == "UNVERIFIED" for claim in data["claims"])
    assert "Synthetic logs" not in json.dumps(data["claims"])
    assert all(row["original_ref"] and row["receipt_verification"] == "VERIFIED" for row in data["evidence"])
    assert "sensitive-fixture-token-value" not in json.dumps(data)
    assert client.get(f"/api/missions/{mission}/dashboard").status_code == 404
    assert client.get(f"/api/missions/{mission}/stream").status_code == 404
    frames = client.get(prefix + "/stream").text
    assert all(f'"mission_id": "{mission}"' in line for line in frames.splitlines() if line.startswith("data:"))
    assert '"event_key": "grant_issued"' in frames and '"dataset": true' in frames
    verify = client.get(prefix + "/dashboard/verify").json()
    assert verify["chain_status"] == "VERIFIED" and verify["intake"]["status"] == "PASSED"
    assert client.get(prefix + "/dashboard/audit", params={"event_type": "TOOL_EXECUTION_COMPLETED"}).json()["events"]
    exported = client.get(prefix + "/export/json").json()
    assert exported["decision"] == data["decision"] and exported["ledger_verification"]["chain_status"] == "VERIFIED"
    html = client.get(prefix + "/export/html")
    assert "<script data-fixture=" not in html.text and "&lt;script data-fixture" in html.text
    assert "default-src 'none'" in html.headers["content-security-policy"]
    assert client.get(prefix + "/export/csv").text.startswith("seq,at,type,")
    assert client.get("/api/datasets/dashboard/history").json()["missions"][0]["mission_id"] == mission
    with closing(sqlite3.connect((state / "gateway.db").as_uri() + "?mode=ro", uri=True)) as db:
        assert db.execute("SELECT COUNT(*) FROM case_effects").fetchone() == (0,)


@pytest.mark.parametrize("candidate", ["=1+2", "  +1", "-1", "@SUM(A1)", "\tanything", "\rplain"])
def test_p6_28_formula_prefixes_are_inert(candidate):
    assert _spreadsheet_cell(candidate) == "'" + candidate


def test_p6_04_allows_no_unknown_mission_authority(dashboard):
    client, _, _ = dashboard
    headers = login(client)
    base = {"objective": DEFAULT_OBJECTIVE, "dataset_id": DATASET, "case_id": CASE, "host": "host-1",
            "focus": "session", "sources": ROLES}
    assert client.post("/api/datasets/missions", headers=headers, json=base | {"sources": {}}).status_code == 422
    assert client.post("/api/datasets/missions", headers=headers, json=base | {"action_policy": "auto_restrict"}).status_code == 422
    assert client.post("/api/datasets/missions", headers=headers, json=base | {"approved": True}).status_code == 422


def test_p6_32_cancellation_is_persisted_and_stops_case_finalization(dashboard, monkeypatch):
    client, _, _ = dashboard
    headers = login(client)
    ctx = client.app.state.gamis
    adapter = ctx.runtime.log_adapter
    entered, release = threading.Event(), threading.Event()

    def pause(arguments):
        entered.set()
        assert release.wait(5)
        return adapter(arguments)

    monkeypatch.setitem(ctx.runtime.gateway._adapters, ("log_search", "search"), pause)
    started = client.post("/api/missions", headers=headers, json={"objective": DEFAULT_OBJECTIVE, "case_id": "ENG-09"})
    assert started.status_code == 202
    mission = started.json()["mission_id"]
    try:
        assert entered.wait(5)
        assert client.post(f"/api/missions/{mission}/cancel", headers=headers).status_code == 200
    finally:
        release.set()
    report = ctx.jobs[mission].future.result(timeout=15)
    assert report.status == "cancelled"
    assert ctx.runtime.mission_store.mission(mission)["status"] == "CANCELLED"
    assert ctx.runtime.gateway_store.case_decision(mission) is None
    frames = client.get(f"/api/missions/{mission}/stream").text
    assert '"status": "CANCELLED"' in frames and '"verdict": "WITHHELD"' in frames
