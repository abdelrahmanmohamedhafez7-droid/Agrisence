"""Offline E2-B artifact checks; schema validity alone is not F01 validity."""
import copy
import hashlib
import json
from pathlib import Path

import jsonschema
import pytest
import rfc8785
from iot.f01_contracts import ContractRejected, Deployment, validate_message

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / 'contracts/f01'
VECTORS = json.loads((ART / 'vectors/v1/vectors.json').read_text())['vectors']
SCHEMAS = {v: json.loads((ART / f'v{v}/message.schema.json').read_text()) for v in (1, 2)}
DEPLOYMENT = Deployment('simulation', 'lab-sim')

@pytest.mark.parametrize('version', [1, 2])
def test_schema_is_draft202012(version):
    jsonschema.Draft202012Validator.check_schema(SCHEMAS[version])

@pytest.mark.parametrize('vector', VECTORS, ids=lambda x:x['id'])
def test_interoperability_vector(vector):
    raw = bytes.fromhex(vector['wire_hex']) if vector['wire_json'] is None else vector['wire_json']
    if vector['canonical_content_utf8'] is not None:
        data = json.loads(raw)
        expected = vector['canonical_content_utf8'].encode()
        assert rfc8785.dumps(data['content']) == expected
        assert hashlib.sha256(expected).hexdigest() == vector['sha256']
    if vector['expected_outcome'] == 'accept':
        version = int(vector['selected_version'][8])
        jsonschema.Draft202012Validator(SCHEMAS[version]).validate(json.loads(raw))
        validate_message(raw, expected_deployment=DEPLOYMENT, expected_protocol_version=vector['selected_version'])
    else:
        with pytest.raises(ContractRejected, match=vector['rejection_reason']):
            validate_message(raw, expected_deployment=DEPLOYMENT, expected_protocol_version=vector['selected_version'])

@pytest.mark.parametrize('version,fixture', [(1,'f01_d2'),(2,'f01_e2a')])
def test_all_coherent_fixtures_match_versioned_schema(version, fixture):
    items = json.loads((ROOT / f'tests/fixtures/{fixture}/positive.json').read_text())
    for message in items.values():
        jsonschema.Draft202012Validator(SCHEMAS[version]).validate(message)
        validate_message(json.dumps(message, ensure_ascii=False), expected_deployment=DEPLOYMENT, expected_protocol_version=f'f01-msg/{version}.0')
        assert not jsonschema.Draft202012Validator(SCHEMAS[3-version]).is_valid(message)

def test_known_schema_parser_gaps():
    m = json.loads((ROOT / 'tests/fixtures/f01_e2a/positive.json').read_text())['heartbeat']
    def assert_gap(mutator, reason):
        x=copy.deepcopy(m); mutator(x); x['sha256']=hashlib.sha256(rfc8785.dumps(x['content'])).hexdigest()
        assert jsonschema.Draft202012Validator(SCHEMAS[2]).is_valid(x)
        with pytest.raises(ContractRejected, match=reason):
            validate_message(json.dumps(x), expected_deployment=DEPLOYMENT, expected_protocol_version='f01-msg/2.0')
    assert_gap(lambda x:x['content'].__setitem__('sequence', 1.0), 'integer out of range')
    assert_gap(lambda x:x['content'].__setitem__('sent_at','0001-01-01T00:00:00+00:01'), 'UTC-unrepresentable')
    x=copy.deepcopy(m); x['sha256']='0'*64
    assert jsonschema.Draft202012Validator(SCHEMAS[2]).is_valid(x)
    with pytest.raises(ContractRejected, match='content digest mismatch'):
        validate_message(json.dumps(x), expected_deployment=DEPLOYMENT, expected_protocol_version='f01-msg/2.0')
    c=json.loads((ROOT / 'tests/fixtures/f01_e2a/positive.json').read_text())['command_pump']
    c['content']['body']['resource_key']='v1:[null,null]'
    c['sha256']=hashlib.sha256(rfc8785.dumps(c['content'])).hexdigest()
    assert jsonschema.Draft202012Validator(SCHEMAS[2]).is_valid(c)
    with pytest.raises(ContractRejected, match='explicit farm and plot'):
        validate_message(json.dumps(c), expected_deployment=DEPLOYMENT, expected_protocol_version='f01-msg/2.0')

