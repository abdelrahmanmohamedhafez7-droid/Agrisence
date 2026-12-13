#!/usr/bin/env python3
"""Build source-pinned CP01 R2 census records. No production imports or mutation.

This builds evidence of the reviewed subset, not a full-census acceptance token.
Run from the repository root. Manifest/status finalization is intentionally separate.
"""
import ast
import json
import subprocess
from pathlib import Path

BASE = 'ad0ee98dfd76346f7e0e341b0558d8a023cf08d3'
A4 = '40ed0c3f1f4e78f7914dbf7fd4ad4ca44febe2d9'
PUBLISHED = 'cdcf79f4e85a6e7c777627f98237e9f67e5d0218'
ROOT = Path('Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2')
DELIVERY = ROOT / 'docs/M3/parallel/P4-embedded'
E = DELIVERY / 'evidence'


def git(*args):
    return subprocess.check_output(['git', *args]).decode().strip()


def source(path, commit=BASE, symbols=None, lines=None):
    p = str(ROOT / path)
    value = {'path': p, 'commit_sha': commit, 'blob_sha': git('rev-parse', commit + ':' + p)}
    if symbols:
        value['symbols'] = symbols
    if lines:
        value['lines'] = lines
    return value


def write(name, obj):
    (E / name).write_text(json.dumps(obj, indent=2, ensure_ascii=False) + '\n')


# Record a finding only where the implementation or selected document range was read.
findings = []


def finding(id_, path, symbols, lines, behavior, consumer, tests, limitation):
    findings.append({'id': id_, 'source': source(path, symbols=symbols, lines=lines),
                     'behavior': behavior, 'consumer': consumer, 'test_or_evidence': tests,
                     'limitation': limitation})


finding('F01-envelope', 'iot/f01_contracts.py', ['parse_strict_json', 'validate_message'], [1, 181, 560, 618],
        'Raw UTF-8 JSON <=65536 bytes; duplicate keys, invalid Unicode, nonfinite/unsafe numbers refused. Explicit trusted expected deployment and version; default is v1, no negotiation. Wrapper has session_id/content/sha256; SHA-256 is over RFC8785(content), excluding session_id.',
        'F02 ingress selects v3; F03 connected wire selects v3.',
        ['tests/test_f01_d1_contracts.py', 'tests/test_f01_e2r1_contracts.py'],
        'Structural integrity does not authenticate identity, establish freshness, replay state, permission or physical truth.')
finding('F01-kinds', 'iot/f01_contracts.py', ['_extended_body', '_body_v2', '_body_v3', 'validate_message'], [324, 618],
        'Nine kinds exist in all three structural versions, including capture_request/capture_status/image_upload/image_receipt. v3 adds standalone operation_evidence. v2 adds bounded command parameters, explicit resource scope and richer completed-result evidence; v3 separates pump state result from operation delivery candidate.',
        'F04 does not admit every structurally defined upstream kind.',
        ['tests/test_f01_d2_contracts.py', 'tests/test_f01_e2a_contracts.py', 'tests/test_f01_e2r1_contracts.py'],
        'Image wire kinds carry metadata only, not JPEG bytes or a working HTTPS endpoint.')
finding('F01-correlation', 'iot/f01_contracts.py', ['_matching_target', 'correlate_command_claims', 'correlate_operation_evidence_with_run', 'correlate_capture_claims', 'correlate_image_claims'], [620, 671],
        'Checks protocol, deployment, node, boot and binding revision; command id and content digest; result resource and v3 result_kind; capture id; image metadata. Operation candidate matches run operation/resource but deliberately does not require equal lifecycle snapshot version.',
        'F03 connected receipt boundary adds durable expected authority and current device checks.',
        ['tests/test_f01_e2r1_contracts.py::test_operation_does_not_need_invented_stop_command'],
        'F01 target correlation alone is not current session authority or durable receipt.')
finding('F02-sessions', 'iot/f02_sessions.py', ['validate_replay', 'Sessions.start_boot', 'Sessions.reconnect', 'Sessions.authorize_session'], [1, 218],
        'Trusted in-process SyntheticPrincipal, not device credentials. Boot/cursor manifest contains exactly telemetry and heartbeat. Cursor must equal maximum accepted sequence. New boot requires administrator authorization, rejects reused boot identity and supersedes prior session/boot; reconnect keeps same boot and cursors but creates a new session.',
        'F02 managed ingress rechecks mutable authority in its own transaction.',
        ['iot/f02_ingest.py::_load_authority'],
        'Lifecycle source reviewed; corresponding full session regression was not executed in R2.')
