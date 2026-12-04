"""Session fixtures for the A7-CP01 isolated control suite.

NON-PRODUCTION. All infrastructure is created under the private run root given
by ``A7_RUN_ROOT``; nothing is written into the tracked checkout except the
sanitized evidence that the runner copies afterwards.

The suite is executed inside a private network namespace by
``run_a7_cp01.sh``. It must never be pointed at an operational broker.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import Any

import pytest

HARNESS_ROOT = Path(__file__).resolve().parent.parent
if str(HARNESS_ROOT) not in sys.path:
    sys.path.insert(0, str(HARNESS_ROOT))

from a7h import harness_support as hs  # noqa: E402
from a7h.client import MqttClient  # noqa: E402
from a7h.f01reuse import F01Authorities  # noqa: E402
from a7h.infra import (  # noqa: E402
    Broker,
    BrokerSpec,
    ListenerSpec,
    RunRoot,
    Toolchain,
    build_acl_text,
    build_pki,
    generate_passwords,
    write_password_file,
)
from a7h.synthetic import load_registry  # noqa: E402
from a7h.wiretap import WireTap  # noqa: E402

pytest_plugins: list[str] = []


# ---------------------------------------------------------------------------
# managers
# ---------------------------------------------------------------------------
class BrokerManager:
    def __init__(self, run_root: RunRoot, toolchain: Toolchain, registry, password_file: Path, ports, pki):
        self.run_root = run_root
        self.toolchain = toolchain
        self.registry = registry
        self.password_file = password_file
        self.ports = ports
        self.pki = pki
        self._cache: dict[str, Broker] = {}
        self._all: list[Broker] = []
        self.acl_paths: dict[str, Path] = {}

    # -- ACL variants ------------------------------------------------------
    def _acl(self, name: str, **kwargs) -> Path:
        text = build_acl_text(
            self.registry,
            boundary_principal=hs.BOUNDARY_PRINCIPAL,
            observer_principal=hs.OBSERVER_PRINCIPAL,
            **kwargs,
        )
        path = self.run_root.path("acls", f"{name}.acl")
        path.write_text(text, encoding="utf-8")
        path.chmod(0o600)
        self.acl_paths[name] = path
        return path

    def _spec(self, name: str) -> BrokerSpec:
        common = dict(
            password_file=self.password_file,
            source_patterns=(hs.SOURCE_PATTERN,),
            trusted_prefix=self.registry.trusted_prefix,
        )
        if name == "noplugin":
            acl = self._acl(name, boundary_extra=("topic read a7/v1/#",))
            return BrokerSpec(
                name=name,
                listeners=(ListenerSpec(port=self.ports.next(), kind="plain"),),
                acl_file=acl,
                plugin_mode=None,
                **common,
            )
        if name == "envelope":
            acl = self._acl(name)
            return BrokerSpec(
                name=name,
                listeners=(ListenerSpec(port=self.ports.next(), kind="plain"),),
                acl_file=acl,
                plugin_mode="envelope",
                **common,
            )
        if name == "envelope_verified":
            # Separate mutable artifacts from the existing envelope profile.
            acl = self._acl(name)
            return BrokerSpec(
                name=name,
                listeners=(ListenerSpec(port=self.ports.next(), kind="plain"),),
                acl_file=acl,
                plugin_mode="envelope",
                **common,
            )
        if name == "envelope_supported_tls":
            acl = self._acl(name)
            return BrokerSpec(
                name=name,
                listeners=(ListenerSpec(port=self.ports.next(), kind="tls",
                                        cert=self.pki["server_crt"], key=self.pki["server_key"],
                                        cafile=self.pki["ca_crt"]),),
                acl_file=acl, plugin_mode="envelope", **common,
            )
        if name == "property":
            acl = self._acl(name, boundary_extra=(f"topic read {self.registry.topic_prefix}/#",))
            return BrokerSpec(
                name=name,
                listeners=(ListenerSpec(port=self.ports.next(), kind="plain"),),
                acl_file=acl,
                plugin_mode="property",
                **common,
            )
        if name == "property_read_probe":
            # Test-only positive read grant for A's own topic. This enables a
            # same-subscriber liveness control while probing cross-tenant reads.
            own = self.registry.topic_for(self.registry.node(hs.NODE_A), "telemetry")
            acl = self._acl(name, boundary_extra=(f"topic read {self.registry.topic_prefix}/#",),
                            device_extra={hs.DEV_A: (f"topic read {own}",)})
            return BrokerSpec(name=name, listeners=(ListenerSpec(port=self.ports.next(), kind="plain"),),
                              acl_file=acl, plugin_mode="property", **common)
        if name == "property_narrow":
            # Deliberately narrow source pattern + broad device ACL: used only to
            # demonstrate the property-mode coverage assumption.
            acl = self._acl(
                name,
                boundary_extra=(f"topic read {self.registry.topic_prefix}/#",),
                device_extra={
                    p: (f"topic write {self.registry.topic_prefix}/#",) for p in hs.ALL_NODE_PRINCIPALS
                },
            )
            return BrokerSpec(
                name=name,
                listeners=(ListenerSpec(port=self.ports.next(), kind="plain"),),
                acl_file=acl,
                plugin_mode="property",
                password_file=self.password_file,
                source_patterns=(f"{self.registry.topic_prefix}/+/+/telemetry",),
                trusted_prefix=self.registry.trusted_prefix,
            )
        if name == "envelope_broad":
            acl = self._acl(
                name,
                device_extra={p: (f"topic write {self.registry.topic_prefix}/#",) for p in hs.ALL_NODE_PRINCIPALS},
                extra_entries=(f"user {hs.UNKNOWN_PRINCIPAL}", f"topic write {self.registry.topic_prefix}/#"),
            )
            return BrokerSpec(
                name=name,
                listeners=(ListenerSpec(port=self.ports.next(), kind="plain"),),
                acl_file=acl,
                plugin_mode="envelope",
                **common,
            )
        if name == "envelope_trustedwrite":
            acl = self._acl(
                name,
                device_extra={hs.DEV_A: (f"topic write {self.registry.trusted_prefix}#",)},
            )
            return BrokerSpec(
                name=name,
                listeners=(ListenerSpec(port=self.ports.next(), kind="plain"),),
                acl_file=acl,
                plugin_mode="envelope",
                **common,
            )
        if name == "envelope_anon":
            node_a = self.registry.node(hs.NODE_A)
            topic = self.registry.topic_for(node_a, "telemetry")
            acl = self._acl(name, anonymous_rules=(f"topic write {topic}",))
            return BrokerSpec(
                name=name,
                listeners=(ListenerSpec(port=self.ports.next(), kind="plain"),),
                acl_file=acl,
                plugin_mode="envelope",
                allow_anonymous=True,
                **common,
            )
        if name == "tls":
            acl = self._acl(name)
            pki = self.pki
            return BrokerSpec(
                name=name,
                listeners=(
                    ListenerSpec(
                        port=self.ports.next(), kind="tls",
                        cert=pki["server_crt"], key=pki["server_key"], cafile=pki["ca_crt"],
                    ),
                    ListenerSpec(
                        port=self.ports.next(), kind="tls",
                        cert=pki["server_wronghost_crt"], key=pki["server_wronghost_key"],
                        cafile=pki["ca_crt"],
                    ),
                    ListenerSpec(
                        port=self.ports.next(), kind="tls",
                        cert=pki["server_untrusted_crt"], key=pki["server_untrusted_key"],
                        cafile=pki["untrusted_ca_crt"],
                    ),
                    ListenerSpec(
                        port=self.ports.next(), kind="mtls",
                        cert=pki["server_crt"], key=pki["server_key"], cafile=pki["ca_crt"],
                    ),
                ),
                acl_file=acl,
                plugin_mode="envelope",
                **common,
            )
        if name == "retention":
            acl = self._acl(name)
            return BrokerSpec(
                name=name,
                listeners=(ListenerSpec(port=self.ports.next(), kind="plain"),),
                acl_file=acl,
                plugin_mode="envelope",
                **common,
            )
        raise KeyError(f"unknown broker profile {name!r}")

    # -- lifecycle ---------------------------------------------------------
    def get(self, name: str) -> Broker:
        broker = self._cache.get(name)
        if broker is None:
            broker = self.fresh(name)
            self._cache[name] = broker
        return broker

    def fresh(self, name: str) -> Broker:
        spec = self._spec(name)
        broker = Broker(self.toolchain, self.run_root, spec)
        broker.start()
        self._all.append(broker)
        return broker

    def stop_all(self) -> list[dict[str, Any]]:
        described = []
        for broker in self._all:
            broker.stop()
            described.append(broker.describe())
        return described


class BoundaryManager:
    def __init__(
        self,
        run_root: RunRoot,
        pylib: Path,
        backend_root: Path,
        registry_path: Path,
        trusted_prefix: str,
    ):
        self.run_root = run_root
        self.pylib = pylib
        self.backend_root = backend_root
        self.registry_path = registry_path
        self.trusted_prefix = trusted_prefix
        self._all: list[hs.BoundaryProcess] = []

    def start(
        self,
        name: str,
        *,
        port: int,
        mode: str,
        username: str,
        password: str,
        protocol: str = "v5",
        tls: dict[str, Any] | None = None,
        subscriptions: list[dict[str, Any]] | None = None,
        clean_start: bool = True,
        session_expiry_interval: int | None = None,
        client_id: str | None = None,
        allow_image_upload_over_mqtt: bool = False,
    ) -> hs.BoundaryProcess:
        config = {
            "name": name,
            "mode": mode,
            "port": port,
            "protocol": protocol,
            "username": username,
            "password": password,
            "client_id": client_id or f"a7-boundary-{name}",
            "tls": tls,
            "subscriptions": subscriptions
            if subscriptions is not None
            else [{"topic": f"{self.trusted_prefix}#", "qos": 1}],
            "clean_start": clean_start,
            "session_expiry_interval": session_expiry_interval,
            "backend_root": str(self.backend_root),
            "registry_path": str(self.registry_path),
            "allow_image_upload_over_mqtt": allow_image_upload_over_mqtt,
        }
        boundary = hs.BoundaryProcess(
            name=name, config=config, run_root=self.run_root.base, pylib=self.pylib
        )
        boundary.start()
        self._all.append(boundary)
        return boundary

    def finalise_test(self) -> list[dict[str, Any]]:
        """Stop (and therefore flush and close) every boundary started during this test.

        Boundaries used to live for the whole session and were only stopped in ``stop_all`` at the
        very end. That left every per-test journal open with partially buffered records: 20 of 27
        boundary journals on disk had no final record at all, and two tests carried the same
        boundary name, so one silently took over the other's process and file. Finalising per test
        makes each test's observation record complete before the next test begins.
        """
        described = []
        for boundary in self._all:
            try:
                boundary.stop()
            except Exception as exc:  # recorded, never hidden
                described.append({"name": boundary.name, "stop_error": f"{type(exc).__name__}: {exc}"})
                continue
            described.append(boundary.describe())
        self._all = []
        return described

    def stop_all(self) -> list[dict[str, Any]]:
        return self.finalise_test()


class TapManager:
    def __init__(self, run_root: RunRoot, ports):
        self.run_root = run_root
        self.ports = ports
        self._all: list[WireTap] = []

    def start(self, name: str, target_port: int, *, opaque: bool = False) -> WireTap:
        journal = self.run_root.path("taps", f"{name}.jsonl")
        tap = WireTap(
            name=name,
            listen_port=self.ports.next(),
            target_port=target_port,
            journal_path=journal,
            opaque=opaque,
        )
        tap.start()
        self._all.append(tap)
        return tap

    def stop_all(self) -> list[dict[str, Any]]:
        described = []
        for tap in self._all:
            tap.stop()
            described.append(
                {
                    "name": tap.name,
                    "listen_port": tap.listen_port,
                    "target_port": tap.target_port,
                    "journal_path": str(tap.journal_path),
                    "event_count": len(tap.events()),
                }
            )
        return described


class DeviceManager:
    def __init__(self):
        self._all: list[MqttClient] = []

    def make(
        self,
        *,
        client_id: str,
        port: int,
        username: str | None,
        password: str | None,
        protocol: str = "v5",
        tls: dict[str, Any] | None = None,
        clean_start: bool = True,
        session_expiry_interval: int | None = None,
    ) -> MqttClient:
        client = MqttClient(
            client_id=client_id,
            port=port,
            protocol=protocol,
            username=username,
            password=password,
            tls=tls,
            clean_session=clean_start,
            session_expiry_interval=session_expiry_interval,
        )
        self._all.append(client)
        return client

    def close_all(self) -> None:
        for client in self._all:
            client.close()


# ---------------------------------------------------------------------------
# fixtures
# ---------------------------------------------------------------------------
@pytest.fixture(scope="session")
def run_root() -> RunRoot:
    return RunRoot.from_env()


@pytest.fixture(scope="session")
def toolchain() -> Toolchain:
    return Toolchain.from_env()


@pytest.fixture(scope="session")
def pylib() -> Path:
    raw = os.environ.get("A7_PYLIB")
    if not raw:
        raise RuntimeError("A7_PYLIB is not set; run via run_a7_cp01.sh")
    return Path(raw).resolve()


@pytest.fixture(scope="session")
def f01() -> F01Authorities:
    return F01Authorities()


@pytest.fixture(scope="session")
def registry(f01: F01Authorities):
    return load_registry(f01.directions)


@pytest.fixture(scope="session")
def passwords() -> dict[str, str]:
    return generate_passwords(hs.ALL_PRINCIPALS)


@pytest.fixture(scope="session")
def password_file(run_root: RunRoot, toolchain: Toolchain, passwords: dict[str, str]) -> Path:
    path = run_root.path("pw.txt")
    write_password_file(toolchain, path, passwords)
    return path


@pytest.fixture(scope="session")
def pki(run_root: RunRoot, toolchain: Toolchain) -> dict[str, Path]:
    return build_pki(toolchain, run_root)


@pytest.fixture(scope="session")
def ports() -> hs.PortAllocator:
    return hs.PortAllocator(int(os.environ.get("A7_PORT_BASE", "18840")))


@pytest.fixture(scope="session")
def recorder(run_root: RunRoot) -> hs.ControlRecorder:
    rec = hs.ControlRecorder(run_root.path("controls.json"))
    # Bind the execution identity the run declared, so every record is attributable to the
    # candidate and run under test rather than to an anonymous producer process.
    # Every part of the identity is taken from the run context, never defaulted: a missing value has
    # to stay missing so the verifier can refuse it instead of reading a manufactured binding.
    rec.candidate = os.environ.get("A7_CANDIDATE_HEAD") or None
    rec.candidate_tree = os.environ.get("A7_CANDIDATE_TREE") or None
    rec.run_id = os.environ.get("A7_RUN_ID") or None
    rec.invocation_id = os.environ.get("A7_INVOCATION_ID") or None
    rec._persist()
    return rec


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_protocol(item, nextitem):
    """Publish the node owning each test so a control record can name its own producer.

    A control record that cannot name the test that emitted it is unattributable, and the verifier
    refuses it. This is the only mechanism that covers records written from a helper, a fixture
    finaliser, or a nested call. ``hookwrapper`` matters: ``pytest_runtest_protocol`` is a
    firstresult hook, so a bare generator would be handed back as its result and the test would
    never run.
    """
    hs.set_current_test_node(getattr(item, "nodeid", None))
    # The exact parameter case, taken from pytest's own callspec. A node id can cover many cases, so
    # the node alone cannot say which one produced a record; the case is published here, by the
    # framework, so a test cannot claim a case it did not run.
    callspec = getattr(item, "callspec", None)
    hs.set_current_parameter_case(getattr(callspec, "id", None) if callspec is not None else None)
    try:
        yield
    finally:
        hs.set_current_test_node(getattr(nextitem, "nodeid", None))
        nxt = getattr(nextitem, "callspec", None)
        hs.set_current_parameter_case(getattr(nxt, "id", None) if nxt is not None else None)


def write_loaded_adapter_observation(run_root) -> dict:
    """Record which namespace process maps the assigned adapter while the brokers are alive.

    Namespace PIDs are local to the namespace, so this must be asked of the worker rather than
    resolved from this process's own /proc. It must also happen before the brokers stop, because an
    exited namespace child is reaped and leaves nothing to observe.
    """
    import os as _os

    from a7h import ns_worker

    sock = run_root.path("nsmp.sock")
    payload: dict = {"observed": False, "processes": [], "plugin_maps": []}
    if not _os.path.exists(sock):
        payload["error"] = "namespace worker socket absent; no measured namespace to observe"
    else:
        worker = ns_worker.NamespaceWorker(run_dir=run_root.path("."), port_base=0)
        worker.sock_path = str(sock)
        response = worker.request({"op": ns_worker.OP_PROCESSES}, timeout=60)
        payload["observed"] = bool(response.get("ok"))
        payload["processes"] = response.get("processes") or []
        payload["plugin_maps"] = [
            {"pid": proc["pid"], "comm": proc.get("comm"), "maps_line": line}
            for proc in payload["processes"] for line in (proc.get("plugin_maps") or [])
        ]
        assigned = _os.environ.get("A7_PLUGIN_SO")
        payload["assigned_plugin"] = assigned
        payload["loaded"] = bool(payload["plugin_maps"])
        if payload["plugin_maps"] and assigned:
            mapped = payload["plugin_maps"][0]["maps_line"].split()[-1]
            payload["mapped_path"] = mapped
            payload["mapped_matches_assigned"] = (
                _os.path.realpath(mapped) == _os.path.realpath(assigned))
    (run_root.path("loaded_adapter_observation.json")).write_text(
        json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return payload


@pytest.fixture(scope="session")
def brokers(run_root, toolchain, registry, password_file, ports, pki) -> BrokerManager:
    manager = BrokerManager(run_root, toolchain, registry, password_file, ports, pki)
    yield manager
    # Observe the loaded adapter *before* the brokers are stopped. The brokers are children of the
    # worker's namespace and they vanish (and are reaped) when they exit, so a later scan from outside
    # finds nothing and cannot distinguish "never loaded" from "already gone".
    try:
        write_loaded_adapter_observation(run_root)
    except Exception as exc:  # recorded, never hidden
        (run_root.path("loaded_adapter_observation.json")).write_text(
            json.dumps({"observed": False,
                        "error": f"{type(exc).__name__}: {exc}"}, indent=2) + "\n",
            encoding="utf-8")
    described = manager.stop_all()
    (run_root.path("brokers.json")).write_text(
        json.dumps(described, indent=2) + "\n", encoding="utf-8"
    )


@pytest.fixture(autouse=True)
def _finalise_boundaries_per_test(request, boundaries):
    """Guarantee each test's boundary journals are closed before the next test runs."""
    yield
    manager = boundaries
    described = manager.finalise_test()
    if described:
        log = getattr(request.config, "_a7_boundary_finalisation", None)
        if log is None:
            log = []
            request.config._a7_boundary_finalisation = log
        log.append({"test": request.node.nodeid, "boundaries": described})


