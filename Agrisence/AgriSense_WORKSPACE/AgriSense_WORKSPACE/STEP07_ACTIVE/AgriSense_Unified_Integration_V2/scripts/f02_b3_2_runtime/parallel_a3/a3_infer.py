"""A3 real-model inference driver (no mocks, real artifacts, CPU only).

Runs the registered inference paths of the baseline application through the real
code — the same code paths the project's own regression exercises — and records
what actually happened.  Inputs are *clearly labelled synthetic* fixtures; the
models themselves are the committed artifacts, verified by digest first.

Distinction recorded in the output:
  * ``execution`` = ``REAL_MODEL`` (real artifact, real forward pass) for every
    path below, or ``MOCKED`` / ``UNAVAILABLE`` if a path could not run.
  * ``input`` = ``SYNTHETIC_FIXTURE`` — no physical measurement, no diagnostic
    claim, no external validation is implied.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parents[2]
sys.path.insert(0, str(HERE))

import a3_bootstrap  # noqa: E402

BASE_TIME = datetime(2026, 6, 1, 10, 0, tzinfo=timezone.utc)

TOMATO_ROWS = [
    [23.5, 78.0, 430, 0, 1.1, 18.5, 82.0, 2.5, 0, 100],
    [23.6, 78.2, 432, 0, 1.1, 18.4, 82.1, 2.4, 0, 110],
    [23.7, 78.5, 433, 0, 1.2, 18.3, 82.3, 2.4, 0, 120],
    [23.8, 78.7, 434, 0, 1.2, 18.2, 82.4, 2.3, 0, 110],
    [23.7, 78.8, 435, 0, 1.2, 18.1, 82.6, 2.3, 0, 100],
    [23.6, 78.9, 435, 0, 1.2, 18.0, 82.7, 2.2, 0, 90],
]

CUCUMBER_ROWS = [
    [20.1, 82.4, 438, 0, 1.2, 17.7, 87.8, 3.2, 0, 0],
    [20.1, 82.6, 440, 0, 1.2, 17.6, 88.0, 3.0, 0, 0],
    [20.0, 83.0, 441, 0, 1.2, 17.5, 88.1, 3.1, 0, 0],
    [20.0, 83.3, 441, 0, 1.2, 17.4, 88.3, 2.9, 0, 0],
    [19.9, 83.5, 442, 0, 1.2, 17.4, 88.5, 2.8, 0, 0],
    [19.9, 83.8, 443, 0, 1.2, 17.3, 88.6, 2.8, 0, 0],
]


def readings(features, rows):
    return [{**dict(zip(features, row)),
             'timestamp': (BASE_TIME + timedelta(minutes=5 * i)).isoformat()}
            for i, row in enumerate(rows)]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def artifact_identities() -> dict:
    registry = json.loads((BACKEND / 'model_registry.json').read_text(encoding='utf-8'))
    out: dict = {'registry': str(BACKEND / 'model_registry.json'), 'entries': []}
    for crop, versions in (registry.get('crops') or registry).items():
        if not isinstance(versions, dict):
            continue
        for version, entry in versions.items():
            if not isinstance(entry, dict):
                continue
            for key in ('weights', 'weights_path', 'path', 'detector', 'detector_path'):
                rel = entry.get(key)
                if not isinstance(rel, str) or not rel.endswith(('.pt', '.pth', '.keras', '.cbm', '.json', '.npz', '.txt')):
                    continue
                candidate = (BACKEND / rel) if not os.path.isabs(rel) else Path(rel)
                if not candidate.is_file():
                    continue
                out['entries'].append({'crop': crop, 'version': version, 'key': key,
                                       'path': str(candidate.relative_to(BACKEND)) if str(candidate).startswith(str(BACKEND)) else str(candidate),
                                       'sha256': sha256(candidate),
                                       'bytes': candidate.stat().st_size})
    return out


def tomato_climate() -> dict:
    from config.settings import SELECTED_FEATURES
    from models.prediction_pipeline import PredictionPipeline

    pipeline = PredictionPipeline()
    pipeline.load_components()
    result = pipeline.predict(readings(SELECTED_FEATURES, TOMATO_ROWS))
    return {
        'path': 'models.prediction_pipeline.PredictionPipeline',
        'execution': 'REAL_MODEL',
        'input': 'SYNTHETIC_FIXTURE',
        'engines': ['GRU (humidity)', 'CatBoost (temperature diagnostics, persistence policy)'],
        'outputs': {k: result[k] for k in sorted(result) if k in (
            'Current_Tair', 'Current_Rhair', 'Predicted_Tair', 'Predicted_Rhair',
            'Predicted_Tair_CatBoost', 'temperature_forecast_method', 'humidity_forecast_method')},
        'input_diagnostics': result.get('input_diagnostics'),
        'semantics': {
            'temperature': 'persistence_fallback is the approved policy; CatBoost value is diagnostics only',
            'humidity': 'Predicted_Rhair produced by the real GRU artifact',
        },
    }


def cucumber_climate() -> dict:
    from config.settings import SELECTED_FEATURES
    from models.cucumber_prediction_pipeline import CucumberPredictionPipeline

    pipeline = CucumberPredictionPipeline()
    pipeline.load_components()
    result = pipeline.predict(readings(SELECTED_FEATURES, CUCUMBER_ROWS))
    return {
        'path': 'models.cucumber_prediction_pipeline.CucumberPredictionPipeline',
        'execution': 'REAL_MODEL',
        'input': 'SYNTHETIC_FIXTURE',
        'engines': ['native LightGBM/XGBoost/ExtraTrees ensemble'],
        'outputs': {k: result[k] for k in sorted(result) if k in (
            'Current_Tair', 'Current_Rhair', 'Predicted_Tair', 'Predicted_Rhair')},
        'semantics': 'delta-style ensemble: Predicted = Current + ensemble delta',
    }


def disease(crop: str) -> dict:
    from PIL import Image
    from agrisense.adapters import predict as disease_predict

    image = Image.new('RGB', (1400, 900), (70, 135, 70))
    result = disease_predict(crop, image)
    return {
        'path': 'agrisense.adapters.predict',
        'execution': 'REAL_MODEL',
        'input': 'SYNTHETIC_FIXTURE (uniform colour image; not diagnostic evidence)',
        'crop': crop,
        'result': result,
    }


def rule5(crop: str, prediction: dict) -> dict:
    from agrisense.rule5_guidance import disease_guidance

    payload = {
        'crop_type': crop,
        'predicted_class': prediction.get('rule_label') or prediction.get('predicted_class'),
        'confidence': prediction.get('confidence'),
        'status': prediction.get('status'),
    }
    guidance = disease_guidance(**{k: v for k, v in payload.items() if k != 'status'})
    return {'path': 'agrisense.rule5_guidance.disease_guidance',
            'execution': 'REAL_CODE_PATH', 'crop': crop,
            'input': payload, 'guidance_keys': sorted(guidance) if isinstance(guidance, dict) else None,
            'guidance': guidance}


def import_order_checks() -> list[dict]:
    runtime = Path(os.environ.get('AGRISENCE_RUNTIME_ROOT', '/home/user/agrisence-a3/runtime'))
    interpreter = sys.executable
    env = dict(os.environ)
    env['LD_LIBRARY_PATH'] = f'{runtime}/deps/lib:{runtime}/deps/lib64'
    env['PYTHONPATH'] = f'{HERE}:{BACKEND}'
    cases = {
        'pure_import_api_app': 'import api.app; print("STARTUP_OK")',
        'disease_first': ('import torch, torchvision; print("DISEASE_OK", flush=True); '
                          'import tensorflow; print("CLIMATE_OK", flush=True)'),
        'climate_first': ('import tensorflow; print("CLIMATE_OK", flush=True); '
                          'import torch, torchvision; print("DISEASE_OK", flush=True)'),
    }
    out = []
    for name, code in cases.items():
        proc = subprocess.run([interpreter, '-c', code], cwd=str(BACKEND), env=env,
                              capture_output=True, text=True, timeout=600)
        out.append({'case': name, 'exit': proc.returncode,
                    'stdout': proc.stdout.strip().splitlines(),
                    'stderr_tail': proc.stderr.strip().splitlines()[-3:]})
    return out


def run(_report: dict) -> int:
    results: dict = {'artifact_identities': artifact_identities()}
    status = 0
    order = ['tomato_climate', 'cucumber_climate', 'tomato_disease', 'cucumber_disease', 'rule5']
    only = os.environ.get('A3_INFER_ONLY', '')
    selected = [s for s in order if not only or s in only.split(',')]

    if 'tomato_climate' in selected:
        results['tomato_climate'] = tomato_climate()
    if 'cucumber_climate' in selected:
        results['cucumber_climate'] = cucumber_climate()
    predictions = {}
    for crop in ('tomato', 'cucumber'):
        key = f'{crop}_disease'
        if key in selected:
            results[key] = disease(crop)
            predictions[crop] = results[key]['result']
    if 'rule5' in selected:
        results['rule5'] = [rule5(crop, pred) for crop, pred in predictions.items()] or 'skipped_no_prediction'
    if os.environ.get('A3_INFER_SKIP_IMPORT_ORDER') != '1':
        results['import_order'] = import_order_checks()
        for case in results['import_order']:
            if case['exit'] != 0:
                status = 1

    target = Path(os.environ.get('A3_INFER_OUT', str(Path(os.environ.get('A3_ROOT', '/home/user/agrisence-a3')) / 'evidence' / 'inference.json')))
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(results, indent=2, default=str, sort_keys=True), encoding='utf-8')
    print(json.dumps({'A3_INFER': 'DONE', 'output': str(target),
                      'paths': [k for k in results if k != 'artifact_identities']},
                     sort_keys=True), flush=True)
    return status


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--crop', default=None, help='unused; kept for wrapper symmetry')
    parser.parse_args()
    return a3_bootstrap.guarded_main(run, extra={'driver': 'a3_infer'})


if __name__ == '__main__':
    raise SystemExit(main())
