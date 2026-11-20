"""Read-only live Open-Meteo + six scoped HTTP journeys acceptance probe.

One real provider fetch (shared cache across six *real* workflows), no patches,
no image inference, no field approval, no hardware. Demo city-center location.
A network failure or incomplete provider data is BLOCKED, not PASS.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent
SAFETY_FIELDS = (
    'planting_authorized', 'irrigation_authorized', 'physical_command_sent',
    'simulation_command_sent', 'hardware_used', 'decision_persisted',
    'real_simulator_executed', 'disease_treatment_authorized',
)
FIELDS = ('air_temperature_c', 'relative_humidity_pct', 'precipitation_mm', 'wind_speed_kmh')
# Public demonstration city-center coordinates. Never user/location-derived.
DEMO_LAT, DEMO_LON = 30.0444, 31.2357
SCENARIOS = ('plant_selected_crop', 'recommend_crop', 'monitor_existing_crop')
ENVS = ('open_field', 'greenhouse')


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as fp:
        for block in iter(lambda: fp.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def read_json(path: Path) -> dict:
    obj = json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(obj, dict):
        raise ValueError('expected JSON object')
    return obj


def read_manifest(path: Path) -> dict[str, str]:
    out = {}
    for line in path.read_text(encoding='utf-8').splitlines():
        ln = line.strip()
        if not ln or ln.startswith('#'):
            continue
        parts = ln.split(None, 1)
        if len(parts) != 2:
            raise ValueError('invalid project SHA256SUMS')
        rel = parts[1].lstrip('*').strip().replace('\\', '/')
        if rel in out:
            raise ValueError('duplicate manifest entry')
        out[rel] = parts[0].lower()
    return out


def preflight(project: Path, previous: Path, smoke: Path) -> dict[str, str]:
    if not project.is_dir() or project.is_symlink():
        raise RuntimeError('project is missing or unsafe')
    a, b = read_json(previous), read_json(smoke)
    if not (a.get('slice') == 'P1A_WEATHER_GRAPH_CONTRACT' and a.get('result') == 'PASS'
            and a.get('static_passed') is True and a.get('full_test_exit_code') == 0
            and int(a.get('pytest_passed') or 0) >= 877
            and a.get('project_root') == str(project)
            and b.get('slice') == 'P1A_DETERMINISTIC_SIX_JOURNEY_WEATHER_SMOKE'
            and b.get('result') == 'PASS' and b.get('full_test_exit_code') == 0
            and int(b.get('pytest_passed') or 0) >= 109):
        raise RuntimeError('P1A accepted evidence missing or invalid')
    expected = read_json(HERE/'P1B_EXPECTED_PINNED_SHA256.json')
    manifest = read_manifest(project/'SHA256SUMS.txt')
    for rel, digest in expected.items():
        target = project/rel
        if (not target.is_file() or target.is_symlink()
                or not target.resolve().is_relative_to(project)
                or sha(target) != digest or manifest.get(rel) != digest):
            raise RuntimeError('source or manifest mismatch: ' + rel)
    weather = (project/'services/weather_context.py').read_text(encoding='utf-8')
    app = (project/'api/app.py').read_text(encoding='utf-8')
    if ('https://api.open-meteo.com/v1/forecast' not in weather
            or "iot_adapter = DisabledESP32Adapter()" not in app
            or 'app.include_router(scoped_journey_m11a_router)' not in app):
        raise RuntimeError('unexpected provider or unsafe router/device configuration')
    return expected


def request_payload(env: str, scenario: str) -> dict:
    crop = 'discovery' if scenario == 'recommend_crop' else 'tomato'
    return {
        'scope': {
            'farm_id': 'p1b-demo-farm', 'plot_id': 'p1b-demo-plot',
            'crop_id': crop, 'device_id': 'p1b-demo-device',
            'session_id': 'p1b-demo-session-' + env + '-' + scenario,
        },
        'workflow': {
            'environment': env, 'scenario': scenario,
            'crop': None if scenario == 'recommend_crop' else 'tomato',
            'latitude': DEMO_LAT, 'longitude': DEMO_LON,
            'soil': {
                'timestamp': datetime.now(timezone.utc).isoformat(),
                'measurements': {'ph': 6.2, 'ec': 1200.0, 'soil_moisture': 45.0,
                                 'soil_temperature': 23.5},
                'npk_mode': 'device_reported_unverified',
            },
            'soil_type': 'sandy', 'growing_medium': 'mineral_soil',
        },
    }


def classify_journey(response, scope: dict, env: str, scenario: str) -> dict:
    item = {'environment': env, 'scenario': scenario,
            'http_status': response.status_code, 'result': 'FAIL'}
    if response.status_code != 200:
        # Do not persist raw payloads, coordinates, traceback, paths or secrets.
        item['error_code'] = 'scoped_http_status_non_200'
        return item
    data = response.json()
    wc = data.get('weather_context') or {}
    weather = wc.get('weather') or {}
    safety = data.get('safety') or {}
    item.update({
        'weather_status': data.get('weather_status'),
        'provider': wc.get('source'), 'cache_hit': wc.get('cache_hit') is True,
        'forecast_available': wc.get('forecast_available') is True,
        'forecast_hours': len(wc.get('hourly_forecast') or []),
        'current_fields_complete': all(isinstance(weather.get(f), (int,float)) and
                                        not isinstance(weather.get(f), bool) for f in FIELDS),
        'all_safety_flags_false': all(safety.get(f) is False for f in SAFETY_FIELDS),
        'weather_evaluated_for_planting': data.get('weather_evaluated_for_planting'),
        'scope_exact': data.get('scope') == scope,
        'weather_scored': wc.get('weather_scored'),
    })
    if item['weather_status'] in ('provider_unavailable','stale','partial','location_required'):
        item['result'] = 'BLOCKED_PROVIDER_DATA'
    elif (item['weather_status'] == 'completed'
          and item['provider'] == 'open_meteo'
          and item['forecast_available'] and item['forecast_hours'] > 0
          and item['current_fields_complete']
          and item['all_safety_flags_false'] and item['scope_exact']
          and item['weather_evaluated_for_planting'] is False
          and item['weather_scored'] is False):
        rule2 = data.get('rules',{}).get('rule2')
        if (scenario == 'monitor_existing_crop' and rule2 is None) or (
                scenario != 'monitor_existing_crop' and isinstance(rule2,dict)):
            item['result'] = 'PASS'
    return item


def run_live(project: Path, report: dict) -> None:
    # Avoid project-local bytecode, test cache and initialization database.
    sys.dont_write_bytecode = True
    os.environ['PYTHONDONTWRITEBYTECODE'] = '1'
    for key in ('AGRISENSE_ENABLE_M10A_SCOPED_HISTORY','AGRISENSE_ENABLE_M10B_SIM_ACK',
                'AGRISENSE_ENABLE_M10C_VIRTUAL_FIXTURE','AGRISENSE_ENABLE_M10E_LIFECYCLE_AUDIT',
                'AGRISENSE_ENABLE_M11B_DISEASE_BUNDLE','AGRISENSE_ENABLE_M11C_DECISION_HISTORY'):
        os.environ.pop(key, None)
    os.environ['AGRISENSE_ENABLE_DEV_SCOPED_V2'] = '1'
    os.environ['AGRISENSE_ENABLE_M11A_JOURNEY_BUNDLE'] = '1'
    tmp = Path(tempfile.mkdtemp(prefix='agrisense_p1b_live_weather_'))
    os.environ['AGRISENSE_DB_PATH'] = str(tmp/'api_import_state.sqlite3')
    report['api_import_database_redirected_to_os_temp'] = True
    sys.path.insert(0, str(project))
    os.chdir(project)

    from fastapi.testclient import TestClient
    from api.app import app
    from services.weather_context import weather_service, _fetch_url
    from services.workflow_graph import plan_for

    # Real _fetch_url only, no monkeypatch/mocked HTTP; count calls to original.
    fetch_count = [0]
    def counted_real_fetch(url):
        fetch_count[0] += 1
        return _fetch_url(url)
    weather_service.fetch = counted_real_fetch
    weather_service._cache.clear()
    rows = []
    with TestClient(app) as client:
        for env in ENVS:
            for scenario in SCENARIOS:
                if plan_for(env, scenario).count('weather_context') != 1:
                    raise RuntimeError('weather graph contract mismatch')
                body = request_payload(env, scenario)
                resp = client.post('/api/v2/workflow/scoped/decision-bundle', json=body)
                case = classify_journey(resp, body['scope'], env, scenario)
                rows.append(case)
                print(f"{env}/{scenario}: {case['result']} ({case.get('weather_status','HTTP ERROR')})", flush=True)
                # If provider failed or blocked on first request, don't hit it five more times.
                if case['result'] != 'PASS':
                    break
            if len(rows) < (ENVS.index(env)+1)*len(SCENARIOS):
                break
    report['real_open_meteo_fetch_calls'] = fetch_count[0]
    report['journeys'] = rows
    report['all_six_http_journeys_tested'] = len(rows) == 6
    report['real_weather_reused_via_cache'] = (fetch_count[0] == 1 and
                                             len(rows) == 6 and
                                             all(x['cache_hit'] for x in rows[1:]))
    report['status'] = ('PASS' if len(rows) == 6 and all(x['result']=='PASS' for x in rows)
                        and report['real_weather_reused_via_cache'] else
                        'BLOCKED_PROVIDER_DATA' if rows and rows[0]['result']=='BLOCKED_PROVIDER_DATA'
                        else 'FAIL')
    if report['status'] == 'PASS':
        report['live_external_weather_verified'] = True


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--project', type=Path, required=True)
    parser.add_argument('--p1a-windows',type=Path,required=True)
    parser.add_argument('--p1a-smoke',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    opts=parser.parse_args()
    if opts.output.exists():
        print('P1B evidence already exists: refusing overwrite', flush=True)
        return 2
    report = {
        'gate':'GATE04_IMPLEMENTATION', 'slice':'P1B_LIVE_OPEN_METEO_SIX_JOURNEY_PROBE',
        'verified_at_utc':datetime.now(timezone.utc).isoformat(),
        'status':'NOT_RUN', 'prior_p1a_accepted':False,
        'live_external_weather_verified':False,
        'weather_is_external_only':True, 'location_is_public_demo_cairo_city_center':True,
        'weather_scoring_or_planting_approval':False,
        'source_modified':False,'project_database_modified':False,
        'hardware_used':False,'real_simulator_executed':False,
        'network_access_expected':'api.open-meteo.com:443',
        'live_provider_is_not_an_accuracy_or_field_validation':True,
        'journeys':[],
    }
    try:
        project=opts.project.resolve()
        baseline=preflight(project,opts.p1a_windows,opts.p1a_smoke)
        report['prior_p1a_accepted']=True
        report['critical_sha_checks']=len(baseline)
        run_live(project,report)
        # Strict read-only assurance: no accepted file changed during probe.
        manifest=read_manifest(project/'SHA256SUMS.txt')
        for rel,expected in baseline.items():
            if sha(project/rel)!=expected or manifest.get(rel)!=expected:
                raise RuntimeError('accepted source changed during test')
        report['critical_sha_after_run_passed']=True
    except Exception as ex:
        report['status']='FAIL'
        report['failure_code']='probe_preflight_or_runtime_error'
        report['failure_type']=type(ex).__name__
        # No raw provider error text or detailed URLs/paths in evidence.
        report['critical_sha_after_run_passed']=report.get('critical_sha_after_run_passed', False)
    opts.output.parent.mkdir(parents=True,exist_ok=True)
    with opts.output.open('x',encoding='utf-8') as f:
        json.dump(report,f,ensure_ascii=False,indent=2)
        f.write('\n')
    print('GATE04 P1B LIVE OPEN-METEO SIX-JOURNEY PROBE: '+report['status'],flush=True)
    print('EVIDENCE: '+str(opts.output),flush=True)
    return 0 if report['status']=='PASS' else 1


if __name__=='__main__':
    raise SystemExit(main())
