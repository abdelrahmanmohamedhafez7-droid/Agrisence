"""Shared support for the A7-CP01 control suite.

Provides the control recorder (structured, non-concealing results), the boundary
subprocess manager (independent receiver observations), journal helpers and the
port allocator. Nothing here is production code.
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from a7h.unixaddr import unix_address

HARNESS_ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# control recording
# ---------------------------------------------------------------------------
@dataclass
class ControlResult:
    control_id: str
    family: str
    title: str
    expected: str
    #: The pytest node that produced this record. Bound by the recorder from the live test context,
    #: not passed by the caller, so a test cannot attribute its result to another test's control.
    node: str | None = None
    #: The execution identity this record belongs to. Copied onto every record by the recorder from
    #: the run context it was created in, so a record is never separable from the run that produced
    #: it. The verifier refuses a record whose identity is absent, which is why these are written for
    #: every record rather than only for controls that choose to.
    candidate_head: str | None = None
    candidate_tree: str | None = None
    run_id: str | None = None
    invocation_id: str | None = None
    parameter_case: str | None = None
    status: str = "INCOMPLETE"
    causal_stage: str | None = None
    observed: dict[str, Any] = field(default_factory=dict)
    evidence: dict[str, Any] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    error_type: str | None = None
    error: str | None = None
    traceback: str | None = None
    started_utc: str | None = None
    finished_utc: str | None = None
    duration_s: float | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "control_id": self.control_id,
            "node": self.node,
            "candidate_head": self.candidate_head,
            "candidate_tree": self.candidate_tree,
            "run_id": self.run_id,
            "invocation_id": self.invocation_id,
            "parameter_case": self.parameter_case,
            "family": self.family,
            "title": self.title,
            "expected": self.expected,
            "status": self.status,
            "causal_stage": self.causal_stage,
            "observed": self.observed,
            "evidence": self.evidence,
            "notes": self.notes,
            "error_type": self.error_type,
            "error": self.error,
            "traceback": self.traceback,
            "started_utc": self.started_utc,
            "finished_utc": self.finished_utc,
            "duration_s": self.duration_s,
        }


class ControlContext:
    def __init__(self, recorder: "ControlRecorder", result: ControlResult):
        self._recorder = recorder
        self.result = result
        self._start = time.monotonic()

    def __enter__(self) -> "ControlContext":
        self.result.started_utc = _utc()
        return self

    def observe(self, **fields: Any) -> None:
        self.result.observed.update(fields)

    def evidence(self, **fields: Any) -> None:
        self.result.evidence.update(fields)

    def note(self, text: str) -> None:
        self.result.notes.append(text)

    def stage(self, stage: str) -> None:
        self.result.causal_stage = stage

    def finish(self, status: str = "PASS", **observed: Any) -> None:
        self.result.observed.update(observed)
        self.result.status = status
        self._close()

    def _close(self) -> None:
        if self.result.finished_utc is None:
            self.result.finished_utc = _utc()
            self.result.duration_s = round(time.monotonic() - self._start, 4)

    def __exit__(self, exc_type, exc, tb) -> bool:
        if exc_type is not None:
            self.result.error_type = exc_type.__name__
            self.result.error = str(exc)[:800]
            self.result.traceback = "".join(traceback.format_exception(exc_type, exc, tb))[-4000:]
            self.result.status = "FAIL" if issubclass(exc_type, AssertionError) else "ERROR"
            self._close()
            self._recorder._persist()
            return False  # never conceal: the exception propagates to pytest
        if self.result.status == "INCOMPLETE":
            self.result.status = "ERROR"
            self.result.error = "control body did not call finish()"
            self._close()
            self._recorder._persist()
            raise RuntimeError(f"control {self.result.control_id} did not call finish()")
        self._recorder._persist()
        return False


#: The node owning the currently executing test. Set by ``conftest.pytest_runtest_protocol``.
#:
#: ``pytest.current_node`` does not exist (checked against pytest 8.3.4), so the previous read returned
#: ``None`` for every record and no control was attributable to the test the manifest names for it.
#: The value is maintained by the test lifecycle hook rather than a fixture argument so a helper, a
#: fixture finaliser and a nested call all report the same node as the test that owns them.
_CURRENT_NODE: list[str | None] = [None]


def set_current_test_node(nodeid: str | None) -> None:
    _CURRENT_NODE[0] = nodeid.replace("\\", "/") if isinstance(nodeid, str) and nodeid else None


def current_test_node() -> str | None:
    """The pytest node currently executing, or ``None`` outside a test."""
    return _CURRENT_NODE[0]


#: The exact parameter case of the running test, e.g. ``[A7-N04]``. A node id can cover many cases,
#: so the node alone cannot say which one ran. It is published by the same hook that publishes the
#: node, from pytest's own ``callspec``, rather than by the test, so a test cannot claim another case.
_CURRENT_CASE: list[str | None] = [None]


def set_current_parameter_case(case: str | None) -> None:
    _CURRENT_CASE[0] = case or None


def current_parameter_case() -> str | None:
    return _CURRENT_CASE[0]


class ControlRecorder:
    def __init__(self, path: Path):
        self.path = path
        self.results: list[ControlResult] = []
        #: Set by the run so every record can be attributed to the run that produced it.
        self.candidate: str | None = None
        self.run_id: str | None = None
        #: The tree and invocation are part of the identity too: a head without its tree cannot
        #: distinguish two commits with the same content, and a run id without the invocation cannot
        #: say which producer execution the record came from.
        self.candidate_tree: str | None = None
        self.invocation_id: str | None = None
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._persist()

    def control(
        self,
        control_id: str,
        *,
        family: str,
        title: str,
        expected: str,
        causal_stage: str | None = None,
    ) -> ControlContext:
        result = ControlResult(
            control_id=control_id,
            node=current_test_node(),
            # Captured *here*, at the same instant as the node, for the same reason: the identity of
            # what produced this record is only knowable while the test that produced it is running.
            # It was previously filled in later, at persist time, from a module-global that had
            # already advanced to whichever test last had a callspec - so a bare-node record ended
            # up carrying another test's parameter case. Measured on a real host-only run: 50 of 56
            # records attributed a case they did not run.
            parameter_case=current_parameter_case(),
            family=family,
            title=title,
            expected=expected,
            causal_stage=causal_stage,
        )
        self.results.append(result)
        return ControlContext(self, result)

    def record_not_executed(
        self, control_id: str, *, family: str, title: str, expected: str, reason: str
    ) -> None:
        result = ControlResult(
            control_id=control_id,
            node=current_test_node(),
            parameter_case=current_parameter_case(),
            family=family,
            title=title,
            expected=expected,
            status="NOT_EXECUTED",
            notes=[reason],
            started_utc=_utc(),
            finished_utc=_utc(),
            duration_s=0.0,
        )
        self.results.append(result)
        self._persist()

    def _bind_identity(self, result: ControlResult) -> None:
        """Copy the run identity onto a record.

        Recorded as-is, including ``None``: a missing identity must stay visibly missing so the
        verifier can refuse it. Defaulting to a plausible value here would manufacture the binding
        that the verifier is supposed to check.
        """
        result.candidate_head = self.candidate
        result.candidate_tree = self.candidate_tree
        result.run_id = self.run_id
        result.invocation_id = self.invocation_id
        # The parameter case is NOT filled in here. Persist runs repeatedly and after later tests
        # have run, so reading the module-global at this point attributes whatever case was current
        # *then*, which may belong to a different test entirely. The case is captured when the
        # record is created, alongside the node, so a record can only ever report the case that was
        # actually running when it was produced.

    def _persist(self) -> None:
        for result in self.results:
            self._bind_identity(result)
        payload = {
            "generated_utc": _utc(),
            "candidate": self.candidate,
            "candidate_tree": self.candidate_tree,
            "run_id": self.run_id,
            "invocation_id": self.invocation_id,
            "control_count": len(self.results),
            "status_counts": self.status_counts(),
            "controls": [r.as_dict() for r in self.results],
        }
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        tmp.replace(self.path)

    def status_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for result in self.results:
            counts[result.status] = counts.get(result.status, 0) + 1
        return counts


def _utc() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()) + f".{int((time.time() % 1) * 1e6):06d}Z"


# ---------------------------------------------------------------------------
# ports
# ---------------------------------------------------------------------------
class PortAllocator:
    def __init__(self, base: int):
        self.base = base
        self._next = base
        self.allocated: list[int] = []

    def next(self) -> int:
        port = self._next
        self._next += 1
        self.allocated.append(port)
        return port


# ---------------------------------------------------------------------------
# journals
# ---------------------------------------------------------------------------
class JournalCorrupt(RuntimeError):
    """A journal is structurally damaged; its records cannot be trusted as a complete observation."""


#: How long a reader waits for an in-flight append to be terminated by a newline, and how often it
#: re-reads while waiting. These are observational only: nothing about the run's behaviour changes.
read_settle_timeout = 2.0
read_settle_poll = 0.005


def read_journal(path: Path, *, strict: bool = True) -> list[dict[str, Any]]:
    """Read a boundary journal, refusing to hide structural damage.

    ``read_journal`` previously turned every damaged line into an
    ``{"record": "unparseable_line"}`` entry. That made real corruption look like an ordinary
    record: the caller's record count silently dropped by one and a missing observation could be
    mistaken for an observation that happened to be malformed. NUL bytes and undecodable lines are
    now a hard error, because a corrupt observation record must never be consumed as evidence.
    """
    if not path.exists():
        return []
    # The writer emits one record per line and flushes, but a reader can still observe a file
    # mid-append: the bytes land while the reader is copying them, so the final record looks
    # unterminated even though it is perfectly valid a millisecond later. That produced both the
    # "NUL hole" and "torn record" symptoms. A record is only an observation once it is terminated
    # by a newline, so wait briefly for that to become true rather than reporting damage for an
    # append that is still in flight.
    raw = path.read_bytes()
    deadline = time.monotonic() + read_settle_timeout
    while raw and not raw.endswith(b"\n") and time.monotonic() < deadline:
        time.sleep(read_settle_poll)
        raw = path.read_bytes()
    if b"\x00" in raw:
        raise JournalCorrupt(
            f"{path}: contains {raw.count(chr(0).encode())} NUL bytes "
            f"({len(raw)} bytes total)")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise JournalCorrupt(f"{path}: not valid UTF-8: {exc}") from exc
    out = []
    for number, line in enumerate(text.splitlines(), start=1):
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError as exc:
            if strict:
                raise JournalCorrupt(f"{path}: record {number} is not JSON: {exc}") from exc
            out.append({"record": "unparseable_line", "raw": line[:400]})
    return out


def wait_journal(
    path: Path, predicate: Callable[[dict[str, Any]], bool], timeout: float = 5.0
) -> dict[str, Any] | None:
    deadline = time.monotonic() + timeout
    while True:
        for entry in read_journal(path):
            if predicate(entry):
                return entry
        if time.monotonic() >= deadline:
            return None
        time.sleep(0.03)


# ---------------------------------------------------------------------------
# boundary process
# ---------------------------------------------------------------------------
class BoundaryProcess:
    """Runs ``a7h.boundary`` as a separate OS process and talks to its control socket."""

    def __init__(self, *, name: str, config: dict[str, Any], run_root: Path, pylib: Path):
        self.name = name
        self.config = config
        self.run_root = run_root
        self.pylib = pylib
        self.dir = run_root / "boundaries" / name
        self.dir.mkdir(parents=True, exist_ok=True)
        self.journal_path = self.dir / "journal.jsonl"
        self.config_path = self.dir / "config.json"
        self.control_path = self.dir / "control.sock"
        self.proc: subprocess.Popen[bytes] | None = None
        self.exit_code: int | None = None
        self.netns: str | None = None
        self.stdout_path = self.dir / "stdout.log"
        self.stderr_path = self.dir / "stderr.log"

    def start(self, timeout: float = 20.0) -> dict[str, Any]:
        config = dict(self.config)
        config["journal_path"] = str(self.journal_path)
        config["control_path"] = str(self.control_path)
        self.config_path.write_text(json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8")
        self.config_path.chmod(0o600)
        env = dict(os.environ)
        env["PYTHONPATH"] = os.pathsep.join([str(HARNESS_ROOT), str(self.pylib)])
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["PYTHONUNBUFFERED"] = "1"
        self._stdout = self.stdout_path.open("wb")
        self._stderr = self.stderr_path.open("wb")
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "a7h.boundary", "--config", str(self.config_path)],
            cwd=str(HARNESS_ROOT),
            env=env,
            stdout=self._stdout,
            stderr=self._stderr,
        )
        try:
            self.netns = os.readlink(f"/proc/{self.proc.pid}/ns/net")
            if self.netns != os.readlink("/proc/self/ns/net") or self.netns == env.get("A7_HOST_NETNS"):
                raise RuntimeError("receiver process namespace mismatch")
        except Exception:
            self.stop()
            raise
        ready = wait_journal(
            self.journal_path,
            lambda e: e.get("record") in ("ready", "startup_failed"),
            timeout=timeout,
        )
        if ready is not None and ready.get("record") == "ready":
            # Confirm the broker actually granted the subscription before the caller publishes.
            subscribed = wait_journal(
                self.journal_path,
                lambda e: e.get("record") == "subscribe" and e.get("observation"),
                timeout=timeout,
            )
            if subscribed is None:
                self.stop()
                raise RuntimeError(f"boundary {self.name} never confirmed its subscription")
        if ready is None:
            tail = self.stderr_path.read_text(errors="replace")[-800:] if self.stderr_path.exists() else ""
            self.stop()
            raise RuntimeError(f"boundary {self.name} did not become ready; stderr tail: {tail}")
        if ready.get("record") == "startup_failed":
            self.stop()
            raise RuntimeError(f"boundary {self.name} startup failed: {json.dumps(ready)[:600]}")
        return ready

    def journal(self) -> list[dict[str, Any]]:
        return read_journal(self.journal_path)

    def messages(self) -> list[dict[str, Any]]:
        return [e for e in self.journal() if e.get("record") == "message"]

    def wait_messages(self, count: int, timeout: float = 5.0) -> list[dict[str, Any]]:
        deadline = time.monotonic() + timeout
        while True:
            found = self.messages()
            if len(found) >= count:
                return found
            if time.monotonic() >= deadline:
                return found
            time.sleep(0.03)

    def wait_record(
        self, predicate: Callable[[dict[str, Any]], bool], timeout: float = 5.0
    ) -> dict[str, Any] | None:
        return wait_journal(self.journal_path, predicate, timeout)

    def command(self, timeout: float = 15.0, **payload: Any) -> dict[str, Any]:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.settimeout(timeout)
            # Same length-independent addressing as the receiver's bind (a7h.unixaddr).
            with unix_address(self.control_path) as address:
                sock.connect(address)
            sock.sendall((json.dumps(payload) + "\n").encode("utf-8"))
            data = b""
            while b"\n" not in data:
                chunk = sock.recv(65536)
                if not chunk:
                    break
                data += chunk
        return json.loads(data.split(b"\n", 1)[0].decode("utf-8"))

    def stop(self, timeout: float = 10.0) -> int | None:
        if self.proc is None:
            return self.exit_code
        if self.proc.poll() is None:
            try:
                self.command(timeout=5.0, cmd="stop")
            except Exception:
                pass
            try:
                self.proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                self.proc.terminate()
                try:
                    self.proc.wait(timeout=5)
                except subprocess.TimeoutExpired:  # pragma: no cover - defensive
                    self.proc.kill()
                    self.proc.wait(timeout=5)
        self.exit_code = self.proc.returncode
        for handle in (getattr(self, "_stdout", None), getattr(self, "_stderr", None)):
            try:
                if handle is not None:
                    handle.close()
            except OSError:
                pass
        return self.exit_code

    def assert_running(self) -> None:
        if self.proc is None or self.proc.poll() is not None:
            raise RuntimeError(
                f"boundary {self.name} is not running (exit={None if self.proc is None else self.proc.returncode}); "
                "a stopped receiver is never a valid observation"
            )

    def describe(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "journal_path": str(self.journal_path),
            "config_path": str(self.config_path),
            "mode": self.config.get("mode"),
            "protocol": self.config.get("protocol", "v5"),
            "client_id": self.config.get("client_id"),
            "username": self.config.get("username"),
            "port": self.config.get("port"),
            "exit_code": self.exit_code,
            "pid": None if self.proc is None else self.proc.pid,
            "network_namespace": self.netns,
        }


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------
def tail_lines(lines: list[str], limit: int = 12) -> list[str]:
    if len(lines) <= limit:
        return list(lines)
    return lines[:limit] + [f"... ({len(lines) - limit} more lines omitted)"]


def sha256_hex(data: bytes) -> str:
    import hashlib

    return hashlib.sha256(data).hexdigest()


# ---------------------------------------------------------------------------
# synthetic identity constants (all inert, all visibly synthetic)
# ---------------------------------------------------------------------------
BOUNDARY_PRINCIPAL = "synth-principal-boundary"
OBSERVER_PRINCIPAL = "synth-principal-observer"
GATEWAY_PRINCIPAL = "synth-principal-gateway"
UNKNOWN_PRINCIPAL = "synth-principal-unknown"

DEV_A = "synth-principal-dev-a"
DEV_B = "synth-principal-dev-b"
DEV_C = "synth-principal-dev-c"
VEC_MAIN = "synth-principal-vec-main"
VEC_CAM = "synth-principal-vec-cam"

NODE_A = "synth-node-a"
NODE_B = "synth-node-b"
NODE_C = "synth-node-c"
NODE_VEC_MAIN = "sim-main-1"
NODE_VEC_CAM = "sim-camera-1"

TENANT_ALPHA = "synth-tenant-alpha"
TENANT_BETA = "synth-tenant-beta"
TENANT_VECTORS = "synth-tenant-vectors"

ALL_NODE_PRINCIPALS = (DEV_A, DEV_B, DEV_C, VEC_MAIN, VEC_CAM)
ALL_PRINCIPALS = ALL_NODE_PRINCIPALS + (
    BOUNDARY_PRINCIPAL,
    OBSERVER_PRINCIPAL,
    GATEWAY_PRINCIPAL,
    UNKNOWN_PRINCIPAL,
)

SOURCE_PATTERN = "a7/v1/+/+/+"