@pytest.fixture(scope="session")
def boundaries(run_root, pylib, f01, registry) -> BoundaryManager:
    from a7h.synthetic import FIXTURE_PATH

    manager = BoundaryManager(
        run_root, pylib, f01.backend_root, FIXTURE_PATH, registry.trusted_prefix
    )
    yield manager
    described = manager.stop_all()
    (run_root.path("boundaries.json")).write_text(
        json.dumps(described, indent=2) + "\n", encoding="utf-8"
    )


@pytest.fixture(scope="session")
def taps(run_root, ports) -> TapManager:
    manager = TapManager(run_root, ports)
    yield manager
    described = manager.stop_all()
    (run_root.path("taps.json")).write_text(json.dumps(described, indent=2) + "\n", encoding="utf-8")


@pytest.fixture
def devices() -> DeviceManager:
    manager = DeviceManager()
    yield manager
    manager.close_all()


@pytest.fixture(scope="session")
def topic_of(registry):
    def _topic(node_id: str, stream: str) -> str:
        node = registry.node(node_id)
        assert node is not None, f"unknown synthetic node {node_id}"
        return registry.topic_for(node, stream)

    return _topic


# ---------------------------------------------------------------------------
# session reporting
# ---------------------------------------------------------------------------
def pytest_configure(config) -> None:
    config._a7_started = time.time()


def pytest_sessionfinish(session, exitstatus) -> None:
    root = os.environ.get("A7_RUN_ROOT")
    if not root:
        return
    summary = {
        "pytest_exitstatus": int(exitstatus),
        "finished_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "duration_s": round(time.time() - getattr(session.config, "_a7_started", time.time()), 3),
        "tests_collected": getattr(session, "testscollected", None),
        "tests_failed": getattr(session, "testsfailed", None),
    }
    Path(root, "pytest_session.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
