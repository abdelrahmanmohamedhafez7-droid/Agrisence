"""A2-CP02-R3-E — narrow frozen-model sentinel identity controls.

The 'Not Supported' inconclusive raw-label sentinel is bound to the exact
centrally approved frozen-model identity:

    CROP=cucumber  REGISTRY_KEY=v1  PUBLIC_VERSION=cucumber-model-v1.0.0
    ADAPTER_TYPE=cucumber_hybrid_v1  IMPLEMENTATION=models/cucumber/v1/inference.py

Textual occurrence of the sentinel in an implementation is NEVER sufficient.
These controls exercise the real ``agrisense.adapters.predict`` validation
(the model-execution boundary is the only seam) against safe sandbox
registries; actual protected registry/scientific artifacts are never
modified.  Route-boundary controls (cucumber accepts / tomato rejects) are
retained in ``test_parallel_s4_f03_inconclusive_partitions.py``.

These are deterministic identity tests, labeled separately from real
scientific inference.

Import order matters (documented M3-B hazard): torch before tensorflow.
"""
from __future__ import annotations

import json

import torch  # noqa: F401  (must precede any tensorflow import)

import pytest

import agrisense.adapters as adapters
from agrisense.adapters import PredictionContractError
from tests_disease.parallel_s4.helpers import (
    patch_adapters_predict,
    sandbox_model_registry,
    synthetic_leaf_jpeg)

RAW = synthetic_leaf_jpeg()
SENTINEL = 'Not Supported'
CUCUMBER_VERSION = 'cucumber-model-v1.0.0'


def _sentinel_raw(entry_version: str) -> dict:
    return {
        'status': 'inconclusive',
        'model_version': entry_version,
        'predicted_class': SENTINEL,
        'confidence': 0.0,
    }


def _sandbox(tmp_path, monkeypatch, mutate=None, extra_files=()):
    sandbox = sandbox_model_registry(tmp_path, monkeypatch, extra_files=list(extra_files))
    data = json.loads((sandbox / 'model_registry.json').read_text(encoding='utf-8'))
    if mutate is not None:
        mutate(data)
    (sandbox / 'model_registry.json').write_text(json.dumps(data), encoding='utf-8')
    return sandbox, data


def test_sentinel_genuine_approved_identity_accepts(monkeypatch):
    """Genuine approved frozen cucumber identity accepts 'Not Supported'."""
    patch_adapters_predict(monkeypatch, _sentinel_raw(CUCUMBER_VERSION))
    out = adapters.predict('cucumber', RAW, version='v1')
    assert out['status'] == 'inconclusive'
    assert out['predicted_class'] is None
    assert out['raw_predicted_class'] == SENTINEL
    assert out['rule_label'] is None
    assert out['confidence'] == 0.0
    assert out['model_version'] == CUCUMBER_VERSION
    assert out['model_registry_key'] == 'v1'


def test_sentinel_explicit_selection_independent_of_active(tmp_path, monkeypatch):
    """Explicit selection of the approved identity remains correct even when
    the mutable active selection points at another key (which itself does
    NOT inherit the sentinel)."""
    def mutate(data):
        # v2: byte-identical identity fields except the registry key.
        data['models']['cucumber']['v2'] = json.loads(
            json.dumps(data['models']['cucumber']['v1']))
        data['active']['cucumber'] = 'v2'
    sandbox, data = _sandbox(tmp_path, monkeypatch, mutate=mutate)
    assert data['active']['cucumber'] == 'v2'

    # Explicit approved selection: accepted.
    patch_adapters_predict(monkeypatch, _sentinel_raw(CUCUMBER_VERSION))
    out = adapters.predict('cucumber', RAW, version='v1')
    assert out['raw_predicted_class'] == SENTINEL
    assert out['model_registry_key'] == 'v1'

    # Mutable active selection (v2) does NOT inherit the sentinel.
    with pytest.raises(PredictionContractError,
                       match='Unsupported raw predicted_class'):
        adapters.predict('cucumber', RAW, version=None)


