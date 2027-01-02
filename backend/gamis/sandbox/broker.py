"""Parent-only bridge. Each child has one private pipe pair and fixed assignment operations."""
from __future__ import annotations

import json
import os
import select
import signal
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

from gamis.llm.provider import LLMError
from gamis.sandbox.worker_process import MAX_FRAME

_ENTRY = Path(__file__).with_name("worker_process.py").resolve()


class WorkerContainmentError(LLMError):
    """A child could not enter containment or complete its assigned IPC exchange."""


class WorkerProcess:
    def __init__(self, process: subprocess.Popen, deadline: float, cancellation):
        self.process, self.deadline, self.cancellation = process, deadline, cancellation
        self.reader, self.writer = process.stdout.fileno(), process.stdin.fileno()
        os.set_blocking(self.reader, False)
        os.set_blocking(self.writer, False)
        self.buffer = bytearray()
        self.landlock_abi = None

    def _wait(self, fd: int, *, write: bool = False) -> None:
        while True:
            remaining = self.deadline - time.monotonic()
            if remaining <= 0 or (self.cancellation is not None and self.cancellation.is_set()):
                raise WorkerContainmentError("contained worker deadline or cancellation")
            ready_read, ready_write, _ = select.select([] if write else [fd], [fd] if write else [], [],
                                                      min(remaining, 0.1))
            if ready_read or ready_write:
                return

    def receive(self) -> dict:
        while (end := self.buffer.find(b"\n")) < 0:
            if len(self.buffer) >= MAX_FRAME:
                raise WorkerContainmentError("worker exceeded the IPC frame limit")
            self._wait(self.reader)
            try:
                data = os.read(self.reader, min(65536, MAX_FRAME - len(self.buffer)))
            except BlockingIOError:
                continue
            if not data:
                code = self.process.poll()
                reason = "CPU limit" if code == -signal.SIGXCPU else "aborted or exhausted resources"
                raise WorkerContainmentError(f"contained worker {reason}")
            self.buffer.extend(data)
        raw = bytes(self.buffer[:end])
        del self.buffer[:end + 1]
        try:
            value = json.loads(raw)
        except (ValueError, RecursionError):
            raise WorkerContainmentError("worker emitted malformed IPC") from None
        if not isinstance(value, dict):
            raise WorkerContainmentError("worker emitted an invalid IPC frame")
        return value

    def send(self, value: dict) -> None:
        encoded = json.dumps(value, ensure_ascii=False, allow_nan=False).encode() + b"\n"
        if len(encoded) > MAX_FRAME:
            raise WorkerContainmentError("worker assignment exceeds the IPC limit")
        pending = memoryview(encoded)
        while pending:
            self._wait(self.writer, write=True)
            try:
                pending = pending[os.write(self.writer, pending):]
            except BlockingIOError:
                continue
            except BrokenPipeError:
                raise WorkerContainmentError("worker exited during IPC") from None

    def collect(self) -> None:
        if self.receive() != {"kind": "collect"}:
            raise WorkerContainmentError("worker requested an unsupported capability")

    def prompt(self, context: dict) -> str:
        self.send(context)
        response = self.receive()
        if (set(response) != {"kind", "prompt"} or response["kind"] != "infer"
                or not isinstance(response["prompt"], str) or not response["prompt"].strip()):
            raise WorkerContainmentError("worker supplied an invalid inference proposal")
        return response["prompt"]

    def finish(self) -> None:
        self.send({"kind": "finish"})
        if self.receive() != {"kind": "finished"}:
            raise WorkerContainmentError("worker failed to acknowledge completion")

    def measurements(self) -> tuple[int | None, int | None]:
        """Sample the owned Linux process. An unavailable sample stays unknown."""
        if self.process.poll() is not None:
            return None, None
        try:
            fields = Path(f"/proc/{self.process.pid}/stat").read_text().rpartition(")")[2].split()
            cpu_ms = 1000 * (int(fields[11]) + int(fields[12])) // os.sysconf("SC_CLK_TCK")
            resident = int(fields[21]) * os.sysconf("SC_PAGE_SIZE")
            return cpu_ms, resident if resident >= 0 else None
        except (OSError, ValueError, IndexError):
            return None, None


@contextmanager
def contained_worker(deadline: float, cancellation=None, *, cpu_seconds: int = 2, memory_mb: int = 192):
    if not sys.platform.startswith("linux"):
        raise WorkerContainmentError("worker containment requires Linux")
    with tempfile.TemporaryDirectory(prefix="gamis-worker-") as directory:
        try:
            process = subprocess.Popen([sys.executable, "-I", "-S", "-B", str(_ENTRY), str(os.getpid()),
                                        str(cpu_seconds), str(memory_mb * 1024**2)],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                cwd=directory, env={}, close_fds=True, start_new_session=True)
        except OSError:
            raise WorkerContainmentError("cannot start the contained worker") from None
        with process:
            try:
                worker = WorkerProcess(process, deadline, cancellation)
                ready = worker.receive()
                abi = ready.get("landlock_abi")
                if set(ready) != {"kind", "landlock_abi"} or ready["kind"] != "ready" or type(abi) is not int or abi < 3:
                    raise WorkerContainmentError("worker containment unavailable or handshake rejected")
                worker.landlock_abi = abi
                yield worker
            finally:
                if process.poll() is None:
                    process.kill()
                process.wait()
