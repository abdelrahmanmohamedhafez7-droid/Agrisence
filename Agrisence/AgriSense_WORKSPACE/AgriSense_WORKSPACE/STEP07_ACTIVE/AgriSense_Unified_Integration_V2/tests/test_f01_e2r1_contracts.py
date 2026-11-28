"""V3 structural and REST mock regressions; no domain or physical confirmation."""
import copy
import hashlib
import json
from pathlib import Path

import jsonschema
import pytest
import rfc8785

from iot.f01_contracts import (ContractRejected, Deployment, OperationDeliveryEvidence,
    PumpStateEvidence, PROTOCOL_VERSION_V3, correlate_command_claims,
    correlate_operation_evidence_with_run, validate_message)

ROOT = Path(__file__).resolve().parents[1]
A = ROOT / 'contracts/f01'
F = json.loads((ROOT/'tests/fixtures/f01_e2r1/positive.json').read_text())
DATA = json.loads((A/'vectors/v2/vectors.json').read_text())
V = {v['id']: v for v in DATA['vectors']}
SCHEMA = json.loads((A/'v3/message.schema.json').read_text())
DEPLOYMENT = Deployment('simulation','lab-sim')

def wire(x): return json.dumps(x, ensure_ascii=False, separators=(',',':'))
def sign(x):
    x['sha256'] = hashlib.sha256(rfc8785.dumps(x['content'])).hexdigest()
    return x

def check(x, version=PROTOCOL_VERSION_V3):
    return validate_message(wire(x), expected_deployment=DEPLOYMENT, expected_protocol_version=version)

def named(x):
    v=V[x]
    return validate_message(v['wire_json'], expected_deployment=DEPLOYMENT, expected_protocol_version=v['selected_version'])

def test_schema_dialect():
    jsonschema.Draft202012Validator.check_schema(SCHEMA)

@pytest.mark.parametrize('vector',DATA['vectors'],ids=lambda x:x['id'])
def test_v3_vectors(vector):
    raw=vector['wire_json']
    if vector['canonical_content_utf8'] is not None:
        expected=vector['canonical_content_utf8'].encode()
        assert rfc8785.dumps(json.loads(raw)['content']) == expected
        assert hashlib.sha256(expected).hexdigest() == vector['sha256']
    if vector['expected_outcome']=='accept':
        msg=validate_message(raw,expected_deployment=DEPLOYMENT,expected_protocol_version=vector['selected_version'])
        if msg.protocol_version == PROTOCOL_VERSION_V3:
            jsonschema.Draft202012Validator(SCHEMA).validate(json.loads(raw))
    else:
        with pytest.raises(ContractRejected,match=vector['rejection_reason']):
            validate_message(raw,expected_deployment=DEPLOYMENT,expected_protocol_version=vector['selected_version'])

@pytest.mark.parametrize('pair', DATA['correlations'])
def test_vector_correlations(pair):
    command,response=named(pair['command']),named(pair['response'])
    if pair['expected']=='accept': correlate_command_claims(command,response)
    else:
        with pytest.raises(ContractRejected,match=pair['reason']): correlate_command_claims(command,response)

def test_scenario_unique_and_correlated():
    ids=set(); events=set(); commands={}
    for msg in F.values():
        c=msg['content']; key=(c['mode'],c['environment'],c['node_id'],c['direction'],c['stream'],c['sequence'])
        assert key not in ids; ids.add(key)
        event=(c['node_id'],c['event_id']); assert event not in events; events.add(event)
        checked=check(msg); jsonschema.Draft202012Validator(SCHEMA).validate(msg)
        if checked.kind=='command':
            assert checked.body.command_id not in commands; commands[checked.body.command_id]=checked
    for msg in F.values():
        checked=check(msg)
        if checked.kind in ('ack','result'):
            correlate_command_claims(commands[checked.body.command_id],checked)
    run=check(F['command_pump']); op=check(F['operation_evidence'])
    correlate_operation_evidence_with_run(run,op)
    assert isinstance(op.body, OperationDeliveryEvidence)
    assert isinstance(check(F['result_pump_stop']).body.evidence,PumpStateEvidence)
    assert not hasattr(check(F['result_pump_stop']).body.evidence,'delivered_ml')
    assert op.body.operation_version != run.body.operation_version