finding('F02-binding', 'iot/f02_registry.py', ['ChannelBinding', '_inventory_ref', '_scope_key', '_register_binding', '_invalidate_sessions'], [176, 312],
        'Server-owned channel metadata includes measurement type, native/canonical units, method and paired profile id/version. Inventory HW references are fingerprint-checked; synthetic-* references are separate. Resources use scoped pump/window keys; windows require a/b. Camera cannot bind main channels/resources; main cannot receive camera_capture. Binding change invalidates active session.',
        'F02 _channel_scope and _heartbeat_scope.',
        ['iot/f02_ingest.py::_channel_scope'],
        'Grant existence does not implement a capture lifecycle. No verified physical pin or source mapping follows from a binding.')
finding('F02-replay', 'iot/f02_ingest.py', ['INGRESS_KINDS', '_consume', '_duplicate_or_conflict', '_event_id_elsewhere', '_persist_event'], [1, 115, 478, 853],
        'Only exact bytes carrier; explicit v3 telemetry/heartbeat. Authorization before duplicate disclosure; one BEGIN IMMEDIATE transaction. Same replay key + event id + content digest returns original receipt without refreshing time. Reused event id anywhere else under same environment/node is conflict, including another boot. First sequence may be nonzero with recorded gap from zero; higher gaps accepted atomically. Event, observations/heartbeat, gap, audit and cursor commit before durable receipt.',
        'Gateway.ingest -> managed ingress executor.',
        ['docs/M3/central_integration/evidence/f02-b4/cp01-isolated-ingress/'],
        'Exact original bytes are persisted; duplicate equality is canonical content identity, not comparison of raw serialization. DurableReceipt has no approved response-wire encoding. No power-loss guarantee established by these host checks.')
finding('F02-normalization', 'iot/f02_ingest.py', ['PROFILE_AUTHORITY_PINS', '_channel_scope', '_normalization'], [282, 477],
        'Every telemetry channel needs current enabled binding and active grant; mixed-plot frame refused whole. Profile identity comes from registry, not payload. Pinned profile history must resolve active compatible measurement type/input unit. Only exact_units identity with matching declared/input/output units writes normalized value; other transforms remain raw_only or unsupported. Profile authority internal failure propagates.',
        'iot_observation persisted raw and normalized columns.',
        ['iot/f02_ingest.py::_persist_event'],
        'Scientific reference conversion support does not imply automatic generic numeric ingress conversion or physical/model eligibility.')
finding('F03-intents', 'iot/f03_contracts.py', ['INTENTS', 'RECEIPT_KINDS', '_require_parameters'], [60, 100, 622, 673],
        'F03 intents are pump_run, pump_stop, window_state; receipts ack/result only. Pump runtime positive, window desired_state open/closed. Stop correlation may include stop_operation_id/version and original run command/event identities; these are F03 ledger fields, not new F01 fields.',
        'f03_wire maps to pump/run, pump/stop, window/set_state.',
        ['iot/f03_wire.py', 'iot/f03_connected.py'],
        'No camera intent or generic indicator intent. Full durable stop serialization/consumption audit still required.')
finding('F03-wire-authority', 'iot/f03_connected.py', ['build_connected_command', 'expected_authority', 'verify_receipt_against_authority'], [1, 180],
        'Wire frame built from durable command; expected receipt digest comes from issued wire_sha256, not local F03 submission digest. An unbound command has no admissible receipt. Current trusted device identity adds checks beyond self-consistent sender claims.',
        'Gateway.admit_receipt.', ['iot/f03_wire.py::WireBinding'],
        'Only selected connected receipt implementation read; full receipt reconciliation/effect transaction review remains open.')
finding('F03-outbox', 'iot/f03_outbox.py', ['claim_next', 'SimulationDispatchAdapter', 'DispatchInterrupted'], [1, 150],
        'Conditional PENDING->CLAIMED update in transaction excludes competing claims; attempt and owner are durable. SENT means handed to transport, not execution. Interruption after send may leave CLAIMED/possibly sent; never infer exactly-once physical effects.',
        'Gateway dispatch and ContinuousRuntime drain.', ['iot/f03_outbox.py::dispatch'],
        'Full dispatch/retry/reservation source review remains open; module introduction describes historical CP02 simulation scope, not all later capabilities.')
