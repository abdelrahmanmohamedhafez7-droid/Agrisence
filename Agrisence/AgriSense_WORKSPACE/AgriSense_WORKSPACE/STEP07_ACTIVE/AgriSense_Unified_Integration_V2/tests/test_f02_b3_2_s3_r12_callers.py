"""R12 pump policy actual caller scope and error classification."""
from datetime import datetime, timezone
import pytest


def test_workflow_explicit_absent_component_cannot_override_top_scope(tmp_path,monkeypatch):
    import api.app as app
    from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
    from services.persistence import GreenhouseStore
    from services.pump_simulation import resource_key
    from test_m3_d_safety_contracts import _mk_block,_tank
    from test_f02_b3_2_s3_r3 import _valid_policy_row
    from test_f02_b3_2_s3_r2 import dump
    store=GreenhouseStore(tmp_path/'db');monkeypatch.setattr(app,'store',store)
    now=datetime.now(timezone.utc)
    with store._connect() as conn:
        for farm,plot,limit in [('f','p',1200),(None,None,1500)]:
            row=_valid_policy_row(resource_key(farm,plot));row['max_daily_ml']=limit;cols=list(row)
            conn.execute('INSERT INTO pump_simulation_policies ('+','.join(cols)+') VALUES ('+','.join('?' for _ in cols)+')',tuple(row.values()))
    before=dump(store);block=_mk_block(now,water_source=_tank(now));block.update(simulation=True,simulation_confirmed=True,farm=None,plot=None)
    body={'environment':'open_field','scenario':'monitor_existing_crop','crop':'tomato','farm':'f','plot':'p','irrigation':block}
    with TestClient(app.app) as client:r=client.post('/api/v1/workflow/evaluate',json=body)
    assert r.status_code==200,r.text
    out=r.json()['rule4_independent']; assert out['farm']=='f' and out['plot']=='p',out
    assert out['effective_policy']['max_daily_ml']==1200,out
    assert dump(store)==before and not out['pump_command_sent']


@pytest.mark.parametrize('component',['farm','plot'])
def test_accounting_invalid_scope_uses_existing_422_error_envelope(tmp_path,monkeypatch,component):
    import api.app as app
        # GC-G06-S02 CP00: /api/v1/workflow/evaluate now requires a verified session,
    # a held workflow:evaluate permission and an authorized farm/plot scope. These
    # callers were anonymous only because the route was unclassified; the session is
    # the boundary, not a test convenience.
    from tests.g01_test_support import authenticated_client as TestClient
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation
    from test_f02_b3_2_s3_r2 import dump
    store=GreenhouseStore(tmp_path/'db');monkeypatch.setattr(app,'store',store);monkeypatch.setattr(app,'pump_sim',PumpSimulation(store));before=dump(store)
    with TestClient(app.app,raise_server_exceptions=False) as c:
        r=c.get('/api/v1/pump-simulation/accounting',params={component:' '})
        assert r.status_code==422,r.text
        detail=r.json()['detail']
        if component=='plot':
            # A plot-only scope cannot name a resource: the contract requires the farm,
            # and says so. With the farm supplied, the malformed plot itself is named.
            assert detail=='this route requires an explicit farm scope',detail
            r2=c.get('/api/v1/pump-simulation/accounting',params={'farm':'f','plot':' '})
            assert r2.status_code==422,r2.text
            assert 'plot must be a non-empty string' in r2.json()['detail'],r2.text
        else:
            assert 'must be a non-empty string' in detail and component in detail,detail
    assert dump(store)==before


@pytest.mark.parametrize('root',['request','irrigation','climate_context'])
@pytest.mark.parametrize('field',['farm','plot'])
@pytest.mark.parametrize('invalid',[7,True,[],{},'', '  '])
def test_actual_workflow_rejects_malformed_scope_before_policy_lookup(tmp_path,monkeypatch,root,field,invalid):
    import api.app as app
        # GC-G06-S02 CP00: /api/v1/workflow/evaluate now requires a verified session,
    # a held workflow:evaluate permission and an authorized farm/plot scope. These
    # callers were anonymous only because the route was unclassified; the session is
    # the boundary, not a test convenience.
    from tests.g01_test_support import authenticated_client as TestClient
    from services.persistence import GreenhouseStore
    from test_f02_b3_2_s3_r2 import dump
    store=GreenhouseStore(tmp_path/'db');monkeypatch.setattr(app,'store',store);before=dump(store)
    body={'environment':'open_field','scenario':'monitor_existing_crop','crop':'tomato'}
    if root=='request':body[field]=invalid
    else:body[root]={field:invalid}
    with TestClient(app.app,raise_server_exceptions=False) as client:r=client.post('/api/v1/workflow/evaluate',json=body)
    assert r.status_code==422 and field in r.text,(root,field,invalid,r.status_code,r.text)
    assert dump(store)==before


@pytest.mark.parametrize('nested',[{}, {'farm':None,'plot':None}, {'farm':' F ','plot':' P '}])
def test_scope_resolution_preserves_valid_identity(nested):
    from api.unified_workflow import WorkflowRequest,_resolve_effective_scope
    from services.pump_simulation import resource_key
    item=WorkflowRequest.model_construct(farm=' F ',plot=' P ',irrigation=nested,climate_context=None)
    farm,plot=_resolve_effective_scope(item)
    assert resource_key(farm,plot)==resource_key('f','p')


def test_absent_scope_remains_absent():
    from api.unified_workflow import WorkflowRequest,_resolve_effective_scope
    item=WorkflowRequest.model_construct(farm=None,plot=None,irrigation={},climate_context=None)
    assert _resolve_effective_scope(item)==(None,None)


@pytest.mark.parametrize('route',['create','transition'])
@pytest.mark.parametrize('field',['farm','plot'])
@pytest.mark.parametrize('bad',[7,True,[],{},'', ' '])
def test_pump_rest_rejects_malformed_scope_before_mutation(tmp_path,monkeypatch,route,field,bad):
    import api.app as app
        # GC-G06-S02 CP00: /api/v1/workflow/evaluate now requires a verified session,
    # a held workflow:evaluate permission and an authorized farm/plot scope. These
    # callers were anonymous only because the route was unclassified; the session is
    # the boundary, not a test convenience.
    from tests.g01_test_support import authenticated_client as TestClient
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation
    from test_m3_d_api_integration import _create_body
    from test_f02_b3_2_s3_r2 import dump
    store=GreenhouseStore(tmp_path/'db');monkeypatch.setattr(app,'store',store);monkeypatch.setattr(app,'pump_sim',PumpSimulation(store));before=dump(store)
    if route=='create':path='/api/v1/pump-simulation/operations';body=_create_body()
    else:
        path='/api/v1/pump-simulation/operations/missing/transitions'
        body={'event_id':'test','event_type':'acknowledge','expected_version':1,'simulation':True,'simulation_confirmed':True,'farm':None,'plot':None}
    body[field]=bad
    with TestClient(app.app,raise_server_exceptions=False) as c:r=c.post(path,json=body)
    assert r.status_code==422 and field in r.text,(route,field,bad,r.status_code,r.text)
    assert dump(store)==before
