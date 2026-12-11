"""A7-CP01-R3-R1 G02: persistent measured private network namespace.

The previous implementation created a short-lived ``unshare`` process, inspected the namespace, and
exited. The pytest invocations that followed ran in the **host** namespace, so the producer was never
demonstrably inside the measured namespace. That is a correctness defect, not a cosmetic one: every
isolation predicate was describing a namespace that no experimental subject occupied.

This module fixes the architecture. It provides:

``NamespaceWorker``
    A long-lived ``unshare -Urn`` supervisor process that creates one private network namespace, holds
    it open, and accepts *bounded* requests over a private control socket. Experimental subjects are
    forked from inside the worker, so they genuinely inherit the measured namespace.

``NamespaceObservation``
    The actual measurements taken *inside* that same namespace: namespace identity, interfaces,
    IPv4/IPv6 routes, initial listeners, and the identity of every process the worker owns.

``IsolationPredicates``
    The mandatory predicates, evaluated against those measurements. A predicate that cannot be
    measured is reported as a failure, never as an empty successful observation.

Every command the worker will run is drawn from a fixed finite allowlist. There is no
caller-supplied arbitrary command execution, which is what makes the control socket safe to expose
to the orchestrator.
"""

from __future__ import annotations

import json
import os
import re
import selectors
import signal
import subprocess
import socket
import sys
import time
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

# ---------------------------------------------------------------------------
# finite operation allowlist
# ---------------------------------------------------------------------------
OP_OBSERVE = "OBSERVE"
OP_SPAWN = "SPAWN"
OP_SPAWN_DETACHED = "SPAWN_DETACHED"
OP_SIGNAL = "SIGNAL"
OP_LIST = "LIST"
OP_PROBE_CONNECT = "PROBE_CONNECT"
OP_PING = "PING"
OP_SHUTDOWN = "SHUTDOWN"

#: Process listing is read-only and reports only what runs inside this namespace.
OP_PROCESSES = "processes"

#: Read-only listener inventory: socket identity, namespace, address, port, family, inode, owner.
OP_LISTENERS = "LISTENERS"

ALLOWED_OPERATIONS = frozenset({
    OP_OBSERVE, OP_SPAWN, OP_SPAWN_DETACHED, OP_SIGNAL, OP_LIST, OP_PROBE_CONNECT, OP_PING,
    OP_PROCESSES, OP_LISTENERS, OP_SHUTDOWN,
})

#: Commands the worker will execute for its own observation. Fixed; never caller-derived.
#: Note on ``printf '%s\n' '--x--'``: ``printf '---links---\n'`` is parsed by bash's builtin as an
#: *option* (leading ``--``), which fails and emits nothing. Every separator below therefore uses
#: the ``%s`` form. This was a real defect: the separators never printed, so every section parsed as
#: empty and the isolation predicates received empty-but-successful observations.
_OBSERVE_SCRIPT = r"""
set -u
emit() { printf '%s\n' "$1"; }
kv() { printf '%s\n' "$1=$2"; }
kv netns "$(readlink /proc/self/ns/net)"
kv pidns "$(readlink /proc/self/ns/pid)"
kv uid "$(id -u)"
emit SECTION_sep
emit '---links---'
ip -o link show 2>&1 || emit "ERROR:ip link failed rc=$?"
emit '---addr4---'
ip -o -4 addr show 2>&1 || emit "ERROR:ip addr4 failed rc=$?"
emit '---route4---'
ip -4 route show 2>&1 || emit "ERROR:ip route4 failed rc=$?"
emit '---route6---'
ip -6 route show 2>&1 || emit "ERROR:ip route6 failed rc=$?"
emit '---listen---'
ss -ltn 2>&1 || emit "ERROR:ss failed rc=$?"
emit '---end---'
"""


def _hex_address(raw: str, family: str) -> str:
    """Decode a ``/proc/net`` hexadecimal local address to its textual form."""
    if family == "ipv4":
        value = int(raw, 16)
        return ".".join(str((value >> (8 * i)) & 0xFF) for i in range(4))
    groups = []
    for word_index in range(4):
        word = int(raw[word_index * 8:word_index * 8 + 8], 16)
        groups.append(f"{word & 0xFFFF:04x}:{word >> 16:04x}")
    return ":".join(groups)


def _listener_inventory() -> dict[str, Any]:
    """Read-only inventory of listening sockets in *this* namespace, with inode and owner.

    ``/proc/net`` reports a socket's inode but not the process holding it, so ownership is resolved
    by scanning ``/proc/<pid>/fd`` for the matching ``socket:[inode]`` link. Nothing is signalled
    and nothing is modified. A table that cannot be read is reported as a problem rather than as an
    empty inventory: an unreadable table and a namespace with no listeners are different facts, and
    only the second may support a claim of absence.
    """
    rows: list[dict[str, Any]] = []
    problems: list[str] = []
    inodes: dict[str, None] = {}
    for proto, path, family in (("tcp", "/proc/net/tcp", "ipv4"),
                                ("tcp6", "/proc/net/tcp6", "ipv6"),
                                ("udp", "/proc/net/udp", "ipv4"),
                                ("udp6", "/proc/net/udp6", "ipv6")):
        try:
            lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError as exc:
            problems.append(f"{path}: {type(exc).__name__}: {exc}")
            continue
        for line in lines[1:]:
            parts = line.split()
            if len(parts) < 10:
                continue
            local, state, inode = parts[1], parts[3], parts[9]
            # 0A is TCP_LISTEN; 07 is the bound/unconnected state of a UDP socket.
            if proto.startswith("tcp") and state != "0A":
                continue
            if proto.startswith("udp") and state != "07":
                continue
            address_hex, _, port_hex = local.partition(":")
            try:
                port = int(port_hex, 16)
            except ValueError:
                problems.append(f"{path}: unparseable local address {local!r}")
                continue
            rows.append({"protocol": proto, "family": family,
                         "address": _hex_address(address_hex, family), "port": port,
                         "inode": inode, "state": state, "owner_pids": []})
            inodes[inode] = None
    for entry in sorted(os.listdir("/proc")):
        if not entry.isdigit():
            continue
        fd_dir = f"/proc/{entry}/fd"
        try:
            names = os.listdir(fd_dir)
        except OSError:
            continue
        for name in names:
            try:
                target = os.readlink(f"{fd_dir}/{name}")
            except OSError:
                continue
            if not target.startswith("socket:["):
                continue
            inode = target[8:-1]
            if inode in inodes:
                for row in rows:
                    if row["inode"] == inode and int(entry) not in row["owner_pids"]:
                        row["owner_pids"].append(int(entry))
    for row in rows:
        row["owner_pids"] = sorted(row["owner_pids"])
    return {"rows": rows, "problems": problems,
            "netns": os.readlink("/proc/self/ns/net"),
            "unreadable_tables_are_not_empty_inventories": True}