finding('F04-transport', 'iot/f04_transport.py', ['DELIVERY_KINDS', 'INBOUND_DELIVERY_KINDS', 'TransportDelivery', 'AuthenticatedPrincipalContext'], [1, 210],
        'Delivery kinds telemetry/heartbeat/ack/result/command; inbound excludes command and all capture/image/operation_evidence kinds. Trusted principal_context is separate from payload, observed topic, client id and properties.',
        'Gateway and ContinuousRuntime.', ['tests/test_f04_transport.py'],
        '58 combined transport/verifier unit tests pass in R2, not broker integration qualification.')
finding('F04-publisher', 'iot/f04_mqtt_adapter.py', ['_read_trusted_envelope', '_convert_trusted', 'dispatch'], [498, 717],
        'Trusted forwarding requires broker namespace, authenticated mapped publisher, prefix+source correspondence, strict base64 and length checks. Verifier binds exact payload/source topic; subscriber TLS identity is not publisher. Outbound QoS1 retain=false; PUBACK timeout indeterminate. MQTT3.1.1 refuses an expiry-bearing frame.',
        'BrokerVerifier and Gateway ingress/receipts.', ['docs/M3/central_integration/evidence/f04/cp02-r2-trusted-publisher/01_TRUSTED_PUBLISHER_MECHANISM.md'],
        'Loopback feasibility adapter, not approved deployment settings. Non-required legacy path exists and must not be mistaken for integrated trusted forwarding. Complete adapter/config audit pending.')
finding('F04-broker', 'scripts/f04_broker/f04_identity_forward.c', ['f04_cb_message', 'mosquitto_client_username'], [1, 70],
        'CP02-owned adapter reads broker publishing connection username; client id labelled caller-selected; forwards exact application bytes in base64. A7 primitive referenced read-only, not A7 authority imported.',
        'f04_mqtt_adapter trusted envelope.', ['scripts/f04_broker/broker_harness.py'],
        'Only header/mechanism and harness ACL ranges reviewed; full C allocation/property handling audit remains open. No plugin build or A7 campaign executed.')
finding('F04-camera-gap', 'iot/f04_camera_node.py', ['CAPTURE_ADMISSION_BLOCKER', 'CameraNodeSimulator'], [1, 276],
        'Camera has independent node/boot/session/sequences. F01 capture_status builds/validates but no accepted connected durable admission owner; no F02 capture path/F03 capture intent. Synthetic bytes deliberately not JPEG, not stored, no diagnosis. Minimal amendment is G03 work.',
        'G03 dependency, not a P4 production amendment.', ['tests/test_f04_camera_node.py', 'docs/M3/central_integration/evidence/f04/cp03-continuous-device-lifecycle/10_G7_PUMP_AND_WINDOWS.md'],
        'Round-trip fallback checks kind and capture id only after standalone F01 validation, not the full public correlate_capture_claims target tuple. It must not become production authorization.')
finding('F04-runtime-routing', 'iot/f04_runtime.py', ['_INGEST_KINDS', '_RECEIPT_KINDS', '_route_delivery', '_receipt_source_id'], [1, 110, 456, 511],
        'Routes telemetry/heartbeat to Gateway.ingest and ack/result to Gateway.admit_receipt; other kinds refused. Receipt origin derives from server-recorded forwarding provenance and verified principal, not topic suffix. Gateway exception is a runtime failure, not a normal refusal.',
        'ContinuousRuntime.', ['tests/test_f04_continuous_runtime.py'],
        'Comment near _route_delivery mentioning capture_status camera path contradicts executable kind sets; executable sets and CAPTURE_ADMISSION_BLOCKER control. No complete runtime supervisor audit or rerun yet.')
finding('Plan-G03-G04', 'docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md', ['sections 5, 6.7, 7.2, 8, 11, 12'], [195, 240, 290, 344, 353, 377, 440, 471],
        'G03 owns authenticated capture scheduling, protected actual JPEG storage/hash/durable receipt and independent inference jobs. G04 owns incidents, dedup, ack vs resolution, notification outbox and LED/buzzer intents. Yellow nonblocking 2s means durable upload receipt, never inference accuracy. Red fault/unsafe, green required healthy/fresh, buzzer critical/mute not resolution.',
        'Future embedded integration and G03/G04 services.', ['iot/f04_camera_node.py::CAPTURE_ADMISSION_BLOCKER'],
        'Plan obligations are not implemented connected command kinds. Full plan sections 4.2, 9 and historical M3-A–F review remain open; no package or production acceptance.')
