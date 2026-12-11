"""R1 mandatory synthetic TLS-envelope profile, not global authority."""
from __future__ import annotations

import base64
import json
import os
import socket
import subprocess
import sys
from pathlib import Path
import pytest
from a7h import harness_support as hs
from a7h.infra import Broker, EnvironmentBlocked
from a7h.supported_profile import UnsupportedProfile
from a7h.supported_receiver import start_supported_receiver, verify_supported_receiver, validate_receiver_argv
from helpers import connect_device, node_message, sha256_hex


def _broker(manager, registry):
    return Broker(manager.toolchain, manager.run_root,
                  manager._spec("envelope_supported_tls"), supported_registry=registry)


def test_selected_tls_envelope_and_denials(brokers, boundaries, devices, passwords, pki,
                                           f01, registry, topic_of, recorder):
    broker = _broker(brokers, registry)
    brokers._all.append(broker)
    with recorder.control("A7-R1-01", family="supported_configuration",
                          title="mandatory supported TLS envelope delivery",
                          expected="validated TLS profile delivers original bytes and denies trusted-namespace forgery",
                          causal_stage="supported_tls_envelope") as ctl:
        broker.start()  # Mandatory built-in validator; no external callback.
        assert broker.profile_attestation and broker.verify_supported_live() == broker.profile_attestation
        boundary = start_supported_receiver(boundaries, broker, passwords, name="r1-positive")
        receiver = verify_supported_receiver(broker, boundary)
        port = broker.spec.listeners[0].port
        device, connection = connect_device(devices, client_id="a7-r1-tls-device", port=port,
                                             principal=hs.DEV_A, passwords=passwords,
                                             tls={"cafile": str(pki["ca_crt"])})
        assert connection.connected and connection.tls["check_hostname"]
        assert connection.tls["verify_mode"] == "CERT_REQUIRED"
        topic = topic_of(hs.NODE_A, "telemetry")
        denied = device.publish(registry.trusted_prefix + topic, b'{"forged":true}', qos=1)
        assert denied.published and denied.reason_code == 135, denied.summary()
        raw = node_message(f01, registry.node(hs.NODE_A), stream="telemetry", sequence=550)
        sent = device.publish(topic, raw, qos=1)
        assert sent.published and sent.reason_code == 0, sent.summary()
        messages = boundary.wait_messages(1, timeout=5)
        assert len(messages) == 1 and base64.b64decode(messages[0]["raw_b64"], validate=True) == raw
        assert messages[0]["decision"]["admitted"]
        assert messages[0]["decision"]["trusted"]["trusted_principal"] == hs.DEV_A
        _, plaintext = connect_device(devices, client_id="a7-r1-plaintext", port=port,
                                      principal=hs.DEV_A, passwords=passwords, timeout=3)
        assert not plaintext.connected
        _, wrong_ca = connect_device(devices, client_id="a7-r1-wrong-ca", port=port,
                                     principal=hs.DEV_A, passwords=passwords,
                                     tls={"cafile": str(pki["untrusted_ca_crt"])}, timeout=3)
        assert not wrong_ca.connected and wrong_ca.exception_type == "SSLCertVerificationError"
        verify_supported_receiver(broker, boundary)
        ctl.observe(broker=broker.profile_attestation, broker_pid=broker.proc.pid,
                    broker_netns=broker.netns, listeners=broker.listener_snapshot,
                    receiver=receiver, publisher_tls=connection.tls,
                    trusted_publish_reason=denied.reason_code, raw_sha256=sha256_hex(raw),
                    plaintext_connected=plaintext.connected, wrong_ca_exception=wrong_ca.exception_type)
        boundary.stop()
        broker.stop()
        assert broker.exit_code == 0 and boundary.exit_code == 0
        ctl.observe(broker_exit=broker.exit_code, receiver_exit=boundary.exit_code)
        ctl.note("Synthetic TLS server authentication plus password-authenticated principal; not an independent envelope MAC or production mTLS result.")
        ctl.finish("PASS")


def test_selected_prelaunch_refusal(brokers, pki, registry, recorder):
    with recorder.control("A7-R1-02", family="supported_configuration",
                          title="mandatory validation rejects unsupported profiles before dispatch",
                          expected="missing validator, bypass callback, property, TLS substitution and include each refuse broker launch",
                          causal_stage="supported_prelaunch") as ctl:
        rejected = []
        spec = brokers._spec("envelope_supported_tls")
        broker = Broker(brokers.toolchain, brokers.run_root, spec)
        with pytest.raises(EnvironmentBlocked):
            broker.start()
        assert broker.proc is None
        rejected.append("missing_registry")
        broker = _broker(brokers, registry)
        with pytest.raises(EnvironmentBlocked):
            broker.start(preflight=lambda *_: {})
        assert broker.proc is None
        rejected.append("bypass_callback")
        broker = _broker(brokers, registry)
        broker.spec.plugin_mode = "property"
        with pytest.raises(UnsupportedProfile):
            broker.start()
        assert broker.proc is None
        rejected.append("property_mode")
        broker = _broker(brokers, registry)
        broker.spec.listeners[0].cafile = pki["untrusted_ca_crt"]
        with pytest.raises(UnsupportedProfile):
            broker.start()
        assert broker.proc is None
        rejected.append("substituted_tls_ca")
        broker = _broker(brokers, registry)
        broker.spec.extra_conf = ("include_dir /tmp/not-used",)
        with pytest.raises(UnsupportedProfile):
            broker.start()
        assert broker.proc is None
        rejected.append("include_directive")
        ctl.observe(rejected_before_dispatch=rejected, selected_broker_dispatches=0)
        ctl.finish("PASS")