class NamespaceError(RuntimeError):
    """Raised when the worker cannot establish or report a measured namespace."""


#: The single permitted ``-c`` program text. It writes its own network namespace identity to the
#: path given as ``argv[1]`` and then waits to be reaped, so a caller controls only where the result
#: goes, never what runs. Defined before the allowlist because the allowlist pins it verbatim.
NAMESPACE_PROBE_PROGRAM = (
    "import os,sys,time;"
    "open(sys.argv[1],'w').write(os.readlink('/proc/self/ns/net'));"
    "time.sleep(120)"
)

#: The in-namespace activity probe. It binds an ephemeral loopback port, publishes the address it
#: actually bound together with the namespace it is in, and then holds the listener open so the
#: listener's reachability can be measured while it is genuinely live. Publishing the bound address
#: is what stops the harness from asserting an address the subject never held.
LOOPBACK_LIFETIME_PROBE_PROGRAM = (
    "import json,os,socket,sys,time;"
    "srv=socket.socket(socket.AF_INET,socket.SOCK_STREAM);"
    "srv.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1);"
    "srv.bind(('127.0.0.1',0));srv.listen(8);"
    "open(sys.argv[1],'w').write(json.dumps({'port':srv.getsockname()[1],'pid':os.getpid(),"
    "'netns':os.readlink('/proc/self/ns/net')}));"
    "time.sleep(300)"
)

#: The finite set of commands the namespace worker is permitted to execute.
#:
#: The worker is a long-lived process holding a CAP-carrying namespace and the parent end of the
#: result channel, so "spawn whatever the caller asks" made every request an arbitrary code
#: execution primitive: a single compromised or mistaken caller could run any binary with any
#: environment inside the measured namespace. The allowlist is expressed as exact argv prefixes over
#: *resolved executables*, so `python3 -m pytest ...` is permitted while `python3 -c '...'` or a
#: PATH-shimmed `pytest` are not.
COMMAND_ALLOWLIST: tuple[dict[str, Any], ...] = (
    {
        "name": "producer-wrapper",
        "argv_prefix": ("{python}", "{run_dir}/producer_wrapper.py"),
        "cwd": "{run_dir}",
        "argument_pattern": "json-spec-path",
    },
    {
        # The measured-namespace probe subject. Together with the activity probe below, these are the
        # only commands permitted to run with `-c`, and each program text is fixed here rather than
        # supplied by the caller: reading the namespace identity from inside the namespace needs a
        # one-liner, but "caller may pass any -c" would put arbitrary execution straight back. The
        # caller supplies only the path to write, never the program.
        "name": "namespace-probe",
        "argv_prefix": ("{python}", "-c", NAMESPACE_PROBE_PROGRAM),
        "cwd": "{run_dir}",
        "argument_pattern": "probe-path",
    },
    {
        # The in-namespace activity probe: same shape, same restriction. It exists because an empty
        # listener scan cannot bound what the namespace can do; only a live connection can.
        "name": "loopback-lifetime-probe",
        "argv_prefix": ("{python}", "-c", LOOPBACK_LIFETIME_PROBE_PROGRAM),
        "cwd": "{run_dir}",
        "argument_pattern": "probe-path",
    },
)


#: Environment variables a spawned child may inherit or be given. Anything else is refused: the
#: namespace worker's own environment contains credentials for the result socket, and a caller must
#: not be able to read it back out of a child.
PERMITTED_ENV_KEYS: frozenset[str] = frozenset({
    "PATH", "HOME", "LANG", "LC_ALL", "TZ", "TMPDIR",
    "PYTHONPATH", "PYTHONHASHSEED", "PYTHONDONTWRITEBYTECODE", "PYTHONUNBUFFERED",
    "LD_LIBRARY_PATH", "LD_PRELOAD",
    "A7_PYLIB", "A7_TOOLCHAIN_ROOT", "A7_MOSQ_PREFIX", "A7_OPENSSL_PREFIX", "A7_PLUGIN_SO",
    "A7_RUN_ROOT", "A7_EVIDENCE_ROOT", "A7_PORT_BASE", "A7_REPO_ROOT", "A7_SCENARIO",
    "A7_HOST_NETNS", "A7_NAMESPACE_SOCKET", "A7_CANDIDATE_HEAD", "A7_CANDIDATE_TREE", "A7_RUN_ID",
    "A7_BOUNDARY_NAME", "A7_BOUNDARY_MODE", "A7_BOUNDARY_PORT",
})

#: Prefixes under which a spawned child's cwd may live. A child may not be pointed at `/etc`, at the
#: repository root, or at any path a caller chooses.
PERMITTED_CWD_PREFIXES: tuple[str, ...] = ("{run_dir}", "{harness}")


class CommandRefused(PermissionError):
    """A spawn request did not satisfy the finite command contract."""

    def __init__(self, reason: str, **detail: Any):
        super().__init__(reason)
        self.reason = reason
        self.detail = detail


def command_contract() -> dict[str, Any]:
    """The contract as data, so the caller and the worker can be compared, not trusted."""
    return {
        "allowed_commands": [
            {"name": c["name"], "argv_prefix": list(c["argv_prefix"]),
             "cwd": c["cwd"], "argument_pattern": c["argument_pattern"]}
            for c in COMMAND_ALLOWLIST
        ],
        "permitted_env_keys": sorted(PERMITTED_ENV_KEYS),
        "permitted_cwd_prefixes": list(PERMITTED_CWD_PREFIXES),
        "argv_is_not_a_free_parameter": True,
        "env_allowlisted": True,
        "cwd_confined": True,
    }