write('CP01_R2_SEMANTIC_FINDINGS.json', {'subject_sha': BASE, 'status': 'PARTIAL_SEMANTIC_REVIEW', 'findings': findings})

# Carry source-index provenance forward, without promoting an indexed file into fully reviewed.
index = json.loads((E / 'CP01_SOURCE_INVENTORY.json').read_text())
index['status'] = 'PARTIAL_SEMANTIC_REVIEW_WITH_EXPLICIT_RANGE_COVERAGE'
for item in index['sources']:
    matches = [f for f in findings if f['source']['path'] == item['path']]
    if matches:
        item['inspection'] = 'SELECTED_IMPLEMENTATION_RANGES_REVIEWED_NOT_COMPLETE_FILE_SIGNOFF'
        item['findings'] = [f['id'] for f in matches]
        item['reviewed_source_references'] = [f['source'] for f in matches]
    item['remaining'] = 'Complete file/test/evidence-chain review before CP01 acceptance.'
existing = {s['path'] for s in index['sources']}
for f in findings:
    if f['source']['path'] not in existing:
        index['sources'].append(dict(f['source'], inspection='SELECTED_RANGES_REVIEWED', findings=[f['id']]))
        existing.add(f['source']['path'])
write('CP01_SOURCE_INVENTORY.json', index)

