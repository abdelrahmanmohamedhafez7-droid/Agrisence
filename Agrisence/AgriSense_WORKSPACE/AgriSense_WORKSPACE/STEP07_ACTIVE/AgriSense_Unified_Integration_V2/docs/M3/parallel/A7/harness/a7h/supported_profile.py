"""Finite plaintext synthetic envelope preflight, development only.

This is not an authoritative enforcement gate. It binds checked bytes around
one actual broker startup; it does not eliminate same-UID races, establish TLS,
prove process memory, validate receiver configuration or provide C4 isolation.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import stat

from a7h import harness_support as hs
from a7h.acl_preflight import validate_synthetic_acl
from a7h.synthetic import FIXTURE_PATH, HARNESS_ROOT


class UnsupportedProfile(ValueError):
    pass


def _regular(path: Path, *, private: bool = False) -> bytes:
    if not path.is_absolute() or any(c.isspace() for c in str(path)):
        raise UnsupportedProfile("path is not a literal absolute single-token path")
    st = path.lstat()
    if not stat.S_ISREG(st.st_mode) or path.is_symlink() or path.resolve(strict=True) != path:
        raise UnsupportedProfile("path is not a canonical regular file")
    if private and (st.st_uid != os.geteuid() or stat.S_IMODE(st.st_mode) != 0o600):
        raise UnsupportedProfile("private input must be owned and mode 0600")
    return path.read_bytes()


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def validate_profile(broker, registry, pid: int | None) -> dict[str, str]:
    """Validate the single finite broker profile before and after startup.

    Expected config is independently enumerated; extra directives, includes,
    property mode, alternative listeners, anonymous auth or ACL changes fail.
    Output contains hashes, never password file content. PID check compares
    actual executable and argv to the validated command. It cannot prove that
    config bytes were not transiently substituted between these observations.
    """
    s = broker.spec
    if (s.name != "envelope_verified" or s.plugin_mode != "envelope" or s.allow_anonymous
        or s.persistence or s.extra_conf or s.source_patterns != (hs.SOURCE_PATTERN,)
        or s.trusted_prefix != "a7/trusted/" or registry.trusted_prefix != "a7/trusted/"
        or registry.topic_prefix != "a7/v1" or len(s.listeners) != 1
        or s.listeners[0].kind != "plain" or s.password_file is None):
        raise UnsupportedProfile("outside the finite envelope profile")
    listener = s.listeners[0]
    if not (1024 <= listener.port <= 65535) or any((listener.cert, listener.key, listener.cafile)):
        raise UnsupportedProfile("unsupported listener")
    for path in (s.password_file, s.acl_file, broker.conf_path, broker.log_path):
        if not path.is_absolute() or not path.is_relative_to(broker.root.base):
            raise UnsupportedProfile("broker runtime path outside assigned root")
    expected = "\n".join([
        "# A7-CP01 synthetic broker 'envelope_verified' (non-production, loopback only)",
        f"listener {listener.port} 127.0.0.1", "user root", "allow_anonymous false",
        f"password_file {s.password_file}", f"acl_file {s.acl_file}", "persistence false",
        f"log_dest file {broker.log_path}", "log_type all", "log_timestamp true",
        "log_timestamp_format %Y-%m-%dT%H:%M:%S", f"plugin {broker.toolchain.plugin_so}",
        "plugin_opt_a7_mode envelope", "plugin_opt_a7_trusted_prefix a7/trusted/",
        "plugin_opt_a7_source_pattern a7/v1/+/+/+", "",
    ]).encode()
    config = _regular(broker.conf_path, private=True)
    if config != expected:
        raise UnsupportedProfile("broker configuration differs from finite profile")
    acl = _regular(s.acl_file, private=True)
    acl_digest = validate_synthetic_acl(acl.decode(), registry,
                                         boundary_principal=hs.BOUNDARY_PRINCIPAL,
                                         observer_principal=hs.OBSERVER_PRINCIPAL)
    password_file = _regular(s.password_file, private=True)
    lines = password_file.decode().splitlines()
    names = [line.split(":", 1)[0] for line in lines]
    if len(names) != len(set(names)) or set(names) != set(hs.ALL_PRINCIPALS):
        raise UnsupportedProfile("password principal set mismatch")
    if any(not line.startswith(name + ":$7$") for name, line in zip(names, lines)):
        raise UnsupportedProfile("unsupported synthetic password entry")
    registry_bytes = _regular(FIXTURE_PATH)
    if registry._raw != json.loads(registry_bytes):
        raise UnsupportedProfile("registry differs from fixture")
    executable = _regular(broker.toolchain.mosquitto)
    adapter = _regular(broker.toolchain.plugin_so)
    source = _regular(HARNESS_ROOT / "plugin" / "a7_identity_forward.c")
    if pid is not None:
        proc = Path(f"/proc/{pid}")
        if not os.path.samefile(proc / "exe", broker.toolchain.mosquitto):
            raise UnsupportedProfile("broker executable mismatch")
        args = (proc / "cmdline").read_bytes().split(b"\0")
        expected_args = [os.fsencode(broker.toolchain.mosquitto), b"-c", os.fsencode(broker.conf_path), b""]
        if args != expected_args:
            raise UnsupportedProfile("broker arguments mismatch")
        plugin_stat = broker.toolchain.plugin_so.stat()
        mapped = False
        for line in (proc / "maps").read_text().splitlines():
            parts = line.split(maxsplit=5)
            if len(parts) == 6 and parts[5] == str(broker.toolchain.plugin_so):
                major, minor = (int(x, 16) for x in parts[3].split(":"))
                if (int(parts[4]) == plugin_stat.st_ino
                    and major == os.major(plugin_stat.st_dev)
                    and minor == os.minor(plugin_stat.st_dev)):
                    mapped = True
        if not mapped:
            raise UnsupportedProfile("validated plugin file not mapped by broker")
    return {"config_sha256": _digest(config), "acl_sha256": acl_digest,
            "password_file_sha256": _digest(password_file), "registry_sha256": _digest(registry_bytes),
            "broker_sha256": _digest(executable), "adapter_sha256": _digest(adapter),
            "adapter_source_sha256": _digest(source)}