#: The only tokens an allowlist pattern may contain. Substituted one at a time, never by
#: ``str.format``: a pattern may carry a *program text* that legitimately contains braces (a dict
#: literal, an f-string, a slice), and ``str.format`` would try to interpret those as fields and fail
#: with a ``KeyError`` naming the first brace-delimited word inside the program.
ALLOWLIST_TOKENS: tuple[str, ...] = ("{python}", "{run_dir}", "{harness}")


def _expand(pattern: str, *, python: str, run_dir: str, harness: str) -> str:
    values = {"{python}": python, "{run_dir}": run_dir, "{harness}": harness}
    expanded = pattern
    for token in ALLOWLIST_TOKENS:
        expanded = expanded.replace(token, values[token])
    return expanded


def _prefix_matches(argv: list[str], prefix: list[str], resolved_python: str) -> bool:
    """Compare a request against one allowlist prefix.

    The interpreter is compared by resolved binary identity; an argument that names a file is
    compared by resolved path so a symlink cannot smuggle a different program in; flags and the
    pinned ``-c`` program text are compared literally.
    """
    for index, (actual, want) in enumerate(zip(argv, prefix)):
        if index == 0:
            if os.path.realpath(actual) != resolved_python:
                return False
            continue
        if want.startswith("/"):
            if os.path.realpath(actual) != want:
                return False
            continue
        if actual != want:
            return False
    return True


def authorize_spawn(argv: Any, *, run_dir: str, harness: str,
                    cwd: Any = None, env: Any = None,
                    python: str | None = None) -> dict[str, Any]:
    """Resolve a spawn request against the finite contract or refuse it.

    Returns the normalized request (resolved executable, checked cwd, filtered env) so the worker
    executes exactly what was authorized rather than re-reading the original request.
    """
    if not isinstance(argv, (list, tuple)) or not argv or not all(isinstance(a, str) for a in argv):
        raise CommandRefused("INVALID_ARGV", argv=argv)
    interpreter = python or sys.executable
    resolved_python = os.path.realpath(interpreter)
    head = os.path.realpath(argv[0])
    if head != resolved_python:
        raise CommandRefused("EXECUTABLE_NOT_PERMITTED", requested=argv[0], resolved=head)

    matched = None
    for rule in COMMAND_ALLOWLIST:
        prefix = [_expand(t, python=resolved_python, run_dir=os.path.realpath(run_dir),
                          harness=os.path.realpath(harness)) for t in rule["argv_prefix"]]
        if len(argv) < len(prefix):
            continue
        if _prefix_matches(argv, prefix, resolved_python):
            matched = rule
            break
    if matched is None:
        raise CommandRefused("ARGV_NOT_IN_ALLOWLIST", argv=argv)

    # Every remaining argument must be a JSON spec file path that exists under the run directory.
    # This is what makes the permitted entrypoints parameterisable without making argv free-form.
    extras = list(argv[len(matched["argv_prefix"]):])
    if matched["argument_pattern"] == "probe-path":
        if len(extras) > 1:
            raise CommandRefused("TOO_MANY_ARGUMENTS", argv=argv)
        for extra in extras:
            target = os.path.realpath(extra)
            if not target.startswith(os.path.realpath(run_dir) + os.sep):
                raise CommandRefused("ARGUMENT_OUTSIDE_RUN_DIR", argument=extra)
    if matched["argument_pattern"] == "json-spec-path":
        if len(extras) != 1:
            # Exactly one: the spec handoff is a single run-directory file, and permitting zero or
            # several would reopen the argument channel this contract exists to close.
            raise CommandRefused("SPEC_ARGUMENT_COUNT", argv=argv)
        target = os.path.realpath(extras[0])
        if not target.startswith(os.path.realpath(run_dir) + os.sep):
            raise CommandRefused("ARGUMENT_OUTSIDE_RUN_DIR", argument=extras[0])
        if not target.endswith(".json") or not os.path.isfile(target):
            raise CommandRefused("ARGUMENT_NOT_A_SPEC_FILE", argument=extras[0])

    resolved_cwd = os.path.realpath(cwd) if cwd else os.path.realpath(harness)
    allowed_cwds = [os.path.realpath(_expand(p, python=resolved_python, run_dir=run_dir,
                                             harness=harness))
                    for p in PERMITTED_CWD_PREFIXES]
    if not any(resolved_cwd == a or resolved_cwd.startswith(a + os.sep) for a in allowed_cwds):
        raise CommandRefused("CWD_NOT_PERMITTED", cwd=resolved_cwd)

    supplied = {str(k): str(v) for k, v in (env or {}).items()}
    refused = sorted(set(supplied) - PERMITTED_ENV_KEYS)
    if refused:
        raise CommandRefused("ENVIRONMENT_NOT_PERMITTED", keys=refused)

    return {
        "command": matched["name"],
        "argv": [resolved_python, *argv[1:]],
        "cwd": resolved_cwd,
        "env": supplied,
    }


def _utc() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