def test_selected_lifecycle_failure_stops_broker(brokers, registry, recorder):
    broker = _broker(brokers, registry)
    brokers._all.append(broker)
    with recorder.control("A7-R1-03", family="supported_configuration",
                          title="post-start ACL mutation fails selected lifecycle",
                          expected="valid start then changed ACL is rejected and broker is stopped",
                          causal_stage="supported_post_start") as ctl:
        broker.start()
        assert broker.verify_supported_live()
        with broker.spec.acl_file.open("ab") as out:
            out.write(b"\nuser synth-principal-dev-a\ntopic write a7/trusted/#\n")
        with pytest.raises(ValueError):
            broker.verify_supported_live()
        assert broker.proc is not None and broker.proc.poll() is not None
        ctl.observe(changed_acl_refused=True, broker_stopped=True, broker_exit=broker.proc.returncode)
        ctl.note("An explicit lifecycle checkpoint, not a continuous monitor or the R3 enclosing producer/postcondition gate.")
        ctl.finish("PASS")


def test_selected_receiver_mutation_stops_processes(brokers, boundaries, passwords, registry, recorder):
    broker = _broker(brokers, registry)
    brokers._all.append(broker)
    with recorder.control("A7-R1-04", family="supported_configuration",
                          title="receiver trust substitution fails selected lifecycle",
                          expected="valid selected receiver then changed trust configuration stops receiver and broker",
                          causal_stage="supported_receiver_post_start") as ctl:
        broker.start()
        boundary = start_supported_receiver(boundaries, broker, passwords, name="r1-trust-change")
        config = json.loads(boundary.config_path.read_text())
        config["tls"]["cafile"] = str(broker.root.base / "pki" / "untrusted-ca.crt")
        boundary.config_path.write_text(json.dumps(config))
        with pytest.raises(UnsupportedProfile):
            verify_supported_receiver(broker, boundary)
        assert broker.proc.poll() is not None and boundary.proc.poll() is not None
        ctl.observe(receiver_trust_substitution_refused=True, broker_stopped=True, receiver_stopped=True)
        ctl.finish("PASS")


def test_selected_receiver_unlisted_field_change_is_refused(brokers, boundaries, passwords, registry, recorder):
    broker = _broker(brokers, registry)
    brokers._all.append(broker)
    with recorder.control("A7-R1-05", family="supported_configuration",
                          title="receiver unlisted configuration change fails closed",
                          expected="mutation of an assigned non-TLS field stops both processes",
                          causal_stage="supported_receiver_post_start") as ctl:
        broker.start()
        boundary = start_supported_receiver(boundaries, broker, passwords, name="r1-extra-field")
        config = json.loads(boundary.config_path.read_text())
        config["clean_start"] = False
        boundary.config_path.write_text(json.dumps(config))
        with pytest.raises(UnsupportedProfile):
            verify_supported_receiver(broker, boundary)
        assert broker.proc.poll() is not None and boundary.proc.poll() is not None
        ctl.observe(assigned_clean_start_mutation_refused=True, broker_stopped=True, receiver_stopped=True)
        ctl.finish("PASS")


def test_selected_receiver_reuse_is_refused_before_dispatch(brokers, boundaries, passwords, registry, recorder):
    broker = _broker(brokers, registry)
    brokers._all.append(broker)
    with recorder.control("A7-R1-06", family="supported_configuration",
                          title="receiver assignment reuse is refused",
                          expected="a prior receiver directory cannot be reused or mistaken for a new ready process",
                          causal_stage="supported_receiver_assignment") as ctl:
        broker.start()
        boundary = start_supported_receiver(boundaries, broker, passwords, name="r1-unique")
        assert boundary.proc and boundary.proc.poll() is None
        boundary.stop()
        previous_count = len(boundaries._all)
        with pytest.raises(UnsupportedProfile):
            start_supported_receiver(boundaries, broker, passwords, name="r1-unique")
        assert len(boundaries._all) == previous_count, "no replacement receiver was dispatched"
        assert broker.proc and broker.proc.poll() is not None
        ctl.observe(reused_assignment_refused=True, additional_receivers_dispatched=0, broker_stopped=True)
        ctl.finish("PASS")


