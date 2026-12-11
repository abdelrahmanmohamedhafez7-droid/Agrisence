"""Bounded selected-lifecycle worker for the G01 control; synthetic only.

The worker owns every disposable process it starts. It records observations
before asserting, keeps credentials off argv, and always tears down.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys

from a7h import harness_support as hs
from a7h.f01reuse import F01Authorities
from a7h.infra import Broker, RunRoot, Toolchain
from a7h.supported_profile import UnsupportedProfile
from a7h.supported_receiver import start_supported_receiver, verify_supported_receiver
from a7h.synthetic import FIXTURE_PATH, load_registry
from conftest import BoundaryManager, BrokerManager, DeviceManager
from helpers import connect_device, node_message

REPLACEMENT = Path("/usr/bin/sleep")


def identity(proc, executable=None):
    path = Path("/proc") / str(proc.pid)
    return {"pid": proc.pid, "alive": proc.poll() is None, "executable": executable,
            "exe": os.readlink(path / "exe"),
            "argv": [os.fsdecode(x) for x in (path / "cmdline").read_bytes().split(b"\0") if x],
            "netns": os.readlink(path / "ns/net")}


def main(mode):
    if mode not in ("positive", "negative"):
        raise SystemExit(64)
    assignment = json.load(sys.stdin)  # generated synthetic passwords never appear in argv
    root = RunRoot.from_env()
    tc = Toolchain.from_env()
    f01 = F01Authorities()
    registry = load_registry(f01.directions)
    pki = {k: Path(v) for k, v in assignment["pki"].items()}
    passwords = assignment["passwords"]
    ports = hs.PortAllocator(assignment["port"])
    managers = BrokerManager(root, tc, registry, Path(assignment["password_file"]), ports, pki)
    boundaries = BoundaryManager(root, Path(os.environ["A7_PYLIB"]), f01.backend_root,
                                 FIXTURE_PATH, registry.trusted_prefix)
    devices = DeviceManager()
    broker = Broker(tc, root, managers._spec("envelope_supported_tls"), supported_registry=registry)
    boundary = original = replacement = None
    record = {"mode": mode, "replacement": None, "replacement_exit": None,
              "executor_pid": os.getpid(),
              "executor_netns": os.readlink("/proc/self/ns/net"),
              "validator": "a7h.supported_receiver.verify_supported_receiver",
              "host_netns_exported": os.environ.get("A7_HOST_NETNS")}
    try:
        broker.start()
        boundary = start_supported_receiver(boundaries, broker, passwords, name="r1-g01-" + mode)
        original = boundary.proc
        record.update(initial_validation=verify_supported_receiver(broker, boundary),
                      broker=identity(broker.proc, str(tc.mosquitto)),
                      receiver=identity(original, sys.executable),
                      listeners=broker.listener_snapshot)
        assert original.poll() is None
        device, connection = connect_device(devices, client_id="a7-g01-" + mode,
                                            port=broker.spec.listeners[0].port,
                                            principal=hs.DEV_A, passwords=passwords,
                                            tls={"cafile": str(pki["ca_crt"])})
        assert connection.connected and connection.tls["verify_mode"] == "CERT_REQUIRED"
        assert connection.tls["check_hostname"] is True
        node = registry.node(hs.NODE_A)
        raw = node_message(f01, node, stream="telemetry", sequence=611)
        sent = device.publish(registry.topic_for(node, "telemetry"), raw, qos=1)
        assert sent.published and sent.reason_code == 0, sent.summary()
        messages = boundary.wait_messages(1, timeout=5)
        assert len(messages) == 1 and base64.b64decode(messages[0]["raw_b64"], validate=True) == raw
        assert messages[0]["decision"]["admitted"]
        assert messages[0]["decision"]["trusted"]["trusted_principal"] == hs.DEV_A
        record.update(delivery_exact=True, delivery_raw_sha256=hashlib.sha256(raw).hexdigest(),
                      publisher_tls=connection.tls, delivery_principal=hs.DEV_A)
        if mode == "positive":
            record["final_validation"] = verify_supported_receiver(broker, boundary)
            return
        assert boundary.stop() == 0
        assert original.poll() == 0
        record["original_receiver_exit"] = original.returncode
        record["original_reaped"] = True
        replacement = subprocess.Popen([str(REPLACEMENT), "60"], stdin=subprocess.DEVNULL,
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        observed = identity(replacement, str(REPLACEMENT))
        assert observed["alive"] and replacement.poll() is None
        assert observed["netns"] == broker.netns
        assert observed["exe"] != original_exe(sys.executable)
        record.update(replacement=observed, replacement_same_namespace=True,
                      replacement_executable_differs=True,
                      broker_netns=broker.netns, receiver_netns_initial=record["receiver"]["netns"])
        boundary.proc = replacement  # real owned handle; /proc is never fabricated
        assert replacement.poll() is None
        at_call = identity(replacement, str(REPLACEMENT))  # re-read at the validator call
        record["replacement_alive_at_validator_call"] = at_call["alive"]
        record["replacement_at_validator_call"] = at_call
        assert at_call["alive"] and at_call["netns"] == broker.netns
        assert at_call["exe"] == os.path.realpath(REPLACEMENT)
        try:
            verify_supported_receiver(broker, boundary)
        except UnsupportedProfile as exc:
            record["rejection_type"] = type(exc).__name__
            record["rejection_message"] = str(exc)
            if str(exc) != "receiver process identity or namespace mismatch":
                raise AssertionError("unexpected selected validator rejection") from exc
            raise  # the real identity refusal makes the bounded child unsuccessful
        raise AssertionError("selected validator unexpectedly accepted the replacement")
    finally:
        devices.close_all()
        if boundary is not None and boundary.proc is not replacement:
            boundary.stop()
        for label, proc in (("original", original), ("replacement", replacement)):
            if proc is not None and proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)
            record[label + "_exit"] = None if proc is None else proc.poll()
        broker.stop()
        record["broker_exit"] = None if broker.proc is None else broker.proc.poll()
        with socket.socket() as sock:
            sock.settimeout(1)
            record["listener_connect_ex_after"] = sock.connect_ex(
                ("127.0.0.1", broker.spec.listeners[0].port))
        root.path("g01-" + mode + ".json").write_text(json.dumps(record, indent=2) + "\n")


def original_exe(path):
    return os.path.realpath(path)


if __name__ == "__main__":
    main(sys.argv[1])