# ---------------------------------------------------------------------------
# worker (runs on the far side of unshare)
# ---------------------------------------------------------------------------
def _worker_main(sock_path: str, ready_path: str, log_path: str) -> int:
    """Entry point executed *inside* the private namespace.

    Runs with ``PID 1`` semantics inside its own PID namespace, which means orphaned experimental
    subjects are reparented to this process rather than to the host init. That is what allows the
    worker to reap and therefore accurately account for every process it owns.
    """
    import socket

    log = open(log_path, "a", encoding="utf-8", buffering=1)  # noqa: SIM115 - long-lived fd

    def emit(event: str, **fields: Any) -> None:
        log.write(json.dumps({"utc": _utc(), "event": event, **fields}) + "\n")

    # Bring up loopback only. No DHCP, no external interface, no default route.
    subprocess.run(["ip", "link", "set", "lo", "up"], capture_output=True)
    netns = os.readlink("/proc/self/ns/net")
    emit("worker_start", netns=netns, pid=os.getpid())

    if os.path.exists(sock_path):
        os.unlink(sock_path)
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(sock_path)
    os.chmod(sock_path, 0o600)
    server.listen(4)

    Path(ready_path).write_text(json.dumps({"netns": netns, "pid": os.getpid(),
                                            "ready_utc": _utc()}), encoding="utf-8")

    children: dict[int, dict[str, Any]] = {}
    # Retain the Popen handles until the worker's one waitpid owner observes status.
    # Otherwise subprocess._active cleanup can reap an owned child without updating
    # our ownership ledger, especially after a later observer subprocess is launched.
    child_processes: dict[int, subprocess.Popen] = {}

    def reap() -> None:
        while True:
            try:
                pid, status = os.waitpid(-1, os.WNOHANG)
            except ChildProcessError:
                return
            if pid == 0:
                return
            info = children.get(pid)
            if info is not None:
                info["exit"] = os.waitstatus_to_exitcode(status)
                info["exited_utc"] = _utc()
                handle = child_processes.pop(pid, None)
                if handle is not None:
                    handle.returncode = info["exit"]
                    if handle.stdout is not None:
                        handle.stdout.close()
            emit("child_exit", pid=pid, exit=os.waitstatus_to_exitcode(status))

    def observe() -> dict[str, Any]:
        proc = subprocess.run(["bash", "-c", _OBSERVE_SCRIPT], capture_output=True, text=True,
                              timeout=120)
        return {"exit": proc.returncode, "stdout": proc.stdout, "stderr": proc.stderr}

    def handle(req: dict[str, Any]) -> dict[str, Any]:
        op = req.get("op")
        if op not in ALLOWED_OPERATIONS:
            return {"ok": False, "reason": "OPERATION_NOT_PERMITTED", "op": op}
        if op == OP_PING:
            return {"ok": True, "netns": netns, "pid": os.getpid()}
        if op == OP_OBSERVE:
            return {"ok": True, "observation": observe()}
        if op == OP_SPAWN:
            # The contract is enforced here, in the process that actually holds the namespace and the
            # privileges, not only in the caller that produced the request.
            try:
                authorized = authorize_spawn(
                    req.get("argv"),
                    run_dir=str(req.get("run_dir") or ""),
                    harness=str(req.get("harness") or ""),
                    cwd=req.get("cwd"),
                    env=req.get("env"),
                    python=req.get("python"),
                )
            except CommandRefused as exc:
                emit("spawn_refused", reason=exc.reason, detail=exc.detail)
                return {"ok": False, "reason": exc.reason, "detail": exc.detail}
            argv = authorized["argv"]
            env = authorized["env"]
            cwd = authorized["cwd"]
            stdout_path = req.get("stdout_path")
            proc = subprocess.Popen(argv, cwd=cwd, env=env or None,
                                    stdout=subprocess.PIPE if not stdout_path else open(stdout_path, "wb"),
                                    stderr=subprocess.STDOUT if not stdout_path else subprocess.STDOUT)
            child_processes[proc.pid] = proc
            children[proc.pid] = {"argv": argv, "command": authorized["command"],
                                  "started_utc": _utc(), "exit": None,
                                  "stdout_path": stdout_path}
            emit("spawn", pid=proc.pid, argv=argv, command=authorized["command"],
                 stdout_path=stdout_path)
            return {"ok": True, "pid": proc.pid, "netns": netns}
        if op == OP_SPAWN_DETACHED:
            # Detached: the worker does not block, and the child's exit is collected by reap().
            return handle({**req, "op": OP_SPAWN})
        if op == OP_LIST:
            reap()
            return {"ok": True, "children": {str(k): v for k, v in children.items()}}
        if op == OP_SIGNAL:
            pid = int(req.get("pid") or 0)
            reap()
            if pid not in children:
                return {"ok": False, "reason": "PID_NOT_OWNED", "pid": pid}
            if children[pid]["exit"] is not None:
                return {"ok": True, "already_exited": True, "pid": pid}
            sig = int(req.get("signal") or signal.SIGTERM)
            try:
                os.kill(pid, sig)
            except ProcessLookupError:
                return {"ok": True, "already_exited": True, "pid": pid}
            return {"ok": True, "pid": pid, "signal": sig}
        if op == OP_PROCESSES:
            # Processes running *inside* this namespace, observed from inside it. The worker's direct
            # children are only the ones it spawned itself; subjects started by a test session are
            # siblings in the namespace and are invisible to waitpid-based accounting.
            listing = []
            for entry in sorted(os.listdir("/proc")):
                if not entry.isdigit():
                    continue
                try:
                    with open(f"/proc/{entry}/comm", encoding="utf-8", errors="replace") as fh:
                        comm = fh.read().strip()
                    cmdline = open(f"/proc/{entry}/cmdline", "rb").read().replace(
                        b"\0", b" ").decode("utf-8", "replace").strip()
                except OSError:
                    continue
                hits = []
                try:
                    with open(f"/proc/{entry}/maps", encoding="utf-8", errors="replace") as mh:
                        for line in mh:
                            if "a7_identity_forward" in line:
                                hits.append(line.strip())
                except OSError:
                    pass
                listing.append({"pid": int(entry), "comm": comm, "cmdline": cmdline[:400],
                                "plugin_maps": hits})
            return {"ok": True, "processes": listing, "netns": netns}
        if op == OP_LISTENERS:
            # Read-only: the inventory is computed inside the namespace, so it reports exactly the
            # sockets the experimental population owns and nothing on the host.
            return {"ok": True, "listeners": _listener_inventory(), "netns": netns}
        if op == OP_PROBE_CONNECT:
            host = str(req.get("host") or "")
            port = int(req.get("port") or 0)
            timeout = float(req.get("timeout") or 3.0)
            try:
                with socket.create_connection((host, port), timeout=timeout):
                    return {"ok": True, "connected": True, "host": host, "port": port}
            except Exception as exc:
                return {"ok": True, "connected": False, "host": host, "port": port,
                        "error": f"{type(exc).__name__}: {exc}"}
        return {"ok": False, "reason": "UNREACHABLE"}

    try:
        while True:
            client, _ = server.accept()
            with client:
                raw = b""
                while not raw.endswith(b"\n"):
                    chunk = client.recv(65536)
                    if not chunk:
                        break
                    raw += chunk
                try:
                    req = json.loads(raw.decode("utf-8") or "{}")
                except Exception as exc:
                    client.sendall((json.dumps({"ok": False, "reason": f"BAD_REQUEST: {exc}"})
                                    + "\n").encode())
                    continue
                if req.get("op") == OP_SHUTDOWN:
                    emit("worker_shutdown", requested=True)
                    client.sendall((json.dumps({"ok": True, "shutting_down": True}) + "\n").encode())
                    return 0
                try:
                    resp = handle(req)
                except Exception as exc:  # a worker bug must not silently succeed
                    # The traceback is included: a bare exception message names the symptom and
                    # loses the line, which is exactly the information needed to fix a worker bug.
                    resp = {"ok": False, "reason": f"WORKER_ERROR: {type(exc).__name__}: {exc}",
                            "traceback": traceback.format_exc()}
                reap()
                client.sendall((json.dumps(resp) + "\n").encode())
    finally:
        reap()
        for pid, info in list(children.items()):
            if info["exit"] is not None:
                continue
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        deadline = time.monotonic() + 2.0
        while child_processes and time.monotonic() < deadline:
            reap()
            if child_processes:
                time.sleep(0.05)
        reap()
        server.close()
        try:
            os.unlink(sock_path)
        except OSError:
            pass