# Field-level F01 contract census. F04 transport support is independently recorded.
common = {
    'wrapper_required': {'session_id': 'identifier', 'content': 'object', 'sha256': '64 lowercase hex SHA-256 of RFC8785(content)'},
    'content_required': {'protocol_version': 'exact trusted expected version', 'mode': 'simulation|physical; must match expected deployment', 'environment': 'identifier; matches expected deployment', 'node_id': 'identifier', 'boot_id': 'identifier', 'direction': 'up|down as kind map', 'stream': 'must equal kind', 'sequence': 'integer 0..2^53-1, not bool', 'event_id': 'identifier', 'kind': 'closed version-specific map', 'binding_revision': 'integer 0..2^53-1, not bool', 'sent_at': 'explicit offset UTC-representable RFC3339; no -00:00', 'body': 'kind-specific strict object'},
    'bounds': {'identifier': '[A-Za-z0-9][A-Za-z0-9._~-]{0,127}', 'json_document_bytes_max': 65536, 'safe_integer_max': 9007199254740991, 'measurement_unit_max_chars': 40, 'source_provenance_max_chars': 128},
    'unknown_fields': 'Rejected in wrapper/content and each body/nested object.',
    'digest': 'Session excluded; content canonicalized by rfc8785. SHA-256 is integrity, not MAC/signature or authorization.',
    'time': 'F01 parses timestamps only; no live clock/expiry policy. Consumers enforce current authority and expiry.',
    'resource_keys': {'pump': 'v1:[farm,plot]', 'window': 'vent_v1:[farm,plot,"a"|"b"]', 'canonicality': 'compact ensure_ascii=False JSON, lowercase trimmed nonempty scope strings; v1 permits null farm/plot, v2/v3 command/result/operation require explicit scope; key length <=4096'},
    'correlation': 'F01 checks protocol/deployment/node/boot/binding, command id+issued content digest and result resource/result_kind. F03 additionally checks current session/credential and ledger wire binding.'
}
quality = ['ok', 'good', 'fault', 'stale', 'unknown']
body = {
    'telemetry': {'required': {'readings': 'list 1..64; unique channel_id'}, 'reading_required': {'channel_id': 'identifier', 'value': 'finite int|float, not bool', 'unit': 'nonempty text <=40', 'quality': quality, 'observed_at': 'timestamp', 'provenance': 'nonempty text <=128'}, 'optional': []},
    'heartbeat': {'required': {'status': 'v1 nonempty text <=64; v2/v3 online|degraded|offline|unknown'}, 'optional': {'firmware_version': 'nonempty text <=128'}},
    'command': {'required': {'command_id': 'identifier', 'operation_id': 'identifier', 'operation_version': 'v1 integer >=0; v2/v3 positive safe integer', 'resource_type': 'pump|window', 'resource_key': 'canonical scoped key', 'intent': 'v1 nonempty text <=128; v2/v3 run|stop|set_state with resource matching', 'expires_at': 'timestamp'}, 'v2_v3_add_required': {'parameters': 'pump/run {authorized_runtime_s: finite >0}; pump/stop {}; window/set_state {desired_state: open|closed}'}, 'optional': []},
    'ack': {'required': {'command_id': 'identifier', 'command_sha256': 'lowercase SHA256 of command CONTENT, not F03 submission', 'status': 'received|rejected'}, 'optional': []},
    'result': {'required': {'command_id': 'identifier', 'command_sha256': 'lowercase SHA256', 'resource_type': 'pump|window', 'resource_key': 'canonical key', 'outcome': 'completed|failed|unknown', 'observed_at': 'timestamp', 'evidence': 'version/outcome/resource dependent; see evidence_variants'}, 'v3_add_required': {'result_kind': 'pump_run|pump_stop|window_set_state; resource consistent and correlation must match command intent'}, 'optional': []},
    'capture_request': {'required': {'capture_id': 'identifier', 'expires_at': 'timestamp'}, 'optional': []},
    'capture_status': {'required': {'capture_id': 'identifier', 'status': 'capturing|captured|failed|unknown'}, 'optional': []},
    'image_upload': {'required': {'capture_id': 'identifier', 'media_type': 'image/jpeg', 'byte_length': 'positive safe integer; v2/v3 <=15728640', 'bytes_sha256': 'lowercase SHA256 of claimed image bytes'}, 'optional': [], 'does_not_carry': 'JPEG bytes; this is metadata only.'},
    'image_receipt': {'required': {'capture_id': 'identifier', 'receipt_id': 'identifier', 'media_type': 'image/jpeg', 'byte_length': 'positive safe integer; v2/v3 <=15728640', 'bytes_sha256': 'lowercase SHA256', 'status': 'durable'}, 'optional': [], 'limitation': 'Structurally valid claim does not prove bytes stored or inference succeeded.'},
    'operation_evidence': {'required': {'operation_id': 'identifier', 'operation_version': 'positive safe integer', 'resource_type': 'pump only', 'resource_key': 'explicit canonical scope', 'observed_at': 'timestamp', 'evidence': 'PumpResultEvidence delivery candidate'}, 'optional': [], 'version': 'v3 only; standalone kind with nested evidence object, not result_kind or ACK'}
}
evidence_variants = {
    'v1_all_results': {'required': {'source': 'text <=128', 'quality': quality}},
    'v2_v3_failed_or_unknown': {'required': {'source': 'text <=128', 'quality': quality}, 'forbids': 'completed state/delivery fields'},
    'v2_completed_pump_or_v3_operation_candidate': {'required': {'source': 'text <=128', 'quality': quality, 'delivered_ml': 'finite >0', 'flow_ml_per_min': 'finite >0', 'evidence_timestamp': 'timestamp', 'calibration_provenance': 'synthetic_fixture|unverified'}, 'optional': {'synthetic': 'bool; mandatory true if synthetic_fixture', 'execution_duration_s': 'finite >=0'}},
    'v2_v3_completed_window': {'required': {'source': 'text <=128', 'quality': quality, 'reported_state': 'open|closed|unknown', 'reported_quality': 'ok|uncertain|unknown', 'evidence_timestamp': 'timestamp', 'provenance': 'synthetic_fixture|user_declaration|provider_estimate|station_observation'}},
    'v3_completed_pump': {'required': {'source': 'text <=128', 'quality': quality, 'reported_state': 'running for pump_run; stopped for pump_stop', 'evidence_timestamp': 'timestamp', 'provenance': 'synthetic_fixture|unverified'}, 'optional': {'synthetic': 'bool; mandatory true if synthetic_fixture'}, 'forbids': 'delivered_ml/flow; operation-level delivery evidence is separate'}
}
interfaces = []
for kind, fields in body.items():
    owner = ('F02 managed ingress through Gateway.ingest' if kind in ('telemetry', 'heartbeat') else
             'F03 command ledger/outbox via Gateway.issue_command/dispatch' if kind == 'command' else
             'F03 connected receipt inbox via Gateway.admit_receipt' if kind in ('ack', 'result') else
             'No F04 inbound durable admission owner established at pinned base')
    interfaces.append({'kind': kind, 'direction': 'down' if kind in ('command', 'capture_request', 'image_receipt') else 'up',
                       'protocol_versions': ['f01-msg/3.0'] if kind == 'operation_evidence' else ['f01-msg/1.0', 'f01-msg/2.0', 'f01-msg/3.0'],
                       'structural_status': 'IMPLEMENTED_VERIFIED', 'structural_verification': '518 requested F01 host tests passed; not consuming-path verification',
                       'fields': fields, 'source': source('iot/f01_contracts.py', symbols=['_body', '_extended_body', '_body_v2', '_body_v3', 'validate_message']),
                       'consuming_owner': owner,
                       'connected_status': 'IMPLEMENTED_NOT_VERIFIED' if kind in ('telemetry', 'heartbeat', 'command', 'ack', 'result') else 'BLOCKED',
                       'producer': 'Main/camera simulator or offline fixtures; backend for down kinds. No physical firmware qualified.',
                       'topic_policy': 'Only reviewed host harness routing; no approved deployment topic policy inferred.',
                       'tests': ['tests/test_f01_d2_contracts.py', 'tests/test_f01_e2a_contracts.py', 'tests/test_f01_e2r1_contracts.py'],
                       'limitations': 'Consuming status is not upgraded by F01 structural PASS. No physical operation verified.'})
