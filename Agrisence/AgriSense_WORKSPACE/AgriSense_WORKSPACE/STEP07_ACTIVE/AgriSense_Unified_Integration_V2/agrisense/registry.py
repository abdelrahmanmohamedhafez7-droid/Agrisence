"""Versioned, explicit model manifest. No silent fallback to different weights."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTRY_PATH = ROOT / 'model_registry.json'
CROPS = ('cucumber', 'tomato')

class RegistryError(RuntimeError):
    pass

def read_registry() -> dict:
    data = json.loads(REGISTRY_PATH.read_text(encoding='utf-8'))
    for crop in CROPS:
        declared=data['models'][crop]
        if not isinstance(declared,dict) or not declared:
            raise RegistryError(f'No registered models for {crop}')
        for key,entry in declared.items():
            if not isinstance(entry,dict) or not isinstance(entry.get('classes'),list) or not entry['classes']:
                raise RegistryError(f'Invalid classes for {crop}/{key}')
            if not all(isinstance(c,str) and c.strip() for c in entry['classes']):
                raise RegistryError(f'Invalid class value for {crop}/{key}')
            if len(set(entry['classes']))!=len(entry['classes']):
                raise RegistryError(f'Duplicate model classes for {crop}/{key}')
            if entry.get('confidence_unit') not in ('probability','percent'):
                raise RegistryError(f'Unknown confidence_unit for {crop}/{key}')
            if not entry.get('weights') or not entry.get('weights_sha256'):
                raise RegistryError(f'Missing weight metadata for {crop}/{key}')
        version = data['active'][crop]
        if version not in data['models'][crop]:
            raise RegistryError(f'Active version not declared: {crop}/{version}')
        entry = data['models'][crop][version]
        if not entry.get('classes'):
            raise RegistryError(f'Empty class mapping: {crop}/{version}')
        if len(set(entry['classes'])) != len(entry['classes']):
            raise RegistryError(f'Duplicate model classes: {crop}/{version}')
    return data

def select_model(crop: str, version: str | None = None) -> tuple[str, dict]:
    data = read_registry()
    if crop not in CROPS:
        raise ValueError('crop_type must be cucumber or tomato')
    selected = version or data['active'][crop]
    try:
        return selected, data['models'][crop][selected]
    except KeyError as exc:
        raise ValueError(f'Unknown model version for {crop}: {selected}') from exc

def artifact_path(path: str) -> Path:
    resolved = (ROOT / path).resolve()
    if not resolved.is_relative_to(ROOT):
        raise RegistryError('Model artifact path escapes project root')
    return resolved

def ensure_artifact(path: str, expected_sha256: str) -> Path:
    p = artifact_path(path)
    if not p.is_file():
        raise RegistryError(f'Missing artifact: {path}')
    h = hashlib.sha256()
    with p.open('rb') as src:
        for chunk in iter(lambda: src.read(2**20), b''):
            h.update(chunk)
    if h.hexdigest() != expected_sha256:
        raise RegistryError(f'Artifact SHA-256 mismatch: {path}')
    return p

def manifest() -> dict:
    data = read_registry()
    return {'active':data['active'],'models': {
        crop: {version: {'version':ent['version'],
                         'architecture':ent['architecture'],
                         'classes':ent['classes'],
                         'preprocessing':ent['preprocessing'],
                         'adapter_type':ent.get('adapter_type', 'cucumber_hybrid_v1' if crop=='cucumber' else 'tomato_efficientnet_b0'),
                         'release_status':ent.get('release_status','development_only')}
               for version, ent in data['models'][crop].items()}
        for crop in CROPS}}