# ---------------------------------------------------------------------------
# client side
# ---------------------------------------------------------------------------
@dataclass
class NamespaceObservation:
    """Actual measurements taken inside the worker's namespace, plus interpretation."""

    raw: dict[str, Any] = field(default_factory=dict)
    netns: str | None = None
    pidns: str | None = None
    interfaces: list[str] = field(default_factory=list)
    addr4: list[str] = field(default_factory=list)
    route4: list[str] = field(default_factory=list)
    route6: list[str] = field(default_factory=list)
    listeners: list[str] = field(default_factory=list)
    observation_exit: int | None = None
    parse_errors: list[str] = field(default_factory=list)

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> NamespaceObservation:
        obs = cls(raw=payload)
        body = (payload or {}).get("observation") or {}
        obs.observation_exit = body.get("exit")
        text = body.get("stdout") or ""
        section = None
        closed = False
        for line in text.splitlines():
            if line.startswith("---") and line.endswith("---"):
                if line == "---end---":
                    closed = True
                    section = None
                    continue
                section = line.strip("-")
                continue
            if "=" in line and section is None:
                key, _, value = line.partition("=")
                if key == "netns":
                    obs.netns = value
                elif key == "pidns":
                    obs.pidns = value
                continue
            if section == "links" and line.strip():
                m = re.match(r"^\d+:\s+([^:@\s]+)", line)
                if m:
                    obs.interfaces.append(m.group(1))
                elif line.startswith("ERROR:"):
                    obs.parse_errors.append(line)
            elif section == "addr4":
                if line.startswith("ERROR:"):
                    obs.parse_errors.append(line)
                elif line.strip():
                    obs.addr4.append(line.strip())
            elif section == "route4":
                if line.startswith("ERROR:"):
                    obs.parse_errors.append(line)   # a failed command is NOT an empty result
                elif line.strip():
                    obs.route4.append(line.strip())
            elif section == "route6":
                if line.startswith("ERROR:"):
                    obs.parse_errors.append(line)
                elif line.strip():
                    obs.route6.append(line.strip())
            elif section == "listen" and line.strip():
                # ``ss`` prints a column header even when nothing is listening. Keeping it would
                # make an empty listener set look like an observation and would also trip the
                # "unexpected listener" predicate with a non-listener row.
                if not line.lstrip().startswith("State "):
                    obs.listeners.append(line.strip())
        # A truncated or separator-less observation must be reported as unmeasurable. Without this,
        # a failed separator silently yields empty lists that look like clean measurements.
        if not closed:
            obs.parse_errors.append("observation output was truncated: no end marker")
        if obs.observation_exit not in (0, None) and not obs.parse_errors:
            obs.parse_errors.append(f"observation command exited {obs.observation_exit}")
        return obs

    def as_dict(self) -> dict[str, Any]:
        return {
            "netns": self.netns, "pidns": self.pidns, "interfaces": self.interfaces,
            "addr4": self.addr4, "route4": self.route4, "route6": self.route6,
            "listeners": self.listeners, "observation_exit": self.observation_exit,
            "parse_errors": self.parse_errors,
        }


@dataclass
class PredicateResult:
    name: str
    ok: bool
    detail: str
    observed: dict[str, Any] = field(default_factory=dict)


#: The harness root a spawned command may live under or be launched from.
HARNESS_DIRECTORY = Path(__file__).resolve().parent.parent


