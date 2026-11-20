"""Read-only inference smoke for REAL installed disease weights via M11B route.

No source installation, mock predictor, network, hardware, simulation, or DB writes.
Synthetic images only establish loading/contract, never diagnostic accuracy.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent
SOURCE_HASHES = HERE / 'EXPECTED_M11C_CRITICAL_SHA256.json'


def digest(p: Path) -> str:
    h = hashlib.sha256()
    with p.open('rb') as f:
        for chunk in iter(lambda: f.read(1024*1024), b''):
            h.update(chunk)
    return h.hexdigest()


def load_json(p: Path) -> dict:
    raw = json.loads(p.read_text(encoding='utf-8-sig'))
    if not isinstance(raw, dict):
        raise ValueError('invalid JSON root')
    return raw


def manifest_entries(path: Path) -> dict[str, str]:
    records = {}
    for line in path.read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        parts = line.split(None, 1)
        if len(parts) != 2:
            raise ValueError('invalid project source manifest')
        sha, rel = parts[0].lower(), parts[1].lstrip('*').strip().replace('\\', '/')
        if rel in records:
            raise ValueError('duplicate manifest entry')
        records[rel] = sha
    return records


def verify_read_only_baseline(project: Path, windows: Path, real: Path) -> dict:
    if not project.is_dir() or project.is_symlink():
        raise RuntimeError('project not found or unsafe')
    prev = load_json(windows)
    prev_real = load_json(real)
    if (prev.get('slice') != 'M11C_SCOPED_ADVISORY_DECISION_HISTORY' or
        prev.get('result') != 'PASS' or prev.get('full_test_exit_code') != 0 or
        int(prev.get('pytest_passed') or 0) < 855 or
        prev_real.get('result') != 'PASS' or
        prev_real.get('slice') != 'M11C_PRESERVED_M11B_AND_TEMP_DECISION_AUDIT'):
        raise RuntimeError('accepted M11C evidence invalid')
    expected = load_json(SOURCE_HASHES)
    registered = manifest_entries(project / 'SHA256SUMS.txt')
    checks = {}
    root = project.resolve()
    for rel, sha in expected.items():
        path = project / rel
        checks[rel] = (path.is_file() and not path.is_symlink() and
                       path.resolve().is_relative_to(root) and
                       digest(path) == sha and registered.get(rel) == sha)
    if not all(checks.values()):
        raise RuntimeError('M11C SHA mismatch: ' + ', '.join(k for k,v in checks.items() if not v))
    app_text = (project / 'api/app.py').read_text(encoding='utf-8')
    if ('iot_adapter = DisabledESP32Adapter()' not in app_text or
        'app.include_router(scoped_journey_disease_m11b_router)' not in app_text or
        'app.include_router(scoped_decision_history_m11c_router)' not in app_text):
        raise RuntimeError('unsafe or unexpected application routing')
    return checks


def synthetic_leaf_bytes() -> bytes:
    """Deliberately synthetic and not for disease correctness testing."""
    from PIL import Image, ImageDraw
    img = Image.new('RGB', (512, 512), (231, 231, 222))
    draw = ImageDraw.Draw(img)
    draw.ellipse((76, 40, 446, 469), fill=(68, 142, 65))
    draw.line((261, 438, 261, 65), fill=(165, 205, 143), width=5)
    for i in range(6):
        y = 100 + i*53
        draw.line((261, y+31, 130, y-19), fill=(164, 208, 140), width=3)
        draw.line((261, y+31, 385, y-19), fill=(164, 208, 140), width=3)
    out = io.BytesIO()
    img.save(out, format='PNG')
    return out.getvalue()


def image_input(path: Path | None):
    if path is None:
        return ('synthetic_non_diagnostic_png', synthetic_leaf_bytes(), 'leaf_fixture.png', 'image/png')
    p = path.resolve(strict=True)
    if not p.is_file() or p.stat().st_size > 20 * 1024 * 1024:
        raise ValueError('image missing or over 20 MiB')
    suff=p.suffix.lower()
    if suff not in {'.jpg','.jpeg','.png','.webp'}:
        raise ValueError('only jpg/jpeg/png/webp supported')
    return ('user_provided_leaf_image', p.read_bytes(), 'leaf'+suff, {
        '.jpg':'image/jpeg','.jpeg':'image/jpeg','.png':'image/png','.webp':'image/webp'}[suff])


def compact_model_result(data: dict, crop: str, kind: str) -> dict:
    prediction = data.get('disease_monitoring',{}).get('prediction',{})
    rule5 = data.get('rules',{}).get('rule5',{})
    details = rule5.get('details',{})
    safety = data.get('safety',{})
    sflags = ('planting_authorized','irrigation_authorized','physical_command_sent',
              'simulation_command_sent','hardware_used','decision_persisted',
              'real_simulator_executed','disease_treatment_authorized')
    positive_safety = [key for key in sflags if safety.get(key) is not False]
    ok = (data.get('scope',{}).get('crop_id') == crop and prediction.get('crop_type') == crop
          and data.get('disease_model_inference_reused') is True
          and isinstance(prediction.get('status'), str)
          and isinstance(rule5.get('status'), str)
          and details.get('automatic_treatment') is False
          and not positive_safety
          and details.get('pesticide_use_authorized') is not True)
    return {
        'crop': crop, 'input_kind':kind,
        'result':'PASS' if ok else 'FAIL',
        'prediction_status':prediction.get('status'),
        'model_registry_key':prediction.get('model_registry_key'),
        'model_version':prediction.get('model_version'),
        'rule5_status':rule5.get('status'),
        'safety_contract_passed':not positive_safety,
        'image_bytes_retained_in_evidence':False,
        'diagnostic_accuracy_verified':False,
    }


def smoke_case(client, crop: str, path: Path | None) -> dict:
    kind, body, fname, mimetype = image_input(path)
    request_data = {
        'scope':{'farm_id':'m11d-test-farm','plot_id':'m11d-test-plot',
                 'crop_id':crop,'device_id':'m11d-test-device', 'session_id':'m11d-test-session'},
        'workflow':{'environment':'open_field','scenario':'monitor_existing_crop',
                    'crop':crop,'weather':{'air_temperature':25, 'air_humidity':60}},
    }
    r=client.post('/api/v2/workflow/scoped/decision-bundle-with-image',
        data={'request_json':json.dumps(request_data)},
        files={'file':(fname,body,mimetype)})
    if r.status_code != 200:
        detail = (r.json().get('detail',{}) if r.headers.get('content-type','').startswith('application/json') else {})
        if not isinstance(detail, dict): detail={'code':str(detail)[:150]}
        return {'crop':crop,'input_kind':kind,'result':'FAIL','http_status':r.status_code,
                'reason_code':str(detail.get('code') or 'inference_route_error')[:120],
                'image_bytes_retained_in_evidence':False,'diagnostic_accuracy_verified':False}
    result=compact_model_result(r.json(),crop,kind)
    result['http_status']=200
    return result


def main() -> int:
    p=argparse.ArgumentParser()
    for key in ('project','prior-windows','prior-real','output'):
        p.add_argument('--'+key, type=Path, required=True)
    p.add_argument('--cucumber-image',type=Path)
    p.add_argument('--tomato-image',type=Path)
    a=p.parse_args()
    if a.output.exists():
        print('BLOCKED: output evidence already exists; no overwrite',flush=True)
        return 2
    result={'gate':'GATE04_IMPLEMENTATION', 'slice':'M11D_READ_ONLY_REAL_DISEASE_WEIGHTS_SMOKE',
        'verified_at_utc':datetime.now(timezone.utc).isoformat(),
        'status':'NOT_RUN','prior_m11c_accepted':False,
        'no_project_source_changes':True,'no_project_db_writes':True,
        'no_weather_network_calls':True,'no_hardware_or_simulator':True,
        'real_disease_predictor_mocked':False,
        'input_is_synthetic_if_not_supplied':True,
        'accuracy_or_agronomic_approval_claimed':False,'results':{}}
    try:
        checks=verify_read_only_baseline(a.project,a.prior_windows,a.prior_real)
        result['prior_m11c_accepted']=True
        result['source_hash_checks_passed']=len(checks)
        if not (a.project/'config/model_config.json').is_file():
            raise RuntimeError('full disease runtime config missing in Windows project')
        # Local-only opt-in before importing API. No telemetry or external weather.
        for key in ('AGRISENSE_ENABLE_M10B_SIM_ACK','AGRISENSE_ENABLE_M10C_VIRTUAL_FIXTURE',
                    'AGRISENSE_ENABLE_M10A_SCOPED_HISTORY','AGRISENSE_ENABLE_M10E_LIFECYCLE_AUDIT',
                    'AGRISENSE_ENABLE_M11C_DECISION_HISTORY'):
            os.environ.pop(key,None)
        os.environ['AGRISENSE_ENABLE_DEV_SCOPED_V2']='1'
        os.environ['AGRISENSE_ENABLE_M11A_JOURNEY_BUNDLE']='1'
        os.environ['AGRISENSE_ENABLE_M11B_DISEASE_BUNDLE']='1'
        sys.dont_write_bytecode = True
        # api.app initializes GreenhouseStore at import. Keep its SQLite file
        # outside the project, even if the request performs no DB writes.
        scratch = Path(tempfile.mkdtemp(prefix='agrisense_m11d_readonly_'))
        os.environ['AGRISENSE_DB_PATH'] = str(scratch / 'api_import_state.sqlite3')
        result['sqlite_initialization_redirected_to_os_temp'] = True
        sys.path.insert(0,str(a.project))
        os.chdir(a.project)
        from fastapi.testclient import TestClient
        from api.app import app
        import agrisense.api as disease_api
        if not callable(getattr(disease_api,'predict',None)):
            raise RuntimeError('real disease predictor unavailable')
        with TestClient(app) as client:
            for crop, image in [('cucumber',a.cucumber_image),('tomato',a.tomato_image)]:
                try:
                    case=smoke_case(client,crop,image)
                except Exception as exc:
                    case={'crop':crop,'result':'FAIL','error_type':type(exc).__name__,
                          'error_code':'real_inference_exception','diagnostic_accuracy_verified':False}
                result['results'][crop]=case
                print(f"{crop}: {case['result']}  {case.get('prediction_status',case.get('reason_code',''))}",flush=True)
        result['status']='PASS' if all(z.get('result')=='PASS' for z in result['results'].values()) and len(result['results'])==2 else 'FAIL'
    except Exception as exc:
        result['status']='FAIL'
        result['failure']={'code':'preflight_or_runtime_failure','exception_type':type(exc).__name__,
                           'message':str(exc)[:350]}
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with a.output.open('x',encoding='utf-8') as f:
        json.dump(result,f,indent=2,ensure_ascii=False)
        f.write('\n')
    print('GATE04 M11D REAL DISEASE WEIGHTS SMOKE: '+result['status'])
    print('EVIDENCE: '+str(a.output))
    return 0 if result['status']=='PASS' else 1

if __name__=='__main__':
    raise SystemExit(main())
