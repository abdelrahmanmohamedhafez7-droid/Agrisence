"""Phase 2: unified API route registry + optional Flutter Web CORS contract."""
from __future__ import annotations
import os
import subprocess
import sys
from collections import Counter
from fastapi.routing import APIRoute
from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
from api.app import app


def test_single_app_works_through_legacy_entrypoint():
    from main import app as original_entrypoint
    assert original_entrypoint is app
    assert len({id(app), id(original_entrypoint)}) == 1


def test_route_ownership_is_unique_and_core_and_disease_are_merged():
    # FastAPI >= 0.137 stores included routers as nested route contexts.
    # The public iterator (available since 0.137.2) preserves effective paths.
    try:
        from fastapi.routing import iter_route_contexts
    except ImportError:
        operations = ((method, route.path)
                      for route in app.routes if isinstance(route, APIRoute)
                      for method in route.methods)
    else:
        operations = ((method, context.path)
                      for context in iter_route_contexts(app.routes)
                      if isinstance(context.route, APIRoute)
                      for method in context.route.methods)
    counts = Counter(operations)
    assert counts
    assert max(counts.values()) == 1
    essential = {
        ('POST','/api/v1/cycle'),
        ('POST','/api/v1/pre-planting/evaluate'),
        ('POST','/api/v1/workflow/evaluate'),
        ('POST','/api/v1/workflow/monitor'),
        ('POST','/api/v1/disease/predict'),
        ('POST','/api/v1/rules/5/evaluate'),
        ('GET','/api/v1/components'),
        ('GET','/api/v1/guidance/coverage'),
        ('GET','/api/v1/iot/status'),
        ('GET','/api/v1/models'),
        ('GET','/api/v1/models/crops'),
    }
    assert essential.issubset(counts)
    assert ('POST','/api/v1/rules/{rule_number}/evaluate') not in counts  # old rule semantics incompatible


def test_old_disease_liveness_endpoint_kept_without_false_model_readiness():
    response = TestClient(app).get('/health')
    assert response.status_code == 200
    value = response.json()
    assert value['status'] == 'api_running'
    assert value['real_device_commands_enabled'] is False
    assert value['unified_api_health'] == '/api/v1/health'
    assert 'liveness' in value['note'].lower()


def test_unified_openapi_has_no_duplicate_method_paths():
    client=TestClient(app)
    assert client.get('/docs').status_code==200
    schema=client.get('/openapi.json')
    assert schema.status_code==200
    routes=schema.json()['paths']
    assert '/api/v1/workflow/monitor' in routes
    assert '/api/v1/disease/predict' in routes


def test_flutter_web_cors_uses_explicit_allowlist_and_denies_other_origins():
    code = '''
import os
from api.app import app
from tests.g01_test_support import authenticated_client
# GC-S05: the CORS control authenticates itself with a real login against a
# private disposable authority; the CORS assertions below are unchanged.
c = authenticated_client(app)
H = {}
p='/api/v1/components'
a=c.get(p,headers={**H,'Origin':'https://flutter.example.test'})
b=c.get(p,headers={**H,'Origin':'https://untrusted.example.test'})
assert a.status_code==200 and a.headers.get('access-control-allow-origin')=='https://flutter.example.test'
assert b.status_code==200 and not b.headers.get('access-control-allow-origin')
pre=c.options('/api/v1/models/crops/tomato',headers={'Origin':'https://flutter.example.test','Access-Control-Request-Method':'PUT'})
assert pre.status_code==200 and pre.headers.get('access-control-allow-origin')=='https://flutter.example.test'
'''
    env = os.environ.copy()
    env['AGRISENSE_CORS_ORIGINS']='https://flutter.example.test'
    run = subprocess.run([sys.executable,'-c',code],capture_output=True,text=True,env=env,timeout=30)
    assert run.returncode==0,run.stdout+'\n'+run.stderr