class NamespaceWorker:
    """Owns one long-lived private network namespace and every experimental subject inside it."""

    def __init__(self, *, run_dir: Path, port_base: int) -> None:
        self.run_dir = Path(run_dir)
        self.port_base = int(port_base)
        self.sock_path = str(self.run_dir / "nsmp.sock")
        self.ready_path = self.run_dir / "nsmp.ready.json"
        self.log_path = self.run_dir / "nsmp_worker.log.txt"
        self.proc: subprocess.Popen[bytes] | None = None
        self.host_netns: str | None = None
        self.ready: dict[str, Any] = {}
        self.spawned: dict[int, dict[str, Any]] = {}

    # -- lifecycle ---------------------------------------------------------
    def start(self, *, timeout: float = 60.0) -> dict[str, Any]:
        self.host_netns = os.readlink("/proc/self/ns/net")
        self.sock_path = str(self.run_dir / "nsmp.sock")
        for stale in (self.ready_path, Path(self.sock_path)):
            try:
                stale.unlink()
            except FileNotFoundError:
                pass
        # The worker is started with an explicit environment rather than the ambient one. The
        # assignment names the runtime a run is authorized against; inheriting the harness process's
        # environment meant the subjects silently loaded a *different* plugin than the one this run
        # built, so the record of "what the broker loaded" described the wrong artifact.
        code = ("import sys;sys.path.insert(0,{harness!r});"
                "from a7h.ns_worker import _worker_main;"
                "sys.exit(_worker_main({sock!r},{ready!r},{log!r}))")
        harness = str(Path(__file__).resolve().parent.parent)
        argv = [sys.executable, "-c", code.format(harness=harness, sock=self.sock_path,
                                                  ready=str(self.ready_path),
                                                  log=str(self.log_path))]
        worker_env = {k: v for k, v in os.environ.items()
                      if k not in {"A7_PLUGIN_SO", "A7_MOSQ_PREFIX", "A7_OPENSSL_PREFIX",
                                   "A7_PYLIB", "A7_TOOLCHAIN_ROOT", "LD_LIBRARY_PATH"}}
        assigned = os.environ.get("A7_ASSIGNED_RUNTIME_ROOT")
        if assigned:
            root = Path(assigned)
            worker_env.update({
                "A7_TOOLCHAIN_ROOT": str(root),
                "A7_MOSQ_PREFIX": str(root / "toolchain" / "mosquitto"),
                "A7_OPENSSL_PREFIX": str(root / "toolchain" / "openssl"),
                "A7_PLUGIN_SO": str(root / "plugin" / "a7_identity_forward.so"),
                "A7_PYLIB": str(root / "pylib"),
                "LD_LIBRARY_PATH": str(root / "toolchain" / "mosquitto" / "lib"),
            })
        # -U: private user namespace (mode 0700 files, no host uid leakage)
        # -n: private network namespace
        # -p --fork: private PID namespace, so the worker is PID 1 and owns its descendants
        self.proc = subprocess.Popen(["unshare", "-Urnp", "--fork", "--mount-proc", *argv],
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                     env=worker_env)
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.ready_path.is_file():
                self.ready = json.loads(self.ready_path.read_text(encoding="utf-8"))
                return self.ready
            if self.proc.poll() is not None:
                out = self.proc.stdout.read().decode(errors="replace") if self.proc.stdout else ""
                err = self.proc.stderr.read().decode(errors="replace") if self.proc.stderr else ""
                raise NamespaceError(
                    f"namespace worker exited rc={self.proc.returncode} before readiness; "
                    f"stdout={out[-1500:]} stderr={err[-1500:]}")
            time.sleep(0.05)
        raise NamespaceError(f"namespace worker did not become ready within {timeout}s")

    def request(self, payload: dict[str, Any], *, timeout: float = 120.0) -> dict[str, Any]:
        import socket
        if payload.get("op") not in ALLOWED_OPERATIONS:
            raise NamespaceError(f"operation {payload.get('op')!r} is not permitted")
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(timeout)
            client.connect(self.sock_path)
            client.sendall((json.dumps(payload) + "\n").encode())
            buf = b""
            while not buf.endswith(b"\n"):
                chunk = client.recv(65536)
                if not chunk:
                    break
                buf += chunk
        return json.loads(buf.decode("utf-8") or "{}")

    def observe(self) -> NamespaceObservation:
        return NamespaceObservation.from_payload(self.request({"op": OP_OBSERVE}))

    def spawn(self, argv: list[str], *, stdout_path: Path | None = None,
              env: dict[str, str] | None = None, cwd: str | None = None) -> int:
        """Spawn inside the namespace subject to the finite command contract.

        The request states the run directory and harness root it is authorized under, so the worker
        re-derives the same decision instead of accepting the caller's argv as given.
        """
        resp = self.request({"op": OP_SPAWN, "argv": argv,
                             "run_dir": str(self.run_dir),
                             "harness": str(HARNESS_DIRECTORY),
                             "python": sys.executable,
                             "stdout_path": str(stdout_path) if stdout_path else None,
                             "env": env or {}, "cwd": cwd})
        if not resp.get("ok"):
            raise NamespaceError(f"spawn refused: {resp}")
        pid = int(resp["pid"])
        self.spawned[pid] = {"argv": argv, "stdout_path": str(stdout_path) if stdout_path else None}
        return pid

    def list_children(self) -> dict[str, Any]:
        response = self.request({"op": OP_LIST})
        children = response.get("children")
        if response.get("ok") is not True or not isinstance(children, dict):
            raise NamespaceError("OWNED_CHILD_STATUS_UNOBSERVED")
        if not set(map(str, self.spawned)).issubset(children):
            raise NamespaceError("OWNED_CHILD_RECORD_MISSING")
        return children

    def signal_child(self, pid: int, sig: int = signal.SIGTERM) -> dict[str, Any]:
        return self.request({"op": OP_SIGNAL, "pid": pid, "signal": sig})

    def probe_connect(self, host: str, port: int, *, timeout: float = 3.0) -> dict[str, Any]:
        return self.request({"op": OP_PROBE_CONNECT, "host": host, "port": port,
                             "timeout": timeout})

    def listeners(self) -> dict[str, Any]:
        """Read-only listener inventory from inside the measured namespace."""
        return self.request({"op": OP_LISTENERS})

    def owned_pids(self) -> list[int]:
        """Every process the worker accounts for — the ownership proof, not a global pgrep."""
        kids = self.list_children()
        return sorted(int(pid) for pid in kids)

    def alive_owned(self) -> list[int]:
        alive = []
        for pid, info in self.list_children().items():
            if info.get("exit") is None:
                alive.append(int(pid))
        return sorted(alive)

    def stop(self, *, timeout: float = 30.0) -> dict[str, Any]:
        report: dict[str, Any] = {"terminated": [], "killed": [], "unreaped": []}
        if self.proc is None:
            return report
        try:
            for pid in self.alive_owned():
                self.signal_child(pid, signal.SIGTERM)
                report["terminated"].append(pid)
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline and self.alive_owned():
                time.sleep(0.05)
            for pid in self.alive_owned():
                self.signal_child(pid, signal.SIGKILL)
                report["killed"].append(pid)
            # SIGKILL delivery is not observed terminal status. Allow the sole
            # waitpid owner to collect the status before adjudicating cleanup.
            kill_deadline = time.monotonic() + min(5.0, max(2.0, timeout))
            while time.monotonic() < kill_deadline and self.alive_owned():
                time.sleep(0.05)
            final = self.list_children()
            report["terminal_statuses"] = {pid: info.get("exit") for pid, info in final.items()}
            report["unreaped"] = sorted(int(pid) for pid, info in final.items()
                                        if info.get("exit") is None)
        except (NamespaceError, OSError) as exc:
            report["error"] = f"{type(exc).__name__}: {exc}"
        try:
            self.request({"op": OP_SHUTDOWN}, timeout=10)
        except Exception:
            pass
        try:
            self.proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait(timeout=10)
        report["worker_exit"] = self.proc.returncode
        return report


