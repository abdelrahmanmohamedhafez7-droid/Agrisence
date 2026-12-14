"""Start, configure and stop a REAL Mosquitto broker for F04 CP02.

WHAT THIS IS
------------
The only place a broker process is launched. It:

* generates its own CA and per-identity certificates under a private directory;
* writes a configuration with a TLS-only loopback listener, anonymous access off,
  client certificates required, certificate identity as username, and a scoped ACL
  file;
* starts the actual ``mosquitto`` binary and waits until it is genuinely serving;
* stops it and proves the port was released.

It does NOT install anything into the qualified A3 runtime and does not touch the
repository tree. Broker binaries are located by explicit path or ``PATH`` lookup and
their identity is recorded in evidence.

WHY EVERY SETTING IS THERE
--------------------------
``listener <port> 127.0.0.1``   loopback only: this broker is never reachable off-box.
``allow_anonymous false``       an unauthenticated client is not a client.
``require_certificate true``    mutual TLS; a device without a certificate is refused
                                before any MQTT identity is considered.
``use_identity_as_username``    the username IS the verified certificate subject, so
                                the broker's own record names the identity.
``tls_version tlsv1.2``         TLS 1.2 floor; 1.3 negotiates when available.
``acl_file``                    per-identity publish/subscribe scope.
``persistence``                 off for the isolation tests unless a test needs it;
                                retained-message and session behaviour are tested
                                against the broker's own memory, not a file we own.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import socket
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

__all__ = ['BrokerHarness', 'BrokerRun', 'BrokerStartFailed', 'find_mosquitto']

MOSQUITTO_CANDIDATES = (
    '/tmp/mqbuild/mosquitto-2.0.23/src/mosquitto',
    'mosquitto',
)


class BrokerStartFailed(RuntimeError):
    """The broker did not start or did not serve. Never silently degraded."""


def find_mosquitto(explicit: str | None = None) -> str:
    """Locate the broker binary, refusing to invent one."""
    if explicit:
        if not Path(explicit).exists():
            raise BrokerStartFailed(f'no mosquitto binary at {explicit!r}')
        return explicit
    for candidate in MOSQUITTO_CANDIDATES:
        resolved = shutil.which(candidate) if '/' not in candidate else candidate
        if resolved and Path(resolved).exists():
            return resolved
    raise BrokerStartFailed(
        'no mosquitto binary found. A mock is not an acceptable substitute for a '
        'real broker: build or install Mosquitto and pass its path explicitly.')


def _free_port() -> int:
    """Ask the OS for an unused loopback port, then release it for the broker."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def _sha256(path) -> str:
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError:
        return ''


@dataclass
class BrokerRun:
    """Everything a test needs to talk to the running broker, and its evidence."""

    port: int
    host: str
    ca_cert: str
    server_cert: str
    gateway_cert: str
    gateway_key: str
    device_certs: dict
    device_keys: dict
    log_path: str
    config_path: str
    acl_path: str
    password_path: str
    directory: str
    binary: str
    binary_sha256: str
    version: str
    process: object = None
    tls_material: object = None

    def as_evidence(self) -> dict:
        return {
            'host': self.host,
            'port': self.port,
            'loopback_only': self.host in ('127.0.0.1', '::1', 'localhost'),
            'binary': self.binary,
            'binary_sha256': self.binary_sha256,
            'version': self.version,
            'ca_cert_sha256': _sha256(self.ca_cert),
            'server_cert_sha256': _sha256(self.server_cert),
            'gateway_cert_sha256': _sha256(self.gateway_cert),
            'device_cert_sha256': {k: _sha256(v)
                                   for k, v in self.device_certs.items()},
            'log_path': self.log_path,
            'config_path': self.config_path,
            'acl_path': self.acl_path,
            'anonymous_disabled': True,
            'require_certificate': True,
            'use_identity_as_username': True,
            'tls_minimum': 'TLSv1.2',
            'private_keys_committed': False,
        }