write('CP01_INTERFACE_CENSUS.json', {'status': 'PARTIAL_SEMANTIC_CENSUS_CONSUMER_AUDIT_REMAINS', 'subject_sha': BASE, 'common': common, 'interfaces': interfaces,
    'evidence_variants': evidence_variants, 'f03_intents': ['pump_run', 'pump_stop', 'window_state'], 'f04_inbound_kinds': ['telemetry', 'heartbeat', 'ack', 'result'],
    'durable_replay': {'source': source('iot/f02_ingest.py', symbols=['_consume', '_event_id_elsewhere']), 'replay_key': ['mode', 'environment', 'node_id', 'boot_id', 'stream', 'sequence'], 'duplicate': 'After current authorization, same replay key + event_id + canonical content SHA returns original receipt/time. Raw serialization is NOT equality predicate.', 'event_id_scope': 'mode/environment/node across boot/stream/sequence; reuse under another replay key conflicts', 'gap': 'Higher sequence accepted and missing interval recorded, including initial 0..sequence-1. No historical gap_quarantined assumption.', 'raw_bytes': 'Only bytes carrier; first original exact raw frame persisted unchanged.', 'refusals': ['protocol_or_structure', 'not_authorized', 'replay_conflict', 'sequence_rejected', 'not_applicable']},
    'receipt_distinctions': {'mqtt_puback': 'Broker transport acknowledgement; dispatch may be indeterminate if missing.', 'device_ack': 'received or rejected device claim, not execution.', 'execution_result': 'Correlated state/outcome claim; v3 pump result not delivered volume.', 'durable_backend_receipt': 'After successful consuming commit; F02 original receipt returned on duplicate; no response wire approved here.', 'physical_confirmation': 'Not established; requires separately qualified independent physical evidence.'},
    'g03_dependency': source('iot/f04_camera_node.py', symbols=['CAPTURE_ADMISSION_BLOCKER']),
    'g04_dependency': 'V4 section 6.7 planned central incidents/alerts/indicator owner; no F03 indicator intent or approved firmware wire kind.',
    'remaining': ['Full F03 connected/outbox lifecycle and F04 gateway/security configuration audit', 'HTTPS upload implementation/endpoints and durable ownership reconciliation', 'Complete test/evidence coverage matrix and historical M3-A–F review']})

# Hardware round trip: compare preserved original fields, all additions and every section.
h = json.loads((ROOT / 'docs/M3/OWNER_HARDWARE_INVENTORY_V2.json').read_text())
old = json.loads((E / 'CP01_HARDWARE_INVENTORY.json').read_text())
for component, carried in zip(h['components'], old['components']):
    assert all(carried[k] == v for k, v in component.items())
assert len(h['components']) == len(old['components']) == 26
assert old['additional_inventory_sections'] == {k: v for k, v in h.items() if k != 'components'}
old['r2_source_roundtrip_verified'] = True
old['source_provenance'] = source('docs/M3/OWNER_HARDWARE_INVENTORY_V2.json')
old['limitation'] = 'All intended BOM facts/limitations retained; no commissioned physical mapping, wiring certification, GPIO/register/polarity/calibration invented.'
channels = ast.literal_eval(next(n.value for n in ast.parse((ROOT / 'iot/f04_main_node.py').read_text()).body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'SUPPORTED_CHANNELS' for t in n.targets)))
map_ = {'HW-611': ['temperature', 'humidity', 'pressure'], 'HW-615': ['soil_moisture', 'soil_temperature', 'soil_ph', 'soil_ec', 'soil_nitrogen', 'soil_phosphorus', 'soil_potassium'], 'HW-616': ['illuminance'], 'HW-614': ['raw_adc'], 'HW-612': ['flow_pulses'], 'HW-613': ['float_low', 'float_high']}
for component in old['components']:
    component['p4_measurement_role'] = component['intended_role']
    component['p4_simulator_channels'] = map_.get(component['id'], [])
    component['p4_configuration_dependency'] = {'source': 'Pinned BOM limitations; not a frozen firmware configuration', 'unmet_inputs': component.get('limitations', [])}
    component['p4_physical_mapping_status'] = 'NOT_COMMISSIONED'
    if component['id'] in map_:
        component['p4_evidence_status'] = ['INTENDED_INVENTORY', 'CALIBRATION_REQUIRED', 'NOT_COMMISSIONED']