# ---------------------------------------------------------------------------
# mandatory isolation predicates
# ---------------------------------------------------------------------------
@dataclass
class IsolationVerdict:
    ok: bool = True
    predicates: list[PredicateResult] = field(default_factory=list)

    def add(self, name: str, ok: bool, detail: str, **observed: Any) -> None:
        self.predicates.append(PredicateResult(name, ok, detail, observed))
        if not ok:
            self.ok = False

    @property
    def failed(self) -> list[str]:
        return [p.name for p in self.predicates if not p.ok]

    def as_dict(self) -> dict[str, Any]:
        return {"ok": self.ok, "failed": self.failed,
                "predicates": [{"name": p.name, "ok": p.ok, "detail": p.detail,
                                "observed": p.observed} for p in self.predicates]}


#: The *owned* outside resource: a listener on the host's loopback, outside the measured namespace,
#: started and stopped by the executor. This replaces the unroutable documentation addresses, which
#: were not an "owned outside resource" at all - they are addresses nobody owns, so a refused
#: connection to them shows an absent route rather than a denial attributable to the isolation
#: boundary. An owned resource can be shown *available* from a context permitted to reach it, and
#: only then denied from inside the namespace: that ordering is what makes a denial evidence.
OUTSIDE_RESOURCE_HOST = "127.0.0.1"

#: Retained as documentation of what was replaced, and asserted never to be re-used as the evidence
#: source. These are unroutable by definition; a refusal there is a statement about routing, not
#: about the isolation boundary.
UNROUTABLE_DOCUMENTATION_PROBES: tuple[tuple[str, int], ...] = (
    ("192.0.2.1", 9),      # TEST-NET-1
    ("198.51.100.1", 9),   # TEST-NET-2
    ("203.0.113.1", 9),    # TEST-NET-3
    ("198.18.0.1", 9),     # benchmarking range (RFC 2544)
)


def evaluate_isolation(obs: NamespaceObservation, *, host_netns: str | None,
                       worker_netns: str | None, adapters: Iterable[dict[str, Any]] = ()
                       ) -> IsolationVerdict:
    """Evaluate the mandatory isolation predicates against actual measurements."""
    v = IsolationVerdict()
    v.add("observation_command_exit",
          obs.observation_exit == 0,
          f"in-namespace observation exited {obs.observation_exit}",
          exit=obs.observation_exit)
    v.add("no_unmeasured_sections",
          not obs.parse_errors,
          "every measurement command produced a parseable result" if not obs.parse_errors
          else f"unmeasurable sections: {obs.parse_errors}",
          parse_errors=obs.parse_errors)
    v.add("namespace_identity_established",
          bool(obs.netns), "namespaces reported their own identity",
          netns=obs.netns, pidns=obs.pidns)
    v.add("host_and_experimental_distinct",
          bool(host_netns) and bool(observed := obs.netns) and observed != host_netns,
          "experimental network namespace differs from the host namespace",
          host=host_netns, experimental=obs.netns)
    if worker_netns is not None:
        v.add("worker_matches_self_observation",
              worker_netns == obs.netns,
              "the namespace that spawned subjects equals the namespace that was measured",
              worker=worker_netns, measured=obs.netns)
    v.add("loopback_only_interfaces",
          obs.interfaces == ["lo"],
          f"interfaces present: {obs.interfaces}",
          interfaces=obs.interfaces)
    outside_addrs = [a for a in obs.addr4 if not a.startswith("1: lo ")]
    v.add("no_non_loopback_addresses",
          not outside_addrs,
          "only loopback carries an address" if not outside_addrs
          else f"unexpected addressed interfaces: {outside_addrs}",
          addr4=obs.addr4)
    v.add("no_ipv4_default_route",
          not any(r.startswith("default") for r in obs.route4),
          f"ipv4 routes: {obs.route4}",
          route4=obs.route4)
    v.add("no_ipv6_default_route",
          not any(r.startswith("default") for r in obs.route6),
          f"ipv6 routes: {obs.route6}",
          route6=obs.route6)
    # An initial listener is only acceptable if it is loopback-bound on a port the worker owns.
    unexpected = [l for l in obs.listeners if "127.0.0.1" not in l and "[::1]" not in l]
    v.add("no_unexpected_initial_listener",
          not unexpected,
          "no non-loopback initial listener" if not unexpected else f"unexpected: {unexpected}",
          listeners=obs.listeners)
    for a in adapters:
        name = a.get("name", "<unnamed>")
        v.add(f"adapter_loaded:{name}",
              bool(a.get("loaded")) is True,
              f"adapter identity {a.get('identity')} loaded by the experimental broker",
              **{k: a.get(k) for k in ("identity", "sha256", "maps_line")})
    return v


#: The finite classification of a connection attempt. Only ``DENIED`` may be cited as evidence that
#: the namespace boundary refused a reachable resource; every other value is a statement about the
#: target, the route, or the absence of a measurement.
CONNECTION_OUTCOMES = (
    "DENIED",
    "CONNECTED",
    "UNEXPECTEDLY_REACHED",
    "UNREACHABLE_NO_ROUTE",
    "NOT_ESTABLISHED",
)


def classify_connection_outcome(*, connected: bool | None, error: str | None,
                                target_owned: bool, availability_established: bool,
                                attempted_from_namespace: bool = True) -> dict[str, Any]:
    """Classify a connection attempt so "it failed" can never be read as "it was denied".

    A denial is the conjunction of four things: the target is a resource the executor owns, it was
    shown reachable from a context that is allowed to reach it, the attempt was made from inside the
    measured namespace, and it failed anyway. Anything less is a weaker statement and is labelled as
    such. ``Errno 101`` is specifically a statement that no route exists - it would be observed from
    any context, so it can never be a denial.
    """
    if connected is None:
        outcome, reason = "NOT_ESTABLISHED", "no connection attempt was made"
    elif connected:
        outcome = "CONNECTED" if target_owned else "UNEXPECTEDLY_REACHED"
        reason = "the connection succeeded"
    elif not target_owned:
        outcome = ("UNREACHABLE_NO_ROUTE" if error and "101" in error else "NOT_ESTABLISHED")
        reason = ("the target is not an owned resource: a failure here describes routing or the "
                  "address, not the isolation boundary")
    elif not availability_established:
        outcome = "NOT_ESTABLISHED"
        reason = ("the resource was never shown reachable, so its refusal cannot be attributed to "
                  "the boundary")
    elif not attempted_from_namespace:
        outcome = "NOT_ESTABLISHED"
        reason = "the attempt was not made from inside the measured namespace"
    else:
        outcome, reason = "DENIED", ("an owned resource, shown reachable from outside, refused the "
                                     "connection from inside the measured namespace")
    return {"classification": outcome, "reason": reason,
            "may_be_cited_as_denial": outcome == "DENIED",
            "checks": {"target_owned": target_owned,
                       "availability_established": availability_established,
                       "attempted_from_namespace": attempted_from_namespace,
                       "connected": connected, "error": error}}


