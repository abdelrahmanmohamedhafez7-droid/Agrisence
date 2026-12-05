"""Isolated experimental infrastructure: private run root, synthetic credentials,
disposable PKI and local broker lifecycle.

Everything created here lives under a private disposable root outside the
tracked checkout. Nothing is installed host-wide, no application code is
imported or launched, and no application database is opened or created.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import signal
import socket
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from .synthetic import SyntheticRegistry


class EnvironmentBlocked(RuntimeError):
    """A required isolated facility is unavailable; never silently skipped."""


# ---------------------------------------------------------------------------
# private run root
# ---------------------------------------------------------------------------
@dataclass
class RunRoot:
    base: Path

    @classmethod
    def from_env(cls) -> "RunRoot":
        raw = os.environ.get("A7_RUN_ROOT")
        if not raw:
            raise EnvironmentBlocked("A7_RUN_ROOT is not set; run via run_a7_cp01.sh")
        base = Path(raw).resolve()
        if not base.is_dir():
            raise EnvironmentBlocked(f"A7_RUN_ROOT {base} is not a directory")
        return cls(base=base)

    def path(self, *parts: str) -> Path:
        """Path to a file inside the run root; its parent directory is created."""
        target = self.base.joinpath(*parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        return target

    def dir(self, *parts: str) -> Path:
        """Path to a directory inside the run root; the directory is created."""
        target = self.base.joinpath(*parts)
        target.mkdir(parents=True, exist_ok=True)
        return target

    def describe(self) -> dict[str, Any]:
        st = self.base.stat()
        return {
            "path": str(self.base),
            "realpath": str(self.base.resolve()),
            "uid": st.st_uid,
            "gid": st.st_gid,
            "mode": oct(st.st_mode & 0o7777),
            "is_symlink": self.base.is_symlink(),
            "outside_tracked_checkout": True,
        }


# ---------------------------------------------------------------------------
# private toolchain
# ---------------------------------------------------------------------------
@dataclass
class Toolchain:
    mosquitto_prefix: Path
    openssl_prefix: Path
    plugin_so: Path

    @classmethod
    def from_env(cls) -> "Toolchain":
        try:
            mosq = Path(os.environ["A7_MOSQ_PREFIX"]).resolve()
            ossl = Path(os.environ["A7_OPENSSL_PREFIX"]).resolve()
            plugin = Path(os.environ["A7_PLUGIN_SO"]).resolve()
        except KeyError as exc:  # pragma: no cover - environment error path
            raise EnvironmentBlocked(f"missing toolchain environment variable: {exc}") from exc
        for path in (mosq / "sbin" / "mosquitto", ossl / "bin" / "openssl", plugin):
            if not path.exists():
                raise EnvironmentBlocked(f"missing required toolchain artifact: {path}")
        return cls(mosquitto_prefix=mosq, openssl_prefix=ossl, plugin_so=plugin)

    @property
    def mosquitto(self) -> Path:
        return self.mosquitto_prefix / "sbin" / "mosquitto"

    @property
    def mosquitto_passwd(self) -> Path:
        return self.mosquitto_prefix / "bin" / "mosquitto_passwd"

    @property
    def mosquitto_pub(self) -> Path:
        return self.mosquitto_prefix / "bin" / "mosquitto_pub"

    @property
    def mosquitto_sub(self) -> Path:
        return self.mosquitto_prefix / "bin" / "mosquitto_sub"

    @property
    def openssl(self) -> Path:
        return self.openssl_prefix / "bin" / "openssl"

    @property
    def ld_library_path(self) -> str:
        return str(self.mosquitto_prefix / "lib")

    def env(self) -> dict[str, str]:
        env = dict(os.environ)
        env["LD_LIBRARY_PATH"] = self.ld_library_path
        return env

    def versions(self) -> dict[str, Any]:
        broker = subprocess.run(
            [str(self.mosquitto), "-h"], capture_output=True, text=True, env=self.env()
        )
        broker_version = (broker.stdout + broker.stderr).splitlines()[0].strip()
        ossl = subprocess.run(
            [str(self.openssl), "version"], capture_output=True, text=True, env=self.env()
        )
        return {
            "broker_binary": str(self.mosquitto),
            "broker_version_line": broker_version,
            "openssl_binary": str(self.openssl),
            "openssl_version_line": ossl.stdout.strip(),
            "plugin_so": str(self.plugin_so),
        }


# ---------------------------------------------------------------------------
# synthetic credentials
# ---------------------------------------------------------------------------
def generate_passwords(principals: Iterable[str]) -> dict[str, str]:
    """Random synthetic passwords, held in memory only. Never logged or committed."""
    return {p: "a7synth-" + secrets.token_urlsafe(18) for p in principals}


def write_password_file(toolchain: Toolchain, path: Path, passwords: dict[str, str]) -> None:
    """Write a mosquitto password file, feeding each secret on stdin (never argv)."""
    if path.exists():
        path.unlink()
    for index, (principal, secret) in enumerate(sorted(passwords.items())):
        args = [str(toolchain.mosquitto_passwd)]
        if index == 0:
            args.append("-c")
        args += [str(path), principal]
        proc = subprocess.run(
            args,
            input=f"{secret}\n{secret}\n",
            capture_output=True,
            text=True,
            env=toolchain.env(),
            timeout=30,
        )
        if proc.returncode != 0:
            raise EnvironmentBlocked(f"mosquitto_passwd failed for {principal}: {proc.stderr.strip()}")
    path.chmod(0o600)


# ---------------------------------------------------------------------------
# disposable PKI
# ---------------------------------------------------------------------------
MINIMAL_OPENSSL_CONF = """# A7-CP01 minimal OpenSSL configuration for a disposable synthetic PKI.
# Self-contained on purpose: the private static OpenSSL build has no installed
# default openssl.cnf, and no host configuration is read.
[ req ]
default_bits = 2048
distinguished_name = req_dn
prompt = no
string_mask = utf8only

