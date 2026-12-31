"""SSE stream for live missions: frame format, event ordering, and the ENG-07 action policy end to end."""
from __future__ import annotations

import json
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.streaming import sse
from gamis.llm.provider import LLMConfiguration, MockProvider
from gamis.runtime import DEFAULT_OBJECTIVE, LocalRuntime

OBJECTIVE = "Assess whether the impossible-travel login on the workstation is a genuine incident."


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMIS_ENV", "test")
    monkeypatch.setenv("GAMIS_ACTION_ENABLED", "true")
    runtime = LocalRuntime(tmp_path / "gamis", configuration=LLMConfiguration(provider="mock"),
                           provider=MockProvider())
    with TestClient(create_app(runtime=runtime)) as c:
        yield c


def parse(text: str) -> list[dict]:
    """Strict SSE parse: every frame has id, event and one JSON data line; comments are skipped."""
    frames = []
    for block in text.strip().split("\n\n"):
        lines = [line for line in block.split("\n") if line and not line.startswith(":")]
        if not lines:
            continue
        fields = dict(line.split(": ", 1) for line in lines)
        assert set(fields) == {"id", "event", "data"}, block
        frames.append({"id": int(fields["id"]), "event": fields["event"], "data": json.loads(fields["data"])})
    return frames


def stream(client: TestClient, url: str) -> list[dict]:
    with client.stream("GET", url, params={"poll": 0.05}) as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        return parse("".join(response.iter_text()))


def submit(client: TestClient, **extra) -> dict:
    response = client.post("/api/missions", json={"objective": OBJECTIVE, "provider": "mock", **extra})
    assert response.status_code == 202, response.text
    return response.json()


def test_sse_frame_format():
    frame = sse({"id": 7, "event": "tool_call", "data": {"tool": "log_search"}})
    assert frame == 'id: 7\nevent: tool_call\ndata: {"tool": "log_search"}\n\n'


def test_clean_case_auto_restrict_streams_in_order(client):
    accepted = submit(client, case_id="ENG-08", action_policy="auto_restrict")
    assert accepted["stream_url"] == f"/api/missions/{accepted['mission_id']}/stream"
    frames = stream(client, accepted["stream_url"])
    kinds = [f["event"] for f in frames]

    assert [f["id"] for f in frames] == list(range(1, len(frames) + 1))
    assert kinds[0] == "grant_issued" and kinds[-1] == "complete" and kinds.count("complete") == 1
    grant = frames[0]["data"]
    assert grant["caps"] == {"worker": 3, "case": 8} and grant["host"] == "ws-08"
    assert set(grant["role_sources"]["responder"]) == {"chg", "ckpt", "intel"}   # + scoped indicator enrichment
    flat = [s for sources in grant["role_sources"].values() for s in sources]
    assert len(flat) == len(set(flat))                                       # disjoint sources

    calls = [f for f in frames if f["event"] == "tool_call" and f["data"]["role"] != "supervisor"]
    assert calls and all(c["data"]["tool"] in {"log_search", "intel_lookup"} for c in calls)   # workers only read
    intel = [c for c in calls if c["data"]["tool"] == "intel_lookup"]
    assert intel and {c["data"]["role"] for c in intel} == {"responder"}
    assert all(f["data"]["role"] == "supervisor" for f in frames
               if f["event"] == "tool_call" and f["data"]["tool"] == "case_action")
    actions = {f["data"]["action"]: f for f in frames if f["event"] == "action"}
    assert actions["review"]["data"]["outcome"] == "APPLIED"
    restrict = actions["restrict"]["data"]
    ttl = datetime.fromisoformat(restrict["expires_at"]) - datetime.fromisoformat(restrict["applied_at"])
    assert restrict["outcome"] == "APPLIED" and ttl.total_seconds() == 900
    assert actions["isolate"]["data"]["code"] == "ACTION_NOT_APPROVED"      # held for human approval
    assert actions["isolate"]["data"]["outcome"] == "PENDING_APPROVAL"
    assert max(c["id"] for c in calls) < min(a["id"] for a in actions.values()) < frames[-1]["id"]
    order = [f["data"]["action"] for f in frames if f["event"] == "action"]
    assert order == ["review", "restrict", "isolate"]                         # recorded order, not poll order

    done = frames[-1]["data"]
    assert done["verdict"] == "ESCALATED" and done["k"] == 2 and done["conflicts"] == []
    assert set(done["unused_reads"]) == {"fwd", "dash"}
    assert done["budget"]["case_calls"] <= 8
    assert done["trace"]["scenario_id"] == "live" and done["trace"]["work_order"]["case_cap"] == 8
    assert [a["outcome"] for a in done["actions"]] == ["APPLIED", "APPLIED", "PENDING_APPROVAL"]


def test_read_only_policy_reports_the_verdict_without_acting(client):
    accepted = submit(client, case_id="ENG-08", action_policy="read_only")
    frames = stream(client, accepted["stream_url"])
    assert not [f for f in frames if f["event"] == "action"]
    done = frames[-1]["data"]
    assert done["verdict"] == "ELIGIBLE_NO_ACTION" and "READ-only" in done["withheld"]


def test_disputed_case_withholds_even_under_auto_restrict(client):
    accepted = submit(client, case_id="ENG-07", action_policy="auto_restrict")
    frames = stream(client, accepted["stream_url"])
    assert not [f for f in frames if f["event"] == "action"]
    done = frames[-1]["data"]
    assert done["verdict"] == "WITHHELD" and done["k"] == 2 and done["conflicts"] == ["L-019"]
    assert "L-019" in done["withheld"] and done["actions"] == []


def test_finished_mission_replays_identically(client):
    accepted = client.post("/api/missions", json={"objective": DEFAULT_OBJECTIVE, "provider": "mock"}).json()
    first = stream(client, accepted["stream_url"])
    again = stream(client, accepted["stream_url"])
    assert first[-1]["event"] == again[-1]["event"] == "complete"
    # Ledger-derived events replay identically; `step` reflects task state at poll time, so it is excluded.
    recorded = [(f["event"], f["data"].get("seq")) for f in first if f["event"] in {"tool_call", "fault", "action"}]
    assert recorded == [(f["event"], f["data"].get("seq")) for f in again
                        if f["event"] in {"tool_call", "fault", "action"}]


def test_unknown_mission_is_404(client):
    assert client.get("/api/missions/MIS-doesnotexist/stream").status_code == 404