old['engineering_additions_status'] = 'UNCONFIRMED_ADDITION; all ADD-01..ADD-10 remain unpurchased/unapproved, no new purchase authorized by V4'
old['owner_reported_wiring'] = 'No as-built verification supplied; owner report cannot establish VERIFIED_AS_BUILT.'
write('CP01_HARDWARE_INVENTORY.json', old)
write('CP01_R2_MEASUREMENT_AND_BINDING_CENSUS.json', {'status': 'PARTIAL_SOURCE_BACKED_NOT_PHYSICAL_MAPPING', 'subject_sha': BASE,
    'simulator_source': source('iot/f04_main_node.py', symbols=['SUPPORTED_CHANNELS', 'HardwareState.readings'], lines=[48, 157]),
    'simulator_channels': [{'id': k, 'unit': v, 'inventory_ids': [id_ for id_, names in map_.items() if k in names], 'classification': 'SIMULATION_ONLY_NOT_PHYSICALLY_VERIFIED'} for k, v in channels.items()],
    'wire_reading_fields': body['telemetry']['reading_required'],
    'binding_source': source('iot/f02_registry.py', symbols=['ChannelBinding', '_register_binding', '_inventory_ref']),
    'binding_metadata': ['channel_id', 'farm', 'plot', 'hardware_inventory_ref', 'measurement_type', 'native_unit', 'canonical_unit', 'method', 'profile_id', 'profile_version', 'verification_status', 'telemetry'],
    'normalization_source': source('iot/f02_ingest.py', symbols=['_channel_scope', '_normalization', 'PROFILE_AUTHORITY_PINS']),
    'normalization': 'Only accepted active historical profile + compatible measurement type/input/output/declared units + exact_units identity yields supported normalized numeric value. Other transforms raw_only/unsupported; no inferred unit conversion.',
    'timestamps_quality': 'Wire observed_at and sent_at kept separately from trusted received_at. Wire quality ok/good/fault/stale/unknown is a claim; F02-C durable worker freshness/eligibility policy not fully audited in R2. Duplicate does not refresh receipt time.',
    'math_reference_vs_ingress': 'V4 section 5.1 describes pressure/EC/VWC math, explicit lux estimates, calibrated flow and discrete floats. Those references do not authorize conversion of a generic numeric wire value or prove physical calibration.',
    'non_equivalences': ['MQ135 raw_adc != CO2 ppm', 'BH1750 lux != verified PPFD/DLI/Iglob', 'flow_pulses != measured litres', 'float_low/high != tank percent', 'PWM angle != verified physical window position', 'single indoor BME280 != independent outdoor observation', 'device NPK != laboratory NPK'],
    'remaining': ['Complete accepted scientific/profile/method/unit vocabulary and F02-C freshness policy audit', 'Full sensor_math_reference and profile catalog review', 'All consumer-specific measurement compatibility and actual firmware representations for typed registers/counters/switches']})

v3 = (ROOT / 'docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V3.md').read_text().splitlines()
v4 = (ROOT / 'docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md').read_text().splitlines()
journeys = [line for line in v4[88:103] if line.startswith('| J')]
rules = next(line for line in v3 if line.startswith('Rules: R1'))
models = json.loads((ROOT / 'model_registry.json').read_text())
write('CP01_R2_JOURNEY_AND_MODEL_APPLICABILITY.json', {'status': 'PLAN_AND_REGISTRY_VERIFIED_RUNTIME_JOURNEY_AUDIT_PENDING', 'subject_sha': BASE,
    'journey_source': source('docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md', lines=[89, 102]), 'exact_journey_rows': journeys,
    'rule_responsibility_source': source('docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V3.md', lines=[27, 44]), 'exact_R1_R5_responsibilities': rules,
    'disease_registry_source': source('model_registry.json'), 'registry_active': models['active'], 'registry_models': models['models'],
    'climate_contract_source': source('docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md', lines=[236, 239]), 'exact_model_plan': v4[237:239],
    'catalog_is_not_model_coverage': True, 'model_applicability': 'Only tomato/cucumber climate and disease per pinned plans; disease registry development/validation limitations retained. No model execution performed in R2.',
    'actuation_exclusions': ['Preplant J1/J2/J4/J5 no automatic commands', 'Open-field no greenhouse forecast or ventilation', 'J3 optional R4 only applicable existing advisory/software simulation contract', 'R3/R4 advisory is not physical authorization', 'R5 guidance cannot authorize chemical or actuator action'],
    'remaining': ['Inspect actual workflow graph, model/rule routing and journey tests', 'Verify complete model input units/training encodings and compatibility ledgers; no missing features fabricated']})