@pytest.mark.parametrize('field,value,reason', [
    ('result_kind','pump_stop','result_kind/command intent mismatch'),
    ('command_id','wrong','command ID or content digest mismatch'),
    ('command_sha256','0'*64,'command ID or content digest mismatch'),
    ('resource_key','v1:["other","plot"]','result resource mismatch'),
])
def test_correlation_claim_mismatch(field,value,reason):
    x=copy.deepcopy(F['result_pump']); x['content']['body'][field]=value
    # Keep the reported state coherent with the altered discriminator so the
    # correlation, not standalone schema, rejects the mismatch.
    if field=='result_kind': x['content']['body']['evidence']['reported_state']='stopped'
    with pytest.raises(ContractRejected,match=reason): correlate_command_claims(check(F['command_pump']),check(sign(x)))

@pytest.mark.parametrize('field,value', [('node_id','other'),('boot_id','other'),('binding_revision',4),('environment','other'),('mode','physical')])
def test_correlation_target_mismatch(field,value):
    x=copy.deepcopy(F['result_pump']); x['content'][field]=value; sign(x)
    peer=validate_message(wire(x),expected_deployment=Deployment(x['content']['mode'],x['content']['environment']),expected_protocol_version=PROTOCOL_VERSION_V3)
    with pytest.raises(ContractRejected,match='deployment, target boot or binding mismatch'): correlate_command_claims(check(F['command_pump']),peer)

def test_cross_version_rejected_and_session_digest_stable():
    old=json.loads((ROOT/'tests/fixtures/f01_e2a/positive.json').read_text())['result_pump']
    with pytest.raises(ContractRejected,match='correlation protocol version mismatch'):
        correlate_command_claims(check(F['command_pump']),check(old,'f01-msg/2.0'))
    x=copy.deepcopy(F['result_pump']); x['session_id']='session-other'
    assert check(x).content_sha256 == check(F['result_pump']).content_sha256
    correlate_command_claims(check(F['command_pump']),check(x))

@pytest.mark.parametrize('field,value,reason', [('operation_id','other','operation identity or resource mismatch'),('resource_key','v1:["other","plot"]','operation identity or resource mismatch')])
def test_operation_candidate_identity(field,value,reason):
    x=copy.deepcopy(F['operation_evidence']); x['content']['body'][field]=value
    with pytest.raises(ContractRejected,match=reason): correlate_operation_evidence_with_run(check(F['command_pump']),check(sign(x)))

def test_operation_does_not_need_invented_stop_command():
    correlate_operation_evidence_with_run(check(F['command_pump']),check(F['operation_evidence']))
    with pytest.raises(ContractRejected,match='pump run command required'):
        correlate_operation_evidence_with_run(check(F['command_pump_stop']),check(F['operation_evidence']))

@pytest.mark.parametrize('name', ['result_pump_wrong_state','result_pump_stop_wrong_state','operation_bad_delivered_ml','operation_bad_flow_ml_per_min','operation_bad_quality','operation_bad_calibration_provenance','operation_bad_synthetic','image_upload_0','image_upload_15728641','image_receipt_0','image_receipt_15728641'])
def test_schema_rejects_representable_invalid_variants(name):
    assert not jsonschema.Draft202012Validator(SCHEMA).is_valid(json.loads(V[name]['wire_json']))

@pytest.mark.parametrize('key', ['source','quality','reported_state','evidence_timestamp','provenance'])
def test_pump_state_evidence_required(key):
    x=copy.deepcopy(F['result_pump']);del x['content']['body']['evidence'][key]
    with pytest.raises(ContractRejected,match='pump state evidence: missing or unknown fields'):check(sign(x))

@pytest.mark.parametrize('outcome', ['failed','unknown'])
def test_noncompleted_cannot_fabricate_measurements_or_state(outcome):
    x=copy.deepcopy(F['result_pump']); x['content']['body']['outcome']=outcome
    x['content']['body']['evidence']={'source':'device','quality':'unknown','reported_state':'running'}
    with pytest.raises(ContractRejected,match='result evidence: missing or unknown fields'):check(sign(x))

@pytest.mark.parametrize('version',[0,True,1.0,9007199254740992])
def test_operation_version_invalid(version):
    x=copy.deepcopy(F['operation_evidence']);x['content']['body']['operation_version']=version
    if isinstance(version,int) and not isinstance(version,bool) and version>9007199254740991:
        with pytest.raises(ContractRejected,match='safe range'): check(x)
    else:
        with pytest.raises(ContractRejected,match='operation_version'):check(sign(x))

REST=json.loads((A/'rest/v2/openapi.json').read_text())
RF=json.loads((A/'rest/v2/fixtures.json').read_text())
def rest_validate(schema,value):
    return jsonschema.Draft202012Validator({'$ref':f'#/components/schemas/{schema}','components':REST['components']}).is_valid(value)

