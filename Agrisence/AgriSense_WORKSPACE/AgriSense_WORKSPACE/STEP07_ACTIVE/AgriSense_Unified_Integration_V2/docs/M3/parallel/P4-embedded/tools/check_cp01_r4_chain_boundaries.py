"""Four new bounded consumer-composition probes. No broker/API/device execution."""
import base64
from datetime import datetime, timezone
import json
import sys
from pathlib import Path
import unittest

ROOT = next(p for p in Path(__file__).resolve().parents if (p / 'iot/f04_runtime.py').is_file())
sys.path.insert(0, str(ROOT))
from iot.f04_broker_verifier import BrokerVerifier, EnrollmentMapping
from iot.f04_mqtt_adapter import BrokerConfig, MqttTransport, ReceivedMessage
from iot.f04_runtime import _receipt_source_id, RuntimeRefused
from iot.f03_inbox import _verdict_for
from iot.f03_contracts import ResultEvidenceIdentity
from iot.f03_wire import build_wire_command
from iot import f01_contracts as F01

NOW = datetime(2026, 12, 13, tzinfo=timezone.utc)
class CompositionBoundaries(unittest.TestCase):
    def setUp(self):
        self.verifier = BrokerVerifier(enrollments=[EnrollmentMapping(
            tls_subject='device-one', principal_ref='p', credential_version=1,
            environment='broker', node_id='n', device_id='d')], clock=lambda: NOW)

    def forwarded(self):
        raw = b'exact-application-bytes'
        env = {'f04_authenticated': True, 'f04_publisher':'device-one',
               'f04_source_topic':'agrisense/up/n', 'f04_retain':False,
               'f04_payload_b64':base64.b64encode(raw).decode(), 'f04_payload_len':len(raw)}
        transport = MqttTransport(config=BrokerConfig(ca_cert='not-opened',
            trusted_prefix='f04/trusted/', require_trusted_forwarding=True),
            verifier=self.verifier, clock=lambda: NOW)
        msg = ReceivedMessage(topic='f04/trusted/agrisense/up/n',
            payload=json.dumps(env).encode(), qos=1, retain=False,
            properties=None, received_at_utc=NOW.isoformat())
        return transport._convert_trusted(msg, None)

    def test_default_conversion_is_telemetry_not_kind_detection(self):
        self.assertEqual(self.forwarded().delivery_kind, 'telemetry')

    def test_forwarded_provenance_not_runtime_receipt_topic(self):
        delivery = self.forwarded()
        self.assertEqual(delivery.principal_context.provenance['source_topic'], 'agrisense/up/n')
        with self.assertRaises(RuntimeRefused): _receipt_source_id(delivery)

    def test_wire_quality_ok_does_not_become_internal_qualified(self):
        result = ResultEvidenceIdentity(command_id='c', command_sha256='a'*64,
            outcome='completed', observed_at_utc='2026-12-13T00:00:00Z',
            evidence_source='probe', evidence_quality='ok', reported_state='stopped',
            provenance='synthetic', synthetic=True)
        self.assertEqual(_verdict_for(result), 'REPORTED_UNKNOWN')

    def test_canonical_content_is_not_a_wire_wrapper(self):
        import rfc8785
        frame = build_wire_command(command_id='c', operation_id='o', operation_version=1,
            resource_type='pump', resource_key='v1:["farm","plot"]', intent='pump_run',
            parameters={'authorized_runtime_s':1}, expires_at_utc='2026-12-13T00:01:00Z',
            node_id='n', boot_id='b', session_id='s', mode='simulation', environment='broker',
            sequence=1, event_id='e', binding_revision=1, sent_at_utc='2026-12-13T00:00:00Z')
        F01.validate_message(rfc8785.dumps(frame), expected_deployment=F01.Deployment('simulation','broker'), expected_protocol_version=F01.PROTOCOL_VERSION_V3)
        with self.assertRaises(F01.ContractRejected):
            F01.validate_message(rfc8785.dumps(frame['content']), expected_deployment=F01.Deployment('simulation','broker'), expected_protocol_version=F01.PROTOCOL_VERSION_V3)

if __name__ == '__main__': unittest.main(verbosity=2)
