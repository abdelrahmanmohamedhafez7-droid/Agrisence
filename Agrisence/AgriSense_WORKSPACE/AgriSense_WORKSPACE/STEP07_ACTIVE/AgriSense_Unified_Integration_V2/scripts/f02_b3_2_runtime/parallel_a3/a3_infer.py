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
import shutil
import subprocess
import sys
import tempfile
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
    """Digest every registered artifact that the inference paths actually load."""
    registry = json.loads((BACKEND / 'model_registry.json').read_text(encoding='utf-8'))
    out: dict = {'registry': 'model_registry.json',
                 'registry_sha256': sha256(BACKEND / 'model_registry.json'),
                 'entries': []}

    def add(rel: str, *, declared: str | None, source: str, crop: str, version: str, key: str) -> None:
        path = (BACKEND / rel) if not os.path.isabs(rel) else Path(rel)
        if not path.is_file():
            out['entries'].append({'crop': crop, 'version': version, 'key': key,
                                   'path': rel, 'status': 'MISSING'})
            return
        digest = sha256(path)
        out['entries'].append({
            'crop': crop, 'version': version, 'key': key, 'path': rel,
            'bytes': path.stat().st_size, 'sha256': digest,
            'declared_sha256': declared, 'source_of_truth': source,
            'matches_declared': (declared is None or digest == declared),
            'status': 'PRESENT' if (declared is None or digest == declared) else 'DIGEST_MISMATCH'})

    for crop, versions in (registry.get('models') or {}).items():
        for version, entry in versions.items():
            if not isinstance(entry, dict):
                continue
            for key in ('weights', 'detector'):
                rel = entry.get(key)
                if isinstance(rel, str):
                    add(rel, declared=entry.get(f'{key}_sha256'),
                        source='model_registry.json', crop=crop, version=version, key=key)

    # Tomato climate artifacts: the recorded identities live in
    # docs/M3/M3_B_RUNTIME_REPRODUCIBILITY.md §2 (there is no config/metadata.json
    # in the baseline tree), so the digests are compared against that record.
    tomato_recorded = {
        'catboost_tair.cbm': '1cc640fea649daa8c4d90cd907f8c3a3c862d2fdf3b51741ca8958baef523cb8',
        'gru_model.keras': 'b885b95e0aee1ccc5caca474d0e529156889c5f14de1891f4c2e14334153e142',
        'feature_scaler.json': 'b81d0223989c2941ac89632b650f2b8dfd15101aefa442dbbc22d74ad6a0f7d5',
        'target_scaler.json': '1338f8eaaa9b96a8e80d51b896841cc1ee2a0e8331dfe1099fd30e1f18aabb7b',
        'metadata.json': '92f504424737647fd176aa15be4c8affa2db2c22777122953f65b1ac46bc737b',
    }
    for name, declared in tomato_recorded.items():
        add(f'artifacts/{name}', declared=declared,
            source='docs/M3/M3_B_RUNTIME_REPRODUCIBILITY.md', crop='tomato',
            version='v1', key=name)

    manifest_path = BACKEND / 'artifacts' / 'cucumber_ensemble_manifest.json'
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        out['cucumber_manifest_sha256'] = sha256(manifest_path)
        for target, spec in (manifest.get('targets') or {}).items():
            if not isinstance(spec, dict):
                continue
            for engine in ('lightgbm', 'xgboost', 'extratrees'):
                rel_file = spec.get(engine)
                if isinstance(rel_file, str):
                    add(f'artifacts/cucumber_models/{rel_file}', declared=None,
                        source='artifacts/cucumber_ensemble_manifest.json',
                        crop='cucumber', version='v1', key=f'{target}_{engine}')

    out['summary'] = {
        'total': len(out['entries']),
        'present': sum(1 for e in out['entries'] if e.get('status') == 'PRESENT'),
        'missing': sum(1 for e in out['entries'] if e.get('status') == 'MISSING'),
        'digest_mismatch': sum(1 for e in out['entries'] if e.get('status') == 'DIGEST_MISMATCH'),
    }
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
    """Existing Rule 5 guidance through the application's own bridge.

    ``api/app.py::evaluate_disease_rule_only`` calls
    ``agrisense.rules_bridge.evaluate_rule(5, payload)``; this driver calls the
    same supported entry point with the real prediction produced above.  (The
    *direct* ``agrisense.rule5_guidance`` import is not a supported path on its
    own: that module is loaded after ``rules_bridge`` puts the vendored rules
    directory on ``sys.path``.)
    """
    from agrisense.rules_bridge import evaluate_rule

    payload = {
        'crop_type': crop,
        'setting': 'greenhouse',
        'stage': 'vegetative',
        'now': datetime.now(timezone.utc).isoformat(),
        'readings': {'air_rh': {'value': 78.0, 'unit': '%', 'source': 'simulation'}},
        'prediction': {
            'predicted_class': prediction.get('predicted_class'),
            'confidence': float(prediction.get('confidence') or 0.0),
            'status': prediction.get('status'),
            'model_registry_key': prediction.get('model_registry_key'),
            'model_version': prediction.get('model_version'),
        },
    }
    guidance = evaluate_rule(5, payload)
    return {'path': 'agrisense.rules_bridge.evaluate_rule(5, ...)',
            'execution': 'REAL_CODE_PATH', 'crop': crop,
            'input': payload,
            'rule': guidance.get('rule') if isinstance(guidance, dict) else None,
            'guidance': guidance}




