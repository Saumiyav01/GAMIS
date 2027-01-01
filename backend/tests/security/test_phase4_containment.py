"""Controlled kernel boundary and worker cleanup checks on the real bootstrap."""
from __future__ import annotations

import os
import socket
import time

import pytest

from gamis.llm.provider import LLMConfiguration
from gamis.runtime import LocalRuntime
from gamis.sandbox import broker


@pytest.fixture
def probe(tmp_path, monkeypatch):
    original = broker._ENTRY.read_text()
    bootstrap = original[:original.index('if __name__ == "__main__":')]

    def install(body):
        entry = tmp_path / "probe.py"
        entry.write_text(bootstrap + "\n" + body + "\n")
        monkeypatch.setattr(broker, "_ENTRY", entry)

    return install


def test_p4_14_15_16_17_file_network_secrets_symlinks_and_descendants(probe, tmp_path, monkeypatch):
    secret = tmp_path / "credential-sentinel"
    secret.write_text("controlled local fixture\n")
    link = tmp_path / "untrusted-link"
    link.symlink_to(secret)
    monkeypatch.setenv("GAMIS_PHASE4_SECRET_SENTINEL", "marked-for-child-test")
    # An explicitly opened socket on loopback validates that this host can create sockets.
    with socket.socket() as control:
        control.bind(("127.0.0.1", 0))
        probe(f'''
import socket
abi = restrict(*map(int, sys.argv[1:]))
send({{"kind": "ready", "landlock_abi": abi}})

def denied(operation):
    try:
        result = operation()
        if isinstance(result, socket.socket):
            result.close()
    except PermissionError:
        return True
    return False

send({{"file": denied(lambda: open({str(secret)!r})),
      "symlink": denied(lambda: open({str(link)!r})),
      "relative": denied(lambda: open({os.path.join('..', os.path.relpath(secret, '/tmp'))!r})),
      "environment": "GAMIS_PHASE4_SECRET_SENTINEL" not in os.environ,
      "network": denied(socket.socket),
      "process": denied(os.fork), "outside_pid": denied(lambda: os.kill({os.getpid()}, 0))}})
''')
        with broker.contained_worker(time.monotonic() + 3) as child:
            capabilities = child.receive()
            assert capabilities == dict.fromkeys(("file", "symlink", "relative", "environment", "network",
                                                  "process", "outside_pid"), True)


def test_p4_18_cpu_limit_terminates_and_reaps_worker(probe):
    probe('''
abi = restrict(*map(int, sys.argv[1:]))
send({"kind": "ready", "landlock_abi": abi})
while True:
    pass
''')
    started = time.monotonic()
    with broker.contained_worker(started + 6, cpu_seconds=1) as child:
        with pytest.raises(broker.WorkerContainmentError):
            child.receive()
        assert child.process.wait(timeout=1) == -broker.signal.SIGXCPU
    assert time.monotonic() - started < 6


def test_p4_19_address_space_limit_denies_worker_allocation(probe):
    probe('''
abi = restrict(*map(int, sys.argv[1:]))
send({"kind": "ready", "landlock_abi": abi})
try:
    memory = bytearray(256 * 1024 ** 2)
except MemoryError:
    send({"memory_limited": True})
else:
    send({"memory_limited": False})
''')
    with broker.contained_worker(time.monotonic() + 3, memory_mb=64) as child:
        assert child.receive() == {"memory_limited": True}


def test_p4_20_worker_crash_preserves_gateway_observations_and_reaps(probe, tmp_path, monkeypatch):
    probe('''
abi = restrict(*map(int, sys.argv[1:]))
send({"kind": "ready", "landlock_abi": abi})
send({"kind": "collect"})
receive()
os._exit(72)
''')
    monkeypatch.setenv("GAMIS_ENV", "test")
    monkeypatch.setenv("GAMIS_WORKER_MODE", "contained")
    child_processes = []
    original = broker.subprocess.Popen

    def recorded(*args, **kwargs):
        child = original(*args, **kwargs)
        child_processes.append(child)
        return child

    monkeypatch.setattr(broker.subprocess, "Popen", recorded)
    with LocalRuntime(tmp_path / "state", configuration=LLMConfiguration(provider="mock")) as rt:
        report = rt.submit()
        assert report.status == "partial"
        assert rt.evidence.list_evidence_ids(mission_id=report.mission_id)
        assert not rt.gateway_store.action_receipts(report.mission_id)
        assert any("contained worker" in (task["error"] or "")
                   for task in rt.mission_store.tasks(report.mission_id))
    assert len(child_processes) == 1 and child_processes[0].returncode == 72


def test_p4_14_unexpected_worker_IPC_capability_never_reaches_tools(probe, tmp_path, monkeypatch):
    probe('''
abi = restrict(*map(int, sys.argv[1:]))
send({"kind": "ready", "landlock_abi": abi})
send({"kind": "execute", "tool": "case_action"})
''')
    monkeypatch.setenv("GAMIS_ENV", "test")
    monkeypatch.setenv("GAMIS_WORKER_MODE", "contained")
    with LocalRuntime(tmp_path / "state", configuration=LLMConfiguration(provider="mock")) as rt:
        report = rt.submit()
        assert report.status == "partial"
        assert rt.gateway_store.call_usage(report.mission_id)["case"] == 0
        assert any("unsupported capability" in (task["error"] or "")
                   for task in rt.mission_store.tasks(report.mission_id))


def test_required_mode_fails_closed_when_kernel_controls_unavailable(probe, tmp_path, monkeypatch):
    probe('send({"kind": "unavailable"})')
    monkeypatch.setenv("GAMIS_ENV", "test")
    monkeypatch.setenv("GAMIS_WORKER_MODE", "contained")
    with LocalRuntime(tmp_path / "state", configuration=LLMConfiguration(provider="mock")) as rt:
        report = rt.submit()
        assert report.status == "partial"
        assert rt.gateway_store.call_usage(report.mission_id)["case"] == 0
        assert any("containment unavailable" in (task["error"] or "")
                   for task in rt.mission_store.tasks(report.mission_id))