def test_rest_fixtures_tied_to_real_mock_operations():
    for item in RF.values():
        op=REST['paths'][item['path']][item['method']]
        actual=op['requestBody']['content']['application/json']['schema'] if item['location']=='request' else op['responses'][item['status']]['content']['application/json']['schema']
        assert actual['$ref']==f"#/components/schemas/{item['schema']}"
        assert rest_validate(item['schema'],item['value'])
    assert all('404' in op['responses'] for methods in REST['paths'].values() for op in methods.values())

@pytest.mark.parametrize('name,mutate', [
 ('unknown_pump',lambda x:x['state'].update(status='confirmed',independently_confirmed=None)),
 ('unknown_pump',lambda x:x['state'].update(status='reported',reported=None)),
 ('unknown_pump',lambda x:x['state'].update(requested='open')),
 ('unknown_pump',lambda x:x.update(delivery_status='confirmed',delivered_ml_confirmed=None)),
 ('unknown_pump',lambda x:x.update(delivery_status='unknown',delivered_ml_confirmed=10)),
 ('window_a',lambda x:x['state'].update(status='confirmed',independently_confirmed=None)),
 ('window_a',lambda x:x['state'].update(requested='run')),
 ('receipt_claim_not_verified',lambda x:x.update(receipt_status='durability_verified',receipt_id=None)),
 ('receipt_claim_not_verified',lambda x:x.update(receipt_status='durability_verified',upload_status='failed')),
 ('expired_command',lambda x:x.update(independently_confirmed=True)),
 ('stale_telemetry',lambda x:x.pop('channel_id')),
])
def test_rest_contradictions_rejected(name,mutate):
    fixture=RF[name]; x=copy.deepcopy(fixture['value']); mutate(x)
    assert not rest_validate(fixture['schema'],x)

@pytest.mark.parametrize('name,field,value,reason', [
 ('command_pump','parameters',{'authorized_runtime_s':0},'authorized_runtime_s'),
 ('command_pump_stop','parameters',{'authorized_runtime_s':1},'pump stop parameters'),
 ('command_window_a','resource_key','vent_v1:["farm","plot","c"]','explicit window'),
 ('command_window_b','parameters',{'desired_state':'unknown'},'desired_state'),
 ('heartbeat','status','unrecognized','heartbeat status'),
 ('operation_evidence','resource_key','v1:[null,"plot"]','explicit farm and plot'),
])
def test_inherited_v3_command_heartbeat_resource_boundaries(name,field,value,reason):
    x=copy.deepcopy(F[name]); x['content']['body'][field]=value
    with pytest.raises(ContractRejected,match=reason):check(sign(x))

@pytest.mark.parametrize('name',list(F))
def test_all_v3_kinds_reject_utc_overflow(name):
    x=copy.deepcopy(F[name]);x['content']['sent_at']='0001-01-01T00:00:00+00:01'
    with pytest.raises(ContractRejected,match='UTC-unrepresentable'):check(sign(x))

def test_v3_telemetry_duplicate_channel_and_no_implicit_version():
    x=copy.deepcopy(F['telemetry']);x['content']['body']['readings'].append(copy.deepcopy(x['content']['body']['readings'][0]))
    with pytest.raises(ContractRejected,match='duplicate channel_id'):check(sign(x))
    with pytest.raises(ContractRejected,match='protocol_version'):validate_message(wire(F['heartbeat']),expected_deployment=DEPLOYMENT)

@pytest.mark.parametrize('outcome', ['failed','unknown'])
def test_v3_no_fabricated_delivery_for_noncompleted(outcome):
    x=copy.deepcopy(F['result_pump_stop']);x['content']['body']['outcome']=outcome
    x['content']['body']['evidence']={'source':'device','quality':'unknown','delivered_ml':1}
    with pytest.raises(ContractRejected,match='result evidence: missing or unknown fields'):check(sign(x))

def test_receipt_verified_requires_independent_verification_time():
    x=copy.deepcopy(RF['verified_receipt_inference_pending']['value']); x['durability_verified_at']=None
    assert not rest_validate('Capture',x)
    x=copy.deepcopy(RF['receipt_claim_not_verified']['value']);x['durability_verified_at']='2026-01-02T10:00:30Z'
    assert not rest_validate('Capture',x)

def test_completed_pump_claim_is_not_domain_confirmation():
    assert check(F['result_pump']).body.evidence.reported_state == 'running'
    assert check(F['result_pump_stop']).body.evidence.reported_state == 'stopped'
    assert check(F['operation_evidence']).body.evidence.quality == 'unknown'
    # These objects represent claims only; the service must independently reject
    # unknown quality for confirmation, and this test does not invoke the service.