def test_telemetry_duplicate_channels_not_expressible_by_schema():
    x=json.loads((ROOT / 'tests/fixtures/f01_e2a/positive.json').read_text())['telemetry']
    x['content']['body']['readings'].append(copy.deepcopy(x['content']['body']['readings'][0]))
    x['sha256']=hashlib.sha256(rfc8785.dumps(x['content'])).hexdigest()
    assert jsonschema.Draft202012Validator(SCHEMAS[2]).is_valid(x)
    with pytest.raises(ContractRejected, match='duplicate channel_id'):
        validate_message(json.dumps(x), expected_deployment=DEPLOYMENT, expected_protocol_version='f01-msg/2.0')

def test_rest_mock_fixtures_and_routes():
    api=json.loads((ART/'rest/v1/openapi.json').read_text()); assert api['openapi']=='3.1.0'
    fixtures=json.loads((ART/'rest/v1/fixtures.json').read_text())
    for f in fixtures.values():
        schema={'$schema':'https://json-schema.org/draft/2020-12/schema','$ref':f"#/components/schemas/{f['schema']}",'components':api['components']}
        jsonschema.Draft202012Validator(schema).validate(f['value'])
    assert all('404' in op['responses'] for methods in api['paths'].values() for op in methods.values())

@pytest.mark.parametrize('name', ['stop_extra_parameter','pump_zero_volume_reject','camera_zero','camera_over','utf16_key_order_schema_reject'])
def test_schema_rejects_representable_body_errors(name):
    vector = next(v for v in VECTORS if v['id'] == name)
    assert not jsonschema.Draft202012Validator(SCHEMAS[2]).is_valid(json.loads(vector['wire_json']))

@pytest.mark.parametrize('name', ['command_pump','command_pump_stop','command_window_a','command_window_b','result_pump','result_window_b','image_upload','image_receipt'])
def test_schema_closed_body_fields(name):
    obj=json.loads((ROOT / 'tests/fixtures/f01_e2a/positive.json').read_text())[name]
    obj['content']['body']['unexpected'] = True
    assert not jsonschema.Draft202012Validator(SCHEMAS[2]).is_valid(obj)

@pytest.mark.parametrize('change', ['stream','direction','kind','version'])
def test_schema_discriminates_envelope(change):
    x=json.loads((ROOT / 'tests/fixtures/f01_e2a/positive.json').read_text())['heartbeat']
    x['content'][{'version':'protocol_version'}.get(change,change)]={'stream':'result','direction':'down','kind':'result','version':'f01-msg/1.0'}[change]
    assert not jsonschema.Draft202012Validator(SCHEMAS[2]).is_valid(x)

def test_session_exclusion_reference_vector():
    vs={v['id']:v for v in VECTORS}
    a,b=vs['v2_heartbeat'],vs['same_content_new_session']
    assert a['wire_json'] != b['wire_json']
    assert a['canonical_content_utf8']==b['canonical_content_utf8']
    assert a['sha256']==b['sha256']

@pytest.mark.parametrize('which', ['c','A','', 'a"]'])
def test_schema_requires_window_a_or_b_suffix(which):
    x=json.loads((ROOT / 'tests/fixtures/f01_e2a/positive.json').read_text())['command_window_a']
    x['content']['body']['resource_key']='vent_v1:' + json.dumps(['farm','plot',which],separators=(',',':'))
    assert not jsonschema.Draft202012Validator(SCHEMAS[2]).is_valid(x)