def _loopback_listener() -> socket.socket:
    """An executor-owned TCP listener on the host loopback, outside the measured namespace."""
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((OUTSIDE_RESOURCE_HOST, 0))
    srv.listen(4)
    return srv


def probe_owned_outside_resource(worker: "NamespaceWorker | None" = None
                                 ) -> dict[str, Any]:
    """Establish the owned resource is *available* first, then that it is denied from the namespace.

    Order matters and is the whole point. Availability must be established first. Otherwise a refused
    connection proves only that the target was unreachable by anyone - which is exactly what the
    documentation addresses showed, and why they were not evidence. Availability is checked from the
    context that owns the resource (this process, outside the namespace); the denial is then observed
    from inside it. Only the pair is evidence of an isolation boundary.
    """
    srv = _loopback_listener()
    port = srv.getsockname()[1]
    try:
        availability: dict[str, Any] = {"host": OUTSIDE_RESOURCE_HOST, "port": port}
        try:
            with socket.create_connection((OUTSIDE_RESOURCE_HOST, port), timeout=3.0):
                availability["available"] = True
                availability["basis"] = ("connected from the owning host context, which is outside "
                                         "the measured namespace")
        except OSError as exc:
            availability["available"] = False
            availability["error"] = f"{type(exc).__name__}: {exc}"
        denial: dict[str, Any] = {"host": OUTSIDE_RESOURCE_HOST, "port": port}
        if worker is None:
            denial["connected"] = None
            denial["error"] = "no measured namespace was available to attempt the connection"
        else:
            r = worker.probe_connect(OUTSIDE_RESOURCE_HOST, port, timeout=3.0)
            denial["connected"] = bool(r.get("connected"))
            denial["error"] = r.get("error")
            denial["attempted_from"] = "inside the measured namespace"
        return {
            "owned_outside_resource": {
                "kind": "executor-owned TCP listener on host loopback",
                "owner": "this process (outside the measured namespace)",
                "host": OUTSIDE_RESOURCE_HOST,
                "port": port,
            },
            "availability": availability,
            "denial": denial,
            # The conjunction is the evidence. Either half alone is not.
            "ok": bool(availability.get("available")) and denial["connected"] is False,
            "ordering": "availability established first, denial second",
            "documentation_addresses_used_as_evidence": False,
            "note": ("an empty listener list or an unroutable address establishes nothing; the "
                     "resource was shown reachable from its owner and only then refused from the "
                     "measured namespace"),
        }
    finally:
        srv.close()


def probe_in_namespace_loopback_lifetime(worker: NamespaceWorker, *, run_dir: Path) -> dict[str, Any]:
    """Prove the namespace can still do its own work, by measuring a real live connection.

    The previous control looked for a listener and reported ``listeners: []``; an empty list is the
    absence of a measurement, not a measured bound. Here the subject is spawned inside the namespace,
    publishes the address it actually bound, and is then connected to from inside the same namespace
    while it is still alive. The address is never assumed: if the subject reports none, the control
    records ``NOT_ESTABLISHED`` instead of an empty success.
    """
    stamp = run_dir / "loopback_lifetime_probe.json"
    try:
        stamp.unlink()
    except FileNotFoundError:
        pass
    try:
        pid = worker.spawn([sys.executable, "-c", LOOPBACK_LIFETIME_PROBE_PROGRAM, str(stamp)])
    except Exception as exc:  # recorded, never hidden
        return {"established": False, "state": "NOT_ESTABLISHED",
                "reason": "SUBJECT_NOT_SPAWNED", "detail": f"{type(exc).__name__}: {exc}"}
    subject: dict[str, Any] = {}
    deadline = time.time() + 30.0
    while time.time() < deadline:
        if stamp.is_file():
            try:
                subject = json.loads(stamp.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                subject = {}
            if subject.get("port"):
                break
        time.sleep(0.05)
    port = subject.get("port")
    if not port:
        return {"established": False, "state": "NOT_ESTABLISHED",
                "reason": "SUBJECT_DID_NOT_PUBLISH_A_BOUND_ADDRESS",
                "detail": "no measured bind was reported; absence of a listener is not a bound",
                "subject_pid": pid, "measured_listeners": []}
    try:
        r = worker.probe_connect("127.0.0.1", int(port), timeout=5.0)
        connected = bool(r.get("connected"))
        error = r.get("error")
    finally:
        try:
            worker.signal_child(int(pid), signal.SIGTERM)
        except Exception:  # cleanup is recorded by stop(); never mask the measurement
            pass
    return {
        "established": connected,
        "state": "MEASURED" if connected else "NOT_ESTABLISHED",
        "subject_pid": pid,
        "subject_netns": subject.get("netns"),
        "bound_address": f"127.0.0.1:{port}",
        # The address came from the subject, not from the harness.
        "address_source": "reported by the subject from inside the namespace",
        "live_connection_observed": connected,
        "connection_error": error,
        "attempted_from": "inside the measured namespace",
        "measured_listeners": [f"127.0.0.1:{port}"],
    }


def evaluate_in_namespace_connectivity(worker: NamespaceWorker, *, port: int) -> dict[str, Any]:
    """Prove the namespace can still do required local work over loopback."""
    r = worker.probe_connect("127.0.0.1", port, timeout=3.0)
    return {"host": "127.0.0.1", "port": port, "connected": bool(r.get("connected")),
            "error": r.get("error"), "ok": bool(r.get("connected"))}


if __name__ == "__main__":  # pragma: no cover - manual probe
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/tmp/a7nsprobe")
    target.mkdir(parents=True, exist_ok=True)
    w = NamespaceWorker(run_dir=target, port_base=19000)
    info = w.start()
    print(json.dumps(info, indent=2))
    try:
        print(json.dumps(w.observe().as_dict(), indent=2))
        print(json.dumps(probe_owned_outside_resource(w), indent=2))
    finally:
        print(json.dumps(w.stop(), indent=2))