def test_selected_unexpected_owned_listener_observation_stops_broker(brokers, registry, recorder, monkeypatch):
    broker = _broker(brokers, registry)
    brokers._all.append(broker)
    with recorder.control("A7-R1-07", family="supported_configuration",
                          title="unexpected owned listener observation fails selected lifecycle",
                          expected="an additional reported owned listener triggers broker shutdown",
                          causal_stage="supported_listener_post_start") as ctl:
        broker.start()
        actual = broker.listener_report(include_all_owned=True)
        assert len(actual) == 1 and actual[0]["owned_by_this_broker"]
        injected = {"port": broker.spec.listeners[0].port + 1, "address": "127.0.0.1",
                    "inode": "synthetic-injection", "owned_by_this_broker": True, "family": "ipv4"}
        monkeypatch.setattr(broker, "listener_report", lambda **kwargs: actual + [injected])
        with pytest.raises(EnvironmentBlocked):
            broker.verify_supported_live()
        assert broker.proc and broker.proc.poll() is not None
        ctl.observe(additional_listener_observation_injected=True, broker_stopped=True)
        ctl.note("The unexpected listener entry is injected; the live broker was not made to open an extra listener.")
        ctl.finish("PASS")


def test_receiver_argv_requires_exact_module(recorder):
    with recorder.control("A7-R1-08", family="supported_configuration",
                          title="receiver module and arguments are exact",
                          expected="wrong module or extra argument is rejected despite a matching config suffix",
                          causal_stage="receiver_process_identity") as ctl:
        path = Path("/tmp/a7cp01-synthetic-config")
        good = [os.fsencode(sys.executable), b"-m", b"a7h.boundary", b"--config", os.fsencode(path), b""]
        validate_receiver_argv(good, path)
        bad_module = good.copy()
        bad_module[2] = b"a7h.unrelated"
        for value in (bad_module, good[:-1] + [b"--extra", b""]):
            with pytest.raises(UnsupportedProfile):
                validate_receiver_argv(value, path)
        ctl.observe(exact_vector_accepted=True, changed_module_refused=True, extra_argument_refused=True)
        ctl.note("Synthetic argv mutations exercise the same check applied to the actual receiver process.")
        ctl.finish("PASS")


def test_selected_lifecycle_failure_has_nonzero_bounded_exit(brokers, recorder):
    spec = brokers._spec("envelope_supported_tls")
    port = spec.listeners[0].port
    script = r"""
import sys
from pathlib import Path
from a7h.infra import Broker, BrokerSpec, ListenerSpec, RunRoot, Toolchain
from a7h.f01reuse import F01Authorities
from a7h.synthetic import load_registry
root = RunRoot.from_env()
toolchain = Toolchain.from_env()
f01 = F01Authorities()
registry = load_registry(f01.directions)
pki = root.base / 'pki'
spec = BrokerSpec(name='envelope_supported_tls',
    listeners=(ListenerSpec(port=int(sys.argv[1]), kind='tls', cert=pki/'server.crt',
                            key=pki/'server.key', cafile=pki/'ca.crt'),),
    password_file=Path(sys.argv[2]), acl_file=Path(sys.argv[3]), plugin_mode='envelope',
    source_patterns=('a7/v1/+/+/+',), trusted_prefix='a7/trusted/')
broker = Broker(toolchain, root, spec, supported_registry=registry)
try:
    broker.start()
    print('BROKER_STARTED', flush=True)
    with spec.acl_file.open('ab') as output:
        output.write(b'\nuser synth-principal-dev-a\ntopic write a7/trusted/#\n')
    try:
        broker.verify_supported_live()
    except ValueError as error:
        print('REJECTED_AFTER_START=' + type(error).__name__, flush=True)
        if broker.proc is None or broker.proc.poll() is None:
            raise SystemExit(75)
        raise SystemExit(73)
    raise SystemExit(0)
finally:
    broker.stop()
"""
    with recorder.control("A7-R1-09", family="supported_configuration",
                          title="selected bounded execution exits unsuccessfully on lifecycle violation",
                          expected="real selected broker starts, ACL mutation is rejected, broker stops, and child exits nonzero",
                          causal_stage="supported_bounded_lifecycle") as ctl:
        result = subprocess.run([sys.executable, "-c", script, str(port), str(spec.password_file),
                                 str(spec.acl_file)], capture_output=True, text=True, timeout=30)
        assert result.returncode == 73, (result.returncode, result.stdout, result.stderr[-600:])
        assert "BROKER_STARTED" in result.stdout and "REJECTED_AFTER_START=UnsafeACL" in result.stdout
        sock = socket.socket()
        try:
            sock.settimeout(1)
            connect_rc = sock.connect_ex(("127.0.0.1", port))
        finally:
            sock.close()
        assert connect_rc != 0, "selected broker listener survived failure"
        ctl.observe(selected_child_exit=result.returncode, actual_broker_started=True,
                    lifecycle_rejection="UnsafeACL", listener_connect_ex=connect_rc)
        ctl.note("This is an R1 selected broker lifecycle failure, not R3's enclosing authoritative producer/postcondition gate.")
        ctl.finish("PASS")