[ req_dn ]
CN = a7-synthetic-placeholder
"""


def build_pki(toolchain: Toolchain, root: RunRoot) -> dict[str, Path]:
    """Create a disposable CA plus server/client certificates. All synthetic."""
    pki = root.dir("pki")
    openssl = str(toolchain.openssl)
    conf = pki / "openssl.cnf"
    conf.write_text(MINIMAL_OPENSSL_CONF, encoding="utf-8")
    env = toolchain.env()
    env["OPENSSL_CONF"] = str(conf)

    def run(args: list[str]) -> None:
        proc = subprocess.run([openssl, *args], capture_output=True, text=True, env=env, timeout=120)
        if proc.returncode != 0:
            raise EnvironmentBlocked(f"openssl {' '.join(args[:3])} failed: {proc.stderr.strip()[:400]}")

    def ext_file(name: str, body: str) -> str:
        target = pki / name
        target.write_text(body, encoding="utf-8")
        return str(target)

    # trusted CA
    run(["req", "-x509", "-newkey", "rsa:2048", "-nodes", "-sha256", "-days", "2",
         "-keyout", str(pki / "ca.key"), "-out", str(pki / "ca.crt"),
         "-subj", "/O=A7-SYNTHETIC/CN=A7-SYNTHETIC-CA",
         "-addext", "basicConstraints=critical,CA:TRUE",
         "-addext", "keyUsage=critical,keyCertSign,cRLSign"])

    # untrusted CA (separate root, used only to prove verification is enforced)
    run(["req", "-x509", "-newkey", "rsa:2048", "-nodes", "-sha256", "-days", "2",
         "-keyout", str(pki / "untrusted-ca.key"), "-out", str(pki / "untrusted-ca.crt"),
         "-subj", "/O=A7-SYNTHETIC/CN=A7-SYNTHETIC-UNTRUSTED-CA",
         "-addext", "basicConstraints=critical,CA:TRUE",
         "-addext", "keyUsage=critical,keyCertSign,cRLSign"])

    def issue(name: str, subject: str, san: str, ca: str, ca_key: str, eku: str) -> None:
        run(["req", "-newkey", "rsa:2048", "-nodes", "-sha256",
             "-keyout", str(pki / f"{name}.key"), "-out", str(pki / f"{name}.csr"),
             "-subj", subject])
        ext = ext_file(
            f"{name}.ext",
            f"basicConstraints=CA:FALSE\nkeyUsage=digitalSignature,keyEncipherment\n"
            f"extendedKeyUsage={eku}\nsubjectAltName={san}\n",
        )
        run(["x509", "-req", "-in", str(pki / f"{name}.csr"), "-CA", str(pki / ca),
             "-CAkey", str(pki / ca_key), "-CAcreateserial", "-out", str(pki / f"{name}.crt"),
             "-days", "2", "-sha256", "-extfile", ext])

    issue("server", "/O=A7-SYNTHETIC/CN=localhost", "DNS:localhost,IP:127.0.0.1",
          "ca.crt", "ca.key", "serverAuth")
    issue("server-wronghost", "/O=A7-SYNTHETIC/CN=wrong.a7.invalid", "DNS:wrong.a7.invalid",
          "ca.crt", "ca.key", "serverAuth")
    issue("server-untrusted", "/O=A7-SYNTHETIC/CN=localhost", "DNS:localhost,IP:127.0.0.1",
          "untrusted-ca.crt", "untrusted-ca.key", "serverAuth")
    issue("client-dev-a", "/O=A7-SYNTHETIC/CN=synth-principal-dev-a", "DNS:synth-principal-dev-a",
          "ca.crt", "ca.key", "clientAuth")
    issue("client-dev-a-untrusted", "/O=A7-SYNTHETIC/CN=synth-principal-dev-a",
          "DNS:synth-principal-dev-a", "untrusted-ca.crt", "untrusted-ca.key", "clientAuth")
    for path in pki.glob("*.key"):
        path.chmod(0o600)
    return {
        "ca_crt": pki / "ca.crt",
        "ca_key": pki / "ca.key",
        "untrusted_ca_crt": pki / "untrusted-ca.crt",
        "server_crt": pki / "server.crt",
        "server_key": pki / "server.key",
        "server_wronghost_crt": pki / "server-wronghost.crt",
        "server_wronghost_key": pki / "server-wronghost.key",
        "server_untrusted_crt": pki / "server-untrusted.crt",
        "server_untrusted_key": pki / "server-untrusted.key",
        "client_dev_a_crt": pki / "client-dev-a.crt",
        "client_dev_a_key": pki / "client-dev-a.key",
        "client_dev_a_untrusted_crt": pki / "client-dev-a-untrusted.crt",
        "client_dev_a_untrusted_key": pki / "client-dev-a-untrusted.key",
    }


# ---------------------------------------------------------------------------
# ACL generation from synthetic server-owned state
# ---------------------------------------------------------------------------
def build_acl_text(
    registry: SyntheticRegistry,
    *,
    boundary_principal: str,
    observer_principal: str,
    boundary_extra: tuple[str, ...] = (),
    device_extra: dict[str, tuple[str, ...]] | None = None,
    anonymous_rules: tuple[str, ...] = (),
    extra_entries: tuple[str, ...] = (),
) -> str:
    """Render a Mosquitto ACL file from synthetic server-owned state.

    Lines before the first ``user`` line apply to anonymous clients. Repeated
    ``user X`` sections accumulate (verified in ``add__acl`` of
    ``security_default.c``), so extra per-principal rules are appended inside the
    principal's own block.
    """
    device_extra = device_extra or {}
    lines: list[str] = ["# A7-CP01 synthetic ACL (non-production)"]
    lines.extend(anonymous_rules)
    if anonymous_rules:
        lines.append("")

    for node in registry.all_nodes():
        lines.append(f"user {node.principal}")
        for stream in registry.up_streams(node):
            lines.append(f"topic write {registry.topic_for(node, stream)}")
        for stream in registry.down_streams(node):
            lines.append(f"topic read {registry.topic_for(node, stream)}")
        for stream in node.acl_extra_write_streams:
            lines.append(f"topic write {registry.topic_for(node, stream)}")
        lines.extend(device_extra.get(node.principal, ()))
        lines.append("")

    lines.append(f"user {boundary_principal}")
    lines.append(f"topic read {registry.trusted_prefix}#")
    for kind, direction in sorted(registry.directions.items()):
        if direction == "down":
            lines.append(f"topic write {registry.topic_prefix}/+/+/{kind}")
    lines.extend(boundary_extra)
    lines.append("")

    lines.append(f"user {observer_principal}")
    lines.append(f"topic read {registry.topic_prefix}/#")
    lines.append("")

    lines.extend(extra_entries)
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# broker lifecycle
# ---------------------------------------------------------------------------
@dataclass
class ListenerSpec:
    port: int
    kind: str = "plain"  # plain | tls | mtls
    cert: Path | None = None
    key: Path | None = None
    cafile: Path | None = None


@dataclass
class BrokerSpec:
    name: str
    listeners: tuple[ListenerSpec, ...]
    password_file: Path | None
    acl_file: Path
    plugin_mode: str | None = None  # None | envelope | property
    allow_anonymous: bool = False
    source_patterns: tuple[str, ...] = ()
    trusted_prefix: str = "a7/trusted/"
    persistence: bool = False
    extra_conf: tuple[str, ...] = ()


class Broker:
    def __init__(self, toolchain: Toolchain, root: RunRoot, spec: BrokerSpec, *, supported_registry=None):
        self._supported_selected = spec.name == "envelope_supported_tls" or supported_registry is not None
        self._supported_registry = supported_registry
        self.toolchain = toolchain
        self.root = root
        self.spec = spec
        self.dir = root.dir("brokers", spec.name)
        self.conf_path = self.dir / "mosquitto.conf"
        self.log_path = self.dir / "broker.log"
        self.proc: subprocess.Popen[bytes] | None = None
        self.exit_code: int | None = None
        self.started_utc: str | None = None
        self.stopped_utc: str | None = None
        self._log_offset = 0
        self.netns: str | None = None
        self.listener_snapshot: list[dict[str, Any]] = []
        self.profile_attestation: dict[str, Any] | None = None

    # -- configuration ----------------------------------------------------
    def render_conf(self) -> str:
        s = self.spec
        lines = [f"# A7-CP01 synthetic broker '{s.name}' (non-production, loopback only)"]
        for listener in s.listeners:
            lines.append(f"listener {listener.port} 127.0.0.1")
            if listener.kind in ("tls", "mtls"):
                lines.append(f"cafile {listener.cafile}")
                lines.append(f"certfile {listener.cert}")
                lines.append(f"keyfile {listener.key}")
                lines.append("tls_version tlsv1.2")
                if listener.kind == "mtls":
                    lines.append("require_certificate true")
                    lines.append("use_identity_as_username true")
        # Inside the private user namespace the harness uid is mapped to 0, so the
        # broker must not attempt to drop privileges to a host user.
        lines.append("user root")
        lines.append(f"allow_anonymous {'true' if s.allow_anonymous else 'false'}")
        if s.password_file is not None:
            lines.append(f"password_file {s.password_file}")
        lines.append(f"acl_file {s.acl_file}")
        lines.append(f"persistence {'true' if s.persistence else 'false'}")
        lines.append(f"log_dest file {self.log_path}")
        lines.append("log_type all")
        lines.append("log_timestamp true")
        lines.append("log_timestamp_format %Y-%m-%dT%H:%M:%S")
        if s.plugin_mode:
            lines.append(f"plugin {self.toolchain.plugin_so}")
            lines.append(f"plugin_opt_a7_mode {s.plugin_mode}")
            lines.append(f"plugin_opt_a7_trusted_prefix {s.trusted_prefix}")
            for pattern in s.source_patterns:
                lines.append(f"plugin_opt_a7_source_pattern {pattern}")
        lines.extend(s.extra_conf)
        return "\n".join(lines) + "\n"

    def write_conf(self) -> None:
        self.conf_path.write_text(self.render_conf(), encoding="utf-8")
        self.conf_path.chmod(0o600)
        self.log_path.write_text("", encoding="utf-8")

    # -- lifecycle --------------------------------------------------------
    def start(self, timeout: float = 20.0, *, preflight=None) -> None:
        host_ns = os.environ.get("A7_HOST_NETNS")
        current_ns = os.readlink("/proc/self/ns/net")
        if not host_ns or current_ns == host_ns:
            raise EnvironmentBlocked("broker startup requires the runner's distinct private net namespace")
        if self._supported_selected or self.spec.name == "envelope_supported_tls":
            if self._supported_registry is None or preflight is not None:
                raise EnvironmentBlocked("supported path requires its built-in validator and registry")
            from a7h.supported_profile import validate_supported_tls
            preflight = lambda broker, pid: validate_supported_tls(broker, self._supported_registry, pid)
        self.write_conf()
        before = preflight(self, None) if preflight else None
        self.started_utc = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        self.proc = subprocess.Popen(
            [str(self.toolchain.mosquitto), "-c", str(self.conf_path)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=self.toolchain.env(),
        )
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.proc.poll() is not None:
                raise EnvironmentBlocked(
                    f"broker {self.spec.name} exited during startup with code {self.proc.returncode}; "
                    f"log tail: {self.log_tail(15)}"
                )
            if all(self._port_open(l.port) for l in self.spec.listeners):
                if self._log_contains("Opening ipv4 listen socket") or self._log_contains("Running"):
                    try:
                        self.netns = os.readlink(f"/proc/{self.proc.pid}/ns/net")
                        self.listener_snapshot = self.listener_report(include_all_owned=self._supported_selected)
                        expected = {listener.port for listener in self.spec.listeners}
                        actual = {entry["port"] for entry in self.listener_snapshot
                                  if entry["owned_by_this_broker"] and entry["address"] == "127.0.0.1"}
                        if self.netns != current_ns or actual != expected or any(
                            not entry["owned_by_this_broker"] or entry["address"] != "127.0.0.1"
                            for entry in self.listener_snapshot
                        ):
                            raise EnvironmentBlocked("broker namespace or listener attribution mismatch")
                        if preflight:
                            after = preflight(self, self.proc.pid)
                            if before != after:
                                raise EnvironmentBlocked("validated broker profile changed during startup")
                            self.profile_attestation = after
                    except Exception:
                        self.stop()
                        raise
                    return
            time.sleep(0.05)
        self.stop()
        raise EnvironmentBlocked(f"broker {self.spec.name} did not become ready within {timeout}s")

    def verify_supported_live(self) -> dict[str, Any]:
        """Revalidate the selected broker; on failure stop it and propagate."""
        if not self._supported_selected or self._supported_registry is None:
            raise EnvironmentBlocked("not a selected supported broker")
        try:
            self.assert_running()
            from a7h.supported_profile import validate_supported_tls
            if (self.netns != os.readlink("/proc/self/ns/net")
                or self.netns != os.readlink(f"/proc/{self.proc.pid}/ns/net")):
                raise EnvironmentBlocked("supported broker namespace changed")
            current = self.listener_report(include_all_owned=True)
            if len(current) != 1 or not current[0]["owned_by_this_broker"] or current[0]["address"] != "127.0.0.1":
                raise EnvironmentBlocked("supported listener attribution changed")
            result = validate_supported_tls(self, self._supported_registry, self.proc.pid)
            if result != self.profile_attestation:
                raise EnvironmentBlocked("supported broker identity changed")
            return result
        except Exception:
            self.stop()
            raise

    def _port_open(self, port: int) -> bool:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                return True
        except OSError:
            return False

    def _log_contains(self, needle: str) -> bool:
        return needle in self.log_path.read_text(encoding="utf-8", errors="replace")

    def stop(self) -> None:
        if self.proc is None:
            return
        if self.proc.poll() is None:
            self.proc.send_signal(signal.SIGTERM)
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:  # pragma: no cover - defensive
                self.proc.kill()
                self.proc.wait(timeout=10)
        self.exit_code = self.proc.returncode
        self.stopped_utc = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    def assert_running(self) -> None:
        if self.proc is None or self.proc.poll() is not None:
            raise EnvironmentBlocked(
                f"broker {self.spec.name} is not running; a stopped broker is never a valid "
                f"security control. log tail: {self.log_tail(15)}"
            )

    # -- log access -------------------------------------------------------
    def log_text(self) -> str:
        return self.log_path.read_text(encoding="utf-8", errors="replace")

    def log_tail(self, lines: int = 20) -> str:
        return "\n".join(self.log_text().splitlines()[-lines:])

    def log_lines(self, pattern: str, since_offset: int | None = None) -> list[str]:
        text = self.log_text()
        start = self._log_offset if since_offset is None else since_offset
        return [ln for ln in text[start:].splitlines() if re.search(pattern, ln)]

    def log_matches(self, pattern: str, since_offset: int | None = None) -> list[tuple[int, str]]:
        """Matching lines with their real offsets in the log.

        ``log_lines`` returns the matched text only, which is enough to *find* a diagnostic but not
        to say where it came from. Reconstructing an offset by summing the matched text lengths is
        not measurement: the matches are substrings of lines, so the sum is neither the start nor
        the end of anything in the log. This reports the actual position of each matched line.
        """
        text = self.log_text()
        start = self._log_offset if since_offset is None else since_offset
        found: list[tuple[int, str]] = []
        pos = 0
        for line in text.splitlines(keepends=True):
            if pos >= start and re.search(pattern, line):
                found.append((pos, line.rstrip("\n")))
            pos += len(line)
        return found

    def wait_log_matches(self, pattern: str, timeout: float = 5.0,
                         since_offset: int | None = None) -> list[tuple[int, str]]:
        """``wait_log`` counterpart that keeps the measured offsets."""
        deadline = time.monotonic() + timeout
        while True:
            matches = self.log_matches(pattern, since_offset)
            if matches:
                return matches
            if time.monotonic() >= deadline:
                return []
            time.sleep(0.05)

    def mark(self) -> int:
        self._log_offset = len(self.log_text())
        return self._log_offset

    def wait_log(self, pattern: str, timeout: float = 5.0, since_offset: int | None = None) -> list[str]:
        deadline = time.monotonic() + timeout
        while True:
            matches = self.log_lines(pattern, since_offset)
            if matches:
                return matches
            if time.monotonic() >= deadline:
                return []
            time.sleep(0.05)

    # -- listener attribution --------------------------------------------
    def listener_report(self, *, include_all_owned: bool = False) -> list[dict[str, Any]]:
        """Attribute expected listeners, and optionally all broker-owned TCP listeners."""
        if self.proc is None:
            return []
        inodes = set()
        fd_dir = Path(f"/proc/{self.proc.pid}/fd")
        try:
            for entry in fd_dir.iterdir():
                try:
                    target = os.readlink(entry)
                except OSError:
                    continue
                if target.startswith("socket:[") and target.endswith("]"):
                    inodes.add(target[8:-1])
        except OSError:  # pragma: no cover - process gone
            return []
        rows: list[dict[str, Any]] = []
        for path, v6 in (("/proc/net/tcp", False), ("/proc/net/tcp6", True)):
            try:
                lines = Path(path).read_text().splitlines()[1:]
            except OSError:  # pragma: no cover
                continue
            for line in lines:
                parts = line.split()
                if len(parts) < 10 or parts[3] != "0A":
                    continue
                addr, port_hex = parts[1].rsplit(":", 1)
                port = int(port_hex, 16)
                inode = parts[9]
                if (port not in {l.port for l in self.spec.listeners}
                    and not (include_all_owned and inode in inodes)):
                    continue
                if v6:
                    ip = ":".join(addr[i:i + 4] for i in range(0, 32, 4))
                else:
                    ip = ".".join(str(int(addr[i:i + 2], 16)) for i in (6, 4, 2, 0))
                rows.append(
                    {
                        "port": port,
                        "address": ip,
                        "inode": inode,
                        "owned_by_this_broker": inode in inodes,
                        "family": "ipv6" if v6 else "ipv4",
                    }
                )
        return rows

    def describe(self) -> dict[str, Any]:
        return {
            "name": self.spec.name,
            "conf_path": str(self.conf_path),
            "conf_sha256": _sha256_text(self.conf_path.read_text(encoding="utf-8")),
            "log_path": str(self.log_path),
            "plugin_mode": self.spec.plugin_mode,
            "allow_anonymous": self.spec.allow_anonymous,
            "listeners": [
                {"port": l.port, "kind": l.kind} for l in self.spec.listeners
            ],
            "started_utc": self.started_utc,
            "stopped_utc": self.stopped_utc,
            "exit_code": self.exit_code,
            "pid": None if self.proc is None else self.proc.pid,
            "network_namespace": self.netns,
            "attributed_listeners_at_start": self.listener_snapshot,
        }


def _sha256_text(text: str) -> str:
    import hashlib

    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def wait_port_closed(port: int, timeout: float = 10.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.3):
                pass
        except OSError:
            return True
        time.sleep(0.05)
    return False