def test_sentinel_another_registry_key_rejected(tmp_path, monkeypatch):
    """Another registry key does not inherit the sentinel, even with
    otherwise identical identity fields."""
    def mutate(data):
        data['models']['cucumber']['v2'] = json.loads(
            json.dumps(data['models']['cucumber']['v1']))
    _sandbox(tmp_path, monkeypatch, mutate=mutate)
    patch_adapters_predict(monkeypatch, _sentinel_raw(CUCUMBER_VERSION))
    with pytest.raises(PredictionContractError,
                       match='Unsupported raw predicted_class'):
        adapters.predict('cucumber', RAW, version='v2')


def test_sentinel_another_public_version_rejected(tmp_path, monkeypatch):
    def mutate(data):
        data['models']['cucumber']['v1']['version'] = 'cucumber-model-v2.0.0'
    _sandbox(tmp_path, monkeypatch, mutate=mutate)
    patch_adapters_predict(monkeypatch, _sentinel_raw('cucumber-model-v2.0.0'))
    with pytest.raises(PredictionContractError,
                       match='Unsupported raw predicted_class'):
        adapters.predict('cucumber', RAW, version='v1')


def test_sentinel_another_adapter_type_rejected(tmp_path, monkeypatch):
    def mutate(data):
        data['models']['cucumber']['v1']['adapter_type'] = 'python_plugin_v1'
    _sandbox(tmp_path, monkeypatch, mutate=mutate)
    patch_adapters_predict(monkeypatch, _sentinel_raw(CUCUMBER_VERSION))
    with pytest.raises(PredictionContractError,
                       match='Unsupported raw predicted_class'):
        adapters.predict('cucumber', RAW, version='v1')


def test_sentinel_another_implementation_identity_rejected(tmp_path, monkeypatch):
    def mutate(data):
        data['models']['cucumber']['v1']['implementation'] = \
            'models/cucumber/v9cand/inference.py'
    _sandbox(tmp_path, monkeypatch, mutate=mutate)
    patch_adapters_predict(monkeypatch, _sentinel_raw(CUCUMBER_VERSION))
    with pytest.raises(PredictionContractError,
                       match='Unsupported raw predicted_class'):
        adapters.predict('cucumber', RAW, version='v1')


def test_sentinel_future_implementation_with_same_text_rejected(tmp_path, monkeypatch):
    """An arbitrary future implementation whose file CONTAINS the exact
    sentinel text does not gain permission — binding is the approved
    identity, never source-text occurrence."""
    future_rel = 'models/cucumber/v99_future/inference.py'

    def mutate(data):
        data['models']['cucumber']['v1']['implementation'] = future_rel
    sandbox, _ = _sandbox(tmp_path, monkeypatch, mutate=mutate)
    future_file = sandbox / future_rel
    future_file.parent.mkdir(parents=True, exist_ok=True)
    future_file.write_text(
        '# future model\n# emits: "predicted_class": "Not Supported"\n'
        'SENTINEL = "Not Supported"\n', encoding='utf-8')
    assert 'Not Supported' in future_file.read_text(encoding='utf-8')
    patch_adapters_predict(monkeypatch, _sentinel_raw(CUCUMBER_VERSION))
    with pytest.raises(PredictionContractError,
                       match='Unsupported raw predicted_class'):
        adapters.predict('cucumber', RAW, version='v1')


def test_sentinel_http_route_explicit_selection_boundary(monkeypatch):
    """Relevant response boundary: explicit approved selection over HTTP
    accepts the sentinel; the normalized envelope stays honest."""
    from fastapi.testclient import TestClient

    from agrisense.api import app as disease_app

    patch_adapters_predict(monkeypatch, _sentinel_raw(CUCUMBER_VERSION))
    client = TestClient(disease_app, raise_server_exceptions=False)
    r = client.post(
        '/api/v1/disease/predict',
        data={'crop_type': 'cucumber', 'setting': 'greenhouse',
              'stage': 'vegetative', 'model_version': 'v1'},
        files={'file': ('leaf.jpg', RAW, 'image/jpeg')},
    )
    assert r.status_code == 200, r.text[:300]
    pred = r.json()['prediction']
    assert pred['predicted_class'] is None
    assert pred['raw_predicted_class'] == SENTINEL
    assert pred['rule_label'] is None
    assert pred['confidence'] == 0.0
    assert pred['status'] == 'inconclusive'
    assert pred['model_registry_key'] == 'v1'