def import_order_checks() -> list[dict]:
    """Real import-order proofs, each in its own startup-suppressed process.

    R1/F03: these are application-capable children, so they go through the same
    verified launcher as everything else — never a bare ``python -c`` with an
    implicit ``sys.path`` and no gate.
    """
    runtime = Path(os.environ.get('AGRISENCE_RUNTIME_ROOT', '/home/user/agrisence-a3/runtime'))
    interpreter = sys.executable
    launcher = HERE / 'a3_launch.py'
    env = dict(os.environ)
    env['LD_LIBRARY_PATH'] = f'{runtime}/deps/lib:{runtime}/deps/lib64'
    env.pop('PYTHONPATH', None)
    cases = {
        'pure_import_api_app': ('import api.app', None),
        'disease_first': ('torch, torchvision', 'tensorflow'),
        'climate_first': ('tensorflow', 'torch'),
    }
    out = []
    for name, spec in cases.items():
        if name == 'pure_import_api_app':
            body = 'import api.app\nprint("STARTUP_OK", flush=True)\n'
        elif name == 'disease_first':
            body = ('import torch, torchvision\nprint("DISEASE_OK", flush=True)\n'
                    'import tensorflow\nprint("CLIMATE_OK", flush=True)\n'
                    'import api.app\nprint("STARTUP_OK", flush=True)\n')
        else:
            body = ('import tensorflow\nprint("CLIMATE_OK", flush=True)\n'
                    'import torch, torchvision\nprint("DISEASE_OK", flush=True)\n'
                    'import api.app\nprint("STARTUP_OK", flush=True)\n')
        # generated probe scripts live in the A3 runtime root, never in the checkout
        target = Path(os.environ.get('A3_ROOT', '/home/user/agrisence-a3')) / 'tmp' / \
            f'import-order-{name}.py'
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding='utf-8')
        argv = [interpreter, '-E', '-s', '-S', '-B', str(launcher),
                '--mode', 'script', '--', str(target)]
        # Each probe is an independent application-capable process, so it gets its
        # own fresh disposable assignment (the same rule the wrapper applies): the
        # parent's database already exists and reusing it would be refused.
        assigned = Path(tempfile.mkdtemp(prefix=f'a3-infer-{name}-',
                                         dir=os.environ.get('A3_DB_ASSIGNMENT_ROOT',
                                                            '/home/user/agrisence-a3/db-assignments')))
        os.chmod(assigned, 0o700)
        probe_env = dict(env)
        probe_env['A3_LANE_PROCESS_DIR'] = str(assigned)
        probe_env['AGRISENSE_DB_PATH'] = str(assigned / 'state.sqlite3')
        probe_env.pop('AGRISENCE_DB_PATH', None)
        try:
            proc = subprocess.run(argv, cwd=str(BACKEND), env=probe_env,
                                  capture_output=True, text=True, timeout=900)
            out.append({'case': name, 'exit': proc.returncode,
                        'launch': 'startup_suppressed_launcher',
                        'assignment': str(assigned),
                        'stdout': proc.stdout.strip().splitlines(),
                        'stderr_tail': proc.stderr.strip().splitlines()[-3:]})
        finally:
            shutil.rmtree(assigned, ignore_errors=True)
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