# A4 classifications with independent exact provenance. Some artifacts remain review-blocked.
a4_paths = git('ls-tree', '-r', '--name-only', A4, '--', str(ROOT / 'docs/M3/parallel/A4')).splitlines()
a4_records = []
classifications = {
    'packages/embedded/f01-semantic-map.md': ('REUSABLE_WITH_DOCUMENTED_ADAPTATION', 'Safety non-equivalences useful; rejects literal reuse: flow unit V, PPFD sensor implication, position_degrees/pulse_count, pump A/B, accepted ACK and degraded/failed quality conflict with actual F01. Metadata does not prove durable JPEG receipt.'),
    'packages/embedded/resource-ids.json': ('SUPERSEDED_BY_BASE', 'pump_a/pump_b secondary loop not BOM or canonical resource keys; vent degrees not F01 fields; ack is not completion. Use scoped pump and explicit window a/b domain keys.'),
    'packages/embedded/gap-duplicate-replay-semantics.md': ('SUPERSEDED_BY_BASE', 'Current B4 implements durable cursors, accepts higher gaps with record, and rejects event id reused under another key even another boot. A4 consumer policy and schema projection are not current B4 behavior.'),
    'packages/embedded/f01-reference-verification.md': ('REUSABLE_WITH_DOCUMENTED_ADAPTATION', 'Keep offline/JCS/no-target qualification; current source SHA/runtime must be recorded; v1 image bound differs from v2/v3 and prose is not schema authority.'),
    'packages/embedded/contract-coverage.json': ('REUSABLE_WITH_DOCUMENTED_ADAPTATION', 'Useful crosswalk, but historical baseline and A4 resource/science prose require current source correction; complete entry-by-entry reconciliation still pending.'),
    'conformance/tools/run_f01_reference_checks.py': ('REUSABLE_WITH_DOCUMENTED_ADAPTATION', 'Exact runner executed read-only with --no-evidence against base: 108 vector expectations, 69 digest/string matches, 9 negative probes. Hardcoded historical manifest source label must not be treated as actual new source identity.'),
    'INTEGRATION_PREPARATION_REPORT.md': ('HISTORICAL_EVIDENCE_ONLY', 'Static inventory/offline mock tooling report on older baseline, not current device integration or current runtime qualification.'),
    'interface-inventory.json': ('HISTORICAL_EVIDENCE_ONLY', '61 static source routes, no live OpenAPI proof. Current routes/owners must be re-derived; full route-by-route reconciliation pending.'),
    'interface-status-matrix.json': ('HISTORICAL_EVIDENCE_ONLY', 'Historical A4 implementation/evidence vocabulary not P4 current verification.'),
    'evidence/a4-r1/tooling-provenance-addendum.txt': ('HISTORICAL_EVIDENCE_ONLY', 'Preserve default tooling vs configured tooling distinction and malformed interpreter identity output. Not proof of current environment; no historical full campaign rerun.')
}
for relative, (classification, reason) in classifications.items():
    path = 'docs/M3/parallel/A4/' + relative
    a4_records.append({'source': source(path, commit=A4), 'classification': classification, 'reason': reason})
write('CP01_R2_A4_ARTIFACT_CLASSIFICATION.json', {'A4_final': A4, 'status': 'PARTIAL_RECONCILIATION_MATERIAL_CONFLICTS_IDENTIFIED', 'artifacts': a4_records, 'remaining_paths': [p for p in a4_paths if '/packages/embedded/' in p and not any(p.endswith('/' + x) for x in classifications)], 'qualification': 'Remaining paths not semantically signed off. No full A4/A7 campaign repeated.'})
print('Built', len(findings), 'material semantic findings and field-level F01 subset census.')
