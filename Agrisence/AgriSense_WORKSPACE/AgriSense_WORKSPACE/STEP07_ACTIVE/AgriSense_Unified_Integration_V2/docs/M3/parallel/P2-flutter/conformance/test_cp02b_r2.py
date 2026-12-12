"""Local HTTP and timestamp tests. This partial suite does not qualify R2."""
import copy, json, signal, socket, subprocess, sys, time
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parent))
import validate_cp02b_r1b as v
ROOT = Path(__file__).resolve().parent.parent

def call(base,path,method='GET',headers=None,body=None,raw=None):
    b = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    h = dict(headers or {})
    if b is not None and 'Content-Type' not in h: h['Content-Type']='application/json'
    try: r=urlopen(Request(base+path,data=b,headers=h,method=method),timeout=4)
    except HTTPError as e: r=e
    with r: return r.status,json.load(r)

@pytest.fixture(scope='module')
def server():
    s=socket.socket();s.bind(('127.0.0.1',0));port=s.getsockname()[1];s.close()
    p=subprocess.Popen([sys.executable,str(ROOT/'mock/server.py'),'--port',str(port)],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    base='http://127.0.0.1:'+str(port)
    try:
        for _ in range(100):
            if p.poll() is not None: pytest.fail('server exited: '+p.stderr.read().decode())
            try: call(base,'/mock/health');break
            except OSError: time.sleep(.05)
        else: pytest.fail('server did not start')
        yield base
    finally:
        p.send_signal(signal.SIGINT); p.wait(timeout=5)
        assert p.returncode == 0
        probe=socket.socket(); probe.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        try: probe.bind(('127.0.0.1',port))
        finally: probe.close()

def test_http_catalog(server):
    contracts=json.loads((ROOT/'contracts/proposed/contract-index.json').read_text())['contracts']
    for c in contracts:
        f=json.loads((ROOT/'fixtures/proposed'/f"{c['contract_id']}__success__happy_path.json").read_text())
        req=f['request']; req['headers']['X-Mock-Journey']='J6';path=c['path']
        for k,val in req['path_params'].items():path=path.replace('{'+k+'}',val)
        if req['query']:path+='?'+urlencode({k:str(val).lower() if isinstance(val,bool) else val for k,val in req['query'].items()})
        code,data=call(server,path,c['method'],req['headers'],req.get('body'))
        assert code==f['expected_status'],(c['contract_id'],code,data)
        assert data['contract']['classification']=='PROPOSED_MOCK_ONLY'
        assert data['contract']['production_approved'] is False

def test_current_replays(server):
    files=[p for p in (ROOT/'fixtures/current').glob('*.json') if p.name!='fixture-manifest.json']
    assert len(files)==9
    for p in files:
        f=json.loads(p.read_text());code,data=call(server,f['path'],f['method'],{'X-Mock-Replay':'observed'},f.get('request'))
        assert code==f['http_status'] and data['data']==f['response'] and data['provenance']=='OBSERVED_CURRENT_FIXTURE_REPLAY'

def test_timestamp_strict():
    ctx=v.Context(ROOT);sid=v.common_id('timestamp-provenance');schema=copy.deepcopy(ctx.schemas()[sid][1]['$defs']['utcTimestamp'])
    from jsonschema import Draft202012Validator,FormatChecker
    checker=Draft202012Validator(schema,format_checker=FormatChecker(formats=['date-time']))
    for value in ['2026-02-31T25:70:00Z','2026-02-31T12:00:00Z','2026-02-20T25:70:00Z','2026-02-20T12:00:00+02:00',12]: assert list(checker.iter_errors(value)),value
    for value in ['2024-02-29T12:00:00Z','2024-02-29T12:00:00.123Z']: assert not list(checker.iter_errors(value)),value
    obj=Draft202012Validator({'type':'object','required':['timestamp'],'properties':{'timestamp':schema}},format_checker=FormatChecker(formats=['date-time']))
    assert list(obj.iter_errors({}))

def test_negative_http(server):
    """R2A supersession: the generic fail() envelope was replaced by the contract error schema, so a
    malformed body is now a validated INVALID_INPUT contract error and an unknown path stays a mock
    protocol error with its own versioned schema."""
    assert call(server,'/not-real')[1]['error']['code']=='UNKNOWN_ROUTE'
    status,body=call(server,'/api/v2/auth/login','POST',raw=b'{')
    assert status==422 and body['error']['code']=='INVALID_INPUT' and body['contract']['contract_id']=='G01-AUTH-LOGIN-V1'
    assert call(server,'/api/v2/farms/farm-other-99/units','GET',{'x-request-id':'req-00000001','authorization':'Bearer mock-access-token-0001'})[1]['error']['code']=='UNAUTHORIZED_SCOPE'
    assert call(server,'/api/v2/farms/other/units','GET',{'x-request-id':'req-00000001','authorization':'Bearer mock-access-token-0001'})[0]==422
    assert call(server,'/api/v2/units/unit-open-field-01/ventilation/a/intent','POST')[0] in (401,403,404)

def test_unsafe_bind():
    p=subprocess.run([sys.executable,str(ROOT/'mock/server.py'),'--host','0.0.0.0'],capture_output=True,text=True,timeout=10)
    assert p.returncode != 0 and 'requires 127.0.0.1' in p.stderr


def test_client_journey_prefixes(server):
    port=server.rsplit(':',1)[1]
    p=subprocess.run([sys.executable,str(ROOT/'conformance/sample_contract_client.py'),'--profile','mock','--port',port],capture_output=True,text=True,timeout=20)
    assert p.returncode == 0, p.stderr
    # CP02B-R2B completed the sample client: it now executes all six journeys end to end instead of
    # reporting incomplete fixture prefixes. The stronger assertion replaces the R2 prefix check.
    assert all(j+' PASSED' in p.stdout for j in ('J1','J2','J3','J4','J5','J6')), p.stdout
    assert '6 journeys executed, 0 failed' in p.stdout
    rejected=subprocess.run([sys.executable,str(ROOT/'conformance/sample_contract_client.py'),'--profile','approved_staging_candidate','--port',port],capture_output=True,text=True,timeout=20)
    assert rejected.returncode != 0 and 'only explicit loopback' in rejected.stderr

def test_http_timestamp_and_missing(server):
    f=json.loads((ROOT/'fixtures/proposed/G01-REPORTS-EXPORT-V1__success__happy_path.json').read_text()); req=f['request']; path='/api/v2/units/unit-greenhouse-01/reports/export'
    # Use the authoritative indexed path rather than assuming a deployed route.
    c=next(c for c in json.loads((ROOT/'contracts/proposed/contract-index.json').read_text())['contracts'] if c['contract_id']==f['contract_id']);path=c['path'].replace('{unit_id}',req['path_params']['unit_id'])
    q=dict(req['query']); q['period_start_utc']='2026-02-31T25:70:00Z'
    code,data=call(server,path+'?'+urlencode(q),headers=req['headers']); assert code==422 and data['error']['code']=='INVALID_INPUT'
    del q['period_start_utc']; code,data=call(server,path+'?'+urlencode(q),headers=req['headers']); assert code==422 and data['error']['code']=='INVALID_INPUT'

def test_response_type_rejected():
    ctx=v.Context(ROOT); f=json.loads((ROOT/'fixtures/proposed/G01-FARMS-LIST-V1__success__happy_path.json').read_text())
    f['response']['body']['data']['farms']='not-an-array'
    assert ctx.first_error(f['schema_refs']['response'],f['response']['body']) is not None

def test_preplant_and_open_field_denied(server):
    """R2A supersession: the bespoke PREPLANT_ACTUATION_FORBIDDEN / OPEN_FIELD_VENTILATION_FORBIDDEN
    codes were undeclared by the contract index, so the refusals are now the declared
    UNAUTHORIZED_SCOPE with distinct, documented reasons."""
    f=json.loads((ROOT/'fixtures/proposed/G02-VENT-INTENT-V1__success__happy_path.json').read_text());h=dict(f['request']['headers'],**{'X-Mock-Journey':'J4'})
    c=next(c for c in json.loads((ROOT/'contracts/proposed/contract-index.json').read_text())['contracts'] if c['contract_id']==f['contract_id']);p=c['path'].replace('{unit_id}','unit-greenhouse-01').replace('{window_id}','a')
    code,data=call(server,p,'POST',h,f['request']['body']);assert code==403 and data['error']['code']=='UNAUTHORIZED_SCOPE' and 'pre-planting' in data['error']['details'][0]['issue']
    p=p.replace('unit-greenhouse-01','unit-open-field-01');h['X-Mock-Journey']='J3'
    code,data=call(server,p,'POST',h,f['request']['body']);assert code==403 and data['error']['code']=='UNAUTHORIZED_SCOPE' and 'open-field' in data['error']['details'][0]['issue']

def test_duplicates_and_conflicts(server):
    assert call(server,'/mock/reset','POST',{'X-Mock-Reset':'reset-local-only'})[0]==200
    idx=json.loads((ROOT/'contracts/proposed/contract-index.json').read_text())['contracts']
    def request(cid, idem):
        c=next(c for c in idx if c['contract_id']==cid); f=json.loads((ROOT/'fixtures/proposed'/f'{cid}__success__happy_path.json').read_text());r=f['request'];path=c['path']
        for k,val in r['path_params'].items():path=path.replace('{'+k+'}',val)
        h=dict(r['headers'],**{'x-idempotency-key':idem,'X-Mock-Journey':'J6'})
        return call(server,path,c['method'],h,r.get('body'))
    assert request('G02-PUMP-INTENT-V1','idem-r2-00001')[0]==200
    code, data=request('G02-PUMP-INTENT-V1','idem-r2-00001');assert code==409 and data['error']['code']=='DUPLICATE_OPERATION'
    code, data=request('G02-VENT-INTENT-V1','idem-r2-00001');assert code==409 and data['error']['code']=='CONFLICT'

def test_inconsistent_window_fixture_fails_closed(server):
    """R2A supersession: the pending window-B fixture is now request-consistent, so the fail-closed
    property is measured where it still belongs - a window-A fixture can never answer a window-B
    request."""
    fid='G02-VENT-INTENT-V1__success__happy_path';f=json.loads((ROOT/'fixtures/proposed'/f'{fid}.json').read_text());r=f['request']
    c=next(c for c in json.loads((ROOT/'contracts/proposed/contract-index.json').read_text())['contracts'] if c['contract_id']==f['contract_id'])
    p=c['path'].replace('{unit_id}',r['path_params']['unit_id']).replace('{window_id}','b')
    h=dict(r['headers'],**{'X-Mock-Fixture':fid,'X-Mock-Journey':'J6'});code,data=call(server,p,'POST',h,r['body'])
    assert code==422 and data['error']['code']=='FIXTURE_INPUT_MISMATCH'

def test_camera_receipt_is_not_diagnosis(server):
    fid='G03-IMAGE-UPLOAD-V1__success__happy_path';f=json.loads((ROOT/'fixtures/proposed'/f'{fid}.json').read_text());r=f['request']
    c=next(c for c in json.loads((ROOT/'contracts/proposed/contract-index.json').read_text())['contracts'] if c['contract_id']==f['contract_id']);p=c['path']
    for k,val in r['path_params'].items():p=p.replace('{'+k+'}',val)
    h=dict(r['headers'],**{'x-idempotency-key':'idem-camera-0001'});code,data=call(server,p,c['method'],h,r['body'])
    assert code==f['expected_status'] and data['data']['upload']['diagnosis_status']=='NOT_DIAGNOSED_RECEIPT_ONLY'
    assert data['data']['upload']['inference_job_id'] is None

def test_camera_mismatched_resource_fails_closed(server):
    """R2A supersession: resource identity is refused by the synthetic referential catalogue and by
    fixture/request identity, not by the removed INCONSISTENT_FIXTURE code."""
    fid='G03-CAMERA-CAPTURE-STATUS-V1__success__happy_path';f=json.loads((ROOT/'fixtures/proposed'/f'{fid}.json').read_text());r=f['request']
    c=next(c for c in json.loads((ROOT/'contracts/proposed/contract-index.json').read_text())['contracts'] if c['contract_id']==f['contract_id'])
    p=c['path'].replace('{unit_id}',r['path_params']['unit_id']).replace('{capture_id}','cap-9999')
    code,data=call(server,p,c['method'],dict(r['headers'],**{'X-Mock-Fixture':fid}))
    assert code==422 and data['error']['code']=='FIXTURE_INPUT_MISMATCH'
    code,data=call(server,p,c['method'],r['headers'])
    assert code==404 and data['error']['code']=='RESOURCE_NOT_FOUND'