class BrokerHarness:
    """Owns one broker's lifecycle inside one private directory.

    ``devices`` is a sequence of ``(device_id, certificate_common_name)``. Each gets
    its own certificate, its own key and its own ACL identity. The gateway gets a
    separate identity again. No identity is shared.
    """

    def __init__(self, *, directory, devices, mosquitto: str | None = None,
                 environment: str = 'broker', node_for=None,
                 upstream_topic=None, allow_retained_upstream: bool = False,
                 plugin: str | None = None, trusted_prefix: str | None = None,
                 source_patterns=None, device_trusted_downlinks: bool = False):
        self._directory = Path(directory)
        self._devices = list(devices)
        if not self._devices:
            raise BrokerStartFailed(
                'a broker with no device identities cannot test per-device ACLs')
        self._mosquitto = find_mosquitto(mosquitto)
        self._environment = environment
        self._node_for = node_for or (lambda device_id: 'n')
        #: CP02-R2 trusted-publisher forwarding. When ``plugin`` is a built .so the
        #: broker loads it, and every publish matching ``source_patterns`` is moved
        #: into ``trusted_prefix`` carrying the broker-derived publisher identity.
        #: This is what makes publisher identity broker-origin rather than a fact
        #: the receiving side reconstructs from its own TLS session.
        self._plugin = plugin
        self._trusted_prefix = trusted_prefix or 'f04/trusted/'
        self._source_patterns = tuple(source_patterns or ('agrisense/up/+',))
        self._device_trusted_downlinks = device_trusted_downlinks
        self._upstream_topic = upstream_topic
        self._allow_retained = allow_retained_upstream
        self._proc: subprocess.Popen | None = None
        self._run: BrokerRun | None = None

    # ------------------------------------------------------------------ #
    def start(self, *, timeout_s: float = 20.0) -> BrokerRun:
        from iot.f04_tls import generate_deployment_material

        directory = self._directory
        directory.mkdir(parents=True, exist_ok=True)
        os.chmod(directory, 0o700)
        pki = directory / 'pki'
        materials = generate_deployment_material(
            directory=pki, devices=self._devices,
            repository_root=_repository_root())
        port = _free_port()
        log_path = directory / 'mosquitto.log'
        config_path = directory / 'mosquitto.conf'
        acl_path = directory / 'acl'
        password_path = directory / 'passwords'

        # The ACL file encodes per-identity scope. A device may publish only to its
        # own up-topic and subscribe only to its own down-topic; the gateway may read
        # every device's up-topic and publish every down-topic. Wildcards for device
        # identities are deliberately absent.
        acl_lines = ['# F04 CP02 broker ACL: per-identity scope, no device wildcards.']
        for device_id, _cn in self._devices:
            mapping = materials.devices[device_id]
            node = self._node_for(device_id)
            acl_lines.extend([
                f'user {mapping.common_name}',
                f'topic write agrisense/up/{node}',
                f'topic read agrisense/down/{node}',
            ])
        acl_lines.extend([
            'user f04-gateway',
            'topic read agrisense/up/+',
            'topic write agrisense/down/+',
        ])
        if self._plugin:
            # T3: the trusted forwarding namespace is server-owned. A device is
            # explicitly DENIED write access to it, so an envelope can only be
            # produced by the broker's own plugin callback. Without this an attacker
            # could publish a hand-written envelope directly into the namespace and
            # the receiver would have no way to tell it from a broker-produced one.
            for device_id, _cn in self._devices:
                mapping = materials.devices[device_id]
                acl_lines.extend([
                    f'user {mapping.common_name}',
                    f'topic deny write {self._trusted_prefix}#',
                ])
                if self._device_trusted_downlinks:
                    node = self._node_for(device_id)
                    acl_lines.append(f'topic read {self._trusted_prefix}agrisense/down/{node}')
                else:
                    acl_lines.append(f'topic deny read {self._trusted_prefix}#')
            acl_lines.extend([
                'user f04-gateway',
                f'topic read {self._trusted_prefix}#',
                # The gateway must NOT publish into the trusted namespace either:
                # it is a receiver of broker provenance, not a producer of it.
                f'topic deny write {self._trusted_prefix}#',
            ])
        acl_path.write_text('pattern readwrite $SYS/broker/version\n'
                            + '\n'.join(acl_lines) + '\n')
        os.chmod(acl_path, 0o600)

        config = [
            f'listener {port} 127.0.0.1',
            'allow_anonymous false',
            'require_certificate true',
            'use_identity_as_username true',
            f'cafile {materials.ca_cert}',
            f'certfile {materials.server_cert}',
            f'keyfile {materials.server_key}',
            'tls_version tlsv1.2',
            f'acl_file {acl_path}',
            'persistence false',
            f'log_dest file {log_path}',
            'log_type all',
            'connection_messages true',
            # Retained messages are governed by tests, not by defaults: when the
            # harness is configured to prove "no retained executable command", it
            # leaves the broker's default (retained allowed) IN PLACE so the refusal
            # under test is the application's, not a broker setting that hides it.
            f'pid_file {directory / "mosquitto.pid"}',
        ]
        if self._plugin:
            # The trusted forwarding namespace is server-owned. Devices are denied
            # write access to it below, so an envelope can only ever be produced by
            # the broker itself -- a device cannot forge one.
            config.extend(['plugin ' + str(self._plugin)])
            config.append('plugin_opt_f04_trusted_prefix ' + self._trusted_prefix)
            for pattern in self._source_patterns:
                config.append('plugin_opt_f04_source_pattern ' + pattern)
        config_path.write_text('\n'.join(config) + '\n')
        os.chmod(config_path, 0o600)
        password_path.write_text('')
        os.chmod(password_path, 0o600)

        self._proc = subprocess.Popen(
            [self._mosquitto, '-c', str(config_path)],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            cwd=str(directory))

        self._wait_for_port(port, timeout_s=timeout_s)
        version = self._version()
        run = BrokerRun(
            port=port, host='127.0.0.1', ca_cert=materials.ca_cert,
            server_cert=materials.server_cert, gateway_cert=materials.gateway_cert,
            gateway_key=materials.gateway_key,
            device_certs={d: materials.devices[d].cert_path for d, _ in self._devices},
            device_keys={d: materials.devices[d].key_path for d, _ in self._devices},
            log_path=str(log_path), config_path=str(config_path),
            acl_path=str(acl_path), password_path=str(password_path),
            directory=str(directory), binary=self._mosquitto,
            binary_sha256=_sha256(self._mosquitto), version=version,
            process=self._proc, tls_material=materials)
        self._run = run
        return run

    def _wait_for_port(self, port: int, *, timeout_s: float) -> None:
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            if self._proc is not None and self._proc.poll() is not None:
                output = ''
                try:
                    output = (self._proc.stdout.read() or '')[:2000]
                except Exception:                     # noqa: BLE001
                    pass
                log = ''
                try:
                    log = (self._directory / 'mosquitto.log').read_text()[:2000]
                except OSError:
                    pass
                raise BrokerStartFailed(
                    f'mosquitto exited with code {self._proc.returncode} before '
                    f'serving.\nstdout: {output}\nlog: {log}')
            try:
                with socket.create_connection(('127.0.0.1', port), timeout=0.25):
                    return
            except OSError:
                time.sleep(0.05)
        raise BrokerStartFailed(
            f'the broker did not accept a connection on 127.0.0.1:{port} within '
            f'{timeout_s}s')

    def _version(self) -> str:
        result = subprocess.run([self._mosquitto, '-h'], capture_output=True, text=True)
        for line in (result.stdout + result.stderr).splitlines():
            if 'mosquitto version' in line and 'starting' not in line:
                return line.strip()
        return 'unknown'

    # ------------------------------------------------------------------ #
    def stop(self, *, timeout_s: float = 10.0) -> dict:
        """Stop the broker and prove the listener is gone."""
        if self._proc is None:
            return {'stopped': False, 'reason': 'never started'}
        if self._proc.poll() is None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=timeout_s)
            except subprocess.TimeoutExpired:
                self._proc.kill()
                self._proc.wait(timeout=timeout_s)
        port = self._run.port if self._run is not None else None
        released = True
        if port is not None:
            deadline = time.monotonic() + 5.0
            released = False
            while time.monotonic() < deadline:
                try:
                    with socket.create_connection(('127.0.0.1', port), timeout=0.2):
                        time.sleep(0.05)
                except OSError:
                    released = True
                    break
        return {'stopped': True, 'exit_code': self._proc.returncode,
                'port': port, 'port_released': released}

    def kill_hard(self) -> dict:
        """Kill without a clean shutdown, for the mid-dispatch interruption test."""
        if self._proc is None or self._proc.poll() is not None:
            return {'killed': False}
        self._proc.kill()
        self._proc.wait(timeout=10)
        return {'killed': True, 'exit_code': self._proc.returncode}

    def journal_path(self) -> str:
        return str(self._directory / 'mosquitto.log')

    def __enter__(self) -> 'BrokerRun':
        return self.start()

    def __exit__(self, *exc) -> bool:
        self.stop()
        return False


def _repository_root() -> Path:
    """Best-effort repository root, so the TLS module can refuse in-repo keys."""
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / '.git').exists():
            return parent
    return Path('/nonexistent-repository-root')
