"""Focused finite envelope profile development controls, not authority."""
from __future__ import annotations

import json
import os
import stat
import pytest
from a7h import harness_support as hs
from a7h.infra import Broker
from a7h.supported_profile import UnsupportedProfile, validate_profile
from helpers import connect_device, node_message, sha256_hex, start_boundary


def test_supported_profile_actual_broker_and_namespace_deny(
    brokers, boundaries, devices, passwords, registry, f01, topic_of, recorder
):
    broker = Broker(brokers.toolchain, brokers.run_root, brokers._spec("envelope_verified"))
    brokers._all.append(broker)
    with recorder.control("A7-C02", family="configuration_preflight",
                          title="finite envelope preflight around actual broker startup",
                          expected="actual validated profile denies direct trusted publication while broker forwarding succeeds",
                          causal_stage="finite_profile_and_broker_acl") as ctl:
        broker.start(preflight=lambda instance, pid: validate_profile(instance, registry, pid))
        attestation = broker.profile_attestation
        assert attestation and broker.proc and broker.netns == os.readlink("/proc/self/ns/net")
        port = broker.spec.listeners[0].port
        topic = topic_of(hs.NODE_A, "telemetry")
        boundary = start_boundary(boundaries, "c02", port=port, mode="envelope", passwords=passwords,
                                  subscriptions=[{"topic": registry.trusted_prefix + topic, "qos": 1}])
        receiver_config = json.loads(boundary.config_path.read_text())
        assert stat.S_IMODE(boundary.config_path.stat().st_mode) == 0o600
        assert receiver_config["username"] == hs.BOUNDARY_PRINCIPAL
        assert receiver_config["mode"] == "envelope" and receiver_config["port"] == port
        assert receiver_config["subscriptions"] == [{"topic": registry.trusted_prefix + topic, "qos": 1}]
        assert boundary.proc and boundary.proc.poll() is None and boundary.netns == broker.netns
        with open(f"/proc/{boundary.proc.pid}/cmdline", "rb") as cmdline:
            actual_argv = cmdline.read().split(b"\0")
        assert actual_argv[-3:] == [b"--config", os.fsencode(boundary.config_path), b""]
        journal = boundary.journal()
        connect_events = [e for e in journal if e.get("record") == "connect"]
        assert connect_events and connect_events[-1]["observation"]["username"] == hs.BOUNDARY_PRINCIPAL
        assert connect_events[-1]["observation"]["connected"]
        client, connected = connect_device(devices, client_id="a7-c02-device", port=port,
                                           principal=hs.DEV_A, passwords=passwords)
        assert connected.connected
        denied = client.publish(registry.trusted_prefix + topic, b'{"synthetic":"forged"}', qos=1)
        assert denied.published and denied.reason_code == 135, denied.summary()
        raw = node_message(f01, registry.node(hs.NODE_A), stream="telemetry", sequence=540)
        sent = client.publish(topic, raw, qos=1)
        assert sent.published and sent.reason_code == 0, sent.summary()
        messages = boundary.wait_messages(1, timeout=5)
        assert len(messages) == 1 and messages[0]["raw_sha256"] == sha256_hex(raw)
        assert messages[0]["decision"]["admitted"] is True
        assert messages[0]["decision"]["trusted"]["trusted_principal"] == hs.DEV_A
        assert validate_profile(broker, registry, broker.proc.pid) == attestation
        ctl.observe(attestation=attestation, broker_pid=broker.proc.pid, namespace=broker.netns,
                    listener=broker.listener_snapshot, unauthorized_puback=denied.reason_code,
                    legitimate_principal=hs.DEV_A, legitimate_raw_sha256=sha256_hex(raw),
                    receiver_count=len(messages), receiver_pid=boundary.proc.pid,
                    receiver_username=receiver_config["username"],
                    receiver_subscription=receiver_config["subscriptions"][0],
                    broker_plugin_mapped=True)
        broker.stop()
        assert broker.exit_code == 0
        ctl.observe(broker_teardown_exit=broker.exit_code)
        ctl.note("Finite plaintext synthetic profile only. Pre/post file checks and PID/argv attribution do not prove resistance to same-UID substitution or complete authoritative enforcement.")
        ctl.finish("PASS")


def test_profile_rejects_configuration_mutations_before_launch(brokers, registry, recorder):
    broker = Broker(brokers.toolchain, brokers.run_root, brokers._spec("envelope_verified"))
    broker.write_conf()
    check = lambda: validate_profile(broker, registry, None)
    with recorder.control("A7-C03", family="configuration_preflight",
                          title="unsupported configuration refused before broker startup",
                          expected="finite profile rejects property mode, includes, anonymous auth and trusted write ACL",
                          causal_stage="finite_profile_preflight") as ctl:
        assert check()
        conf = broker.conf_path.read_bytes()
        acl = broker.spec.acl_file.read_bytes()
        rejected = []
        for label, changed in [("include", conf + b"include_dir /tmp/not-used\n"),
                               ("anonymous", conf.replace(b"allow_anonymous false", b"allow_anonymous true"))]:
            broker.conf_path.write_bytes(changed)
            with pytest.raises(ValueError):
                check()
            rejected.append(label)
            broker.conf_path.write_bytes(conf)
        broker.spec.acl_file.write_bytes(acl + b"\nuser synth-principal-dev-a\ntopic write a7/trusted/#\n")
        with pytest.raises(ValueError):
            check()
        rejected.append("trusted_namespace_write_acl")
        broker.spec.acl_file.write_bytes(acl)
        broker.spec.plugin_mode = "property"
        with pytest.raises(UnsupportedProfile):
            check()
        rejected.append("property_mode")
        broker.spec.plugin_mode = "envelope"
        assert check() and broker.proc is None
        ctl.observe(refused_before_start=rejected, broker_started=False)
        ctl.note("Property-mode refusal here applies to this optional finite development preflight only; authoritative runner remains disabled and is not yet bound to this profile.")
        ctl.finish("PASS")


def test_profile_post_start_substitution_stops_broker(brokers, registry, recorder):
    broker = Broker(brokers.toolchain, brokers.run_root, brokers._spec("envelope_verified"))
    brokers._all.append(broker)
    seen = []

    def inject_after_start(instance, pid):
        if pid is not None:
            with instance.conf_path.open("ab") as output:
                output.write(b"include_dir /tmp/not-used\n")
            seen.append("post_start_mutation")
        return validate_profile(instance, registry, pid)

    with recorder.control("A7-C04", family="configuration_preflight",
                          title="post-start configuration substitution stops the broker",
                          expected="startup preflight passes, changed configuration is refused after start and process is stopped",
                          causal_stage="finite_profile_post_start") as ctl:
        with pytest.raises(UnsupportedProfile):
            broker.start(preflight=inject_after_start)
        assert seen == ["post_start_mutation"] and broker.proc is not None
        assert broker.proc.poll() is not None, "broker must be stopped on post-start check failure"
        ctl.observe(post_start_mutation_seen=True, broker_exited=True, broker_exit=broker.proc.returncode)
        ctl.note("This is a focused broker-profile failure injection, not the mandatory enclosing authoritative producer/postcondition control.")
        ctl.finish("PASS")
