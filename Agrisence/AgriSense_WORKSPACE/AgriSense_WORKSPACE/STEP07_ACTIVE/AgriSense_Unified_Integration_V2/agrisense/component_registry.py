"""Local version registry for rule adapters and the nonchemical Rule 5 advisory.

Independent of model_registry.json. This is a TRUSTED local code mechanism,
not a sandbox for Python supplied by third parties.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTRY_PATH = ROOT / 'component_registry.json'
COMPONENTS = ('rule1', 'rule2', 'rule3', 'rule4', 'rule5', 'rule5_guidance')
RULE_NAMES = {'rule1': '1_suitability', 'rule2': '2_soil_prep',
              'rule3': '3_greenhouse', 'rule4': '4_irrigation',
              'rule5': '5_disease'}


class ComponentError(ValueError):
    pass


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def artifact_path(rel: str) -> Path:
    if not isinstance(rel, str) or not rel or '\\' in rel or '\x00' in rel:
        raise ComponentError('Artifact path must be a relative POSIX path')
    p = Path(rel)
    if p.is_absolute() or '..' in p.parts:
        raise ComponentError('Artifact path must not escape the project root')
    resolved = (ROOT / p).resolve()
    if not resolved.is_relative_to(ROOT.resolve()):
        raise ComponentError('Artifact path escapes the project root')
    return resolved


def verified_artifact(entry: dict) -> Path:
    rel, expected = entry.get('artifact'), entry.get('artifact_sha256')
    if not isinstance(expected, str) or len(expected) != 64 or any(c not in '0123456789abcdef' for c in expected):
        raise ComponentError('Missing or invalid pinned SHA-256')
    p = artifact_path(rel)
    if not p.is_file():
        raise ComponentError(f'Missing component artifact: {rel}')
    if sha256(p) != expected:
        raise ComponentError(f'Component checksum mismatch: {rel}')
    return p


def read_registry() -> dict:
    try:
        data = json.loads(REGISTRY_PATH.read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        raise ComponentError(f'Cannot read component registry: {exc}') from exc
    if not isinstance(data, dict) or not isinstance(data.get('active'), dict) or not isinstance(data.get('components'), dict):
        raise ComponentError('Malformed component registry')
    for name in COMPONENTS:
        versions = data['components'].get(name)
        selected = data['active'].get(name)
        if not isinstance(versions, dict) or not isinstance(versions.get(selected), dict):
            raise ComponentError(f'Unknown active component version for {name}')
        for key, item in versions.items():
            if not isinstance(key, str) or not isinstance(item, dict):
                raise ComponentError(f'Invalid component version in {name}')
            kind = item.get('type')
            supported = ('guidance_json_v1',) if name == 'rule5_guidance' else ('builtin_rule_v1', 'rule_plugin_v1')
            if kind not in supported or not item.get('version') or not item.get('artifact') or not item.get('artifact_sha256'):
                raise ComponentError(f'Invalid component entry for {name}/{key}')
    return data


def select_component(name: str, key: str | None = None) -> tuple[str, dict]:
    if name not in COMPONENTS:
        raise ComponentError('Unsupported component: ' + str(name))
    data = read_registry()
    selected = key or data['active'][name]
    try:
        return selected, data['components'][name][selected]
    except KeyError as exc:
        raise ComponentError(f'Unknown component version: {name}/{selected}') from exc


def active_guidance() -> tuple[str, dict, dict]:
    key, entry = select_component('rule5_guidance')
    path = verified_artifact(entry)
    try:
        data = json.loads(path.read_text(encoding='utf-8-sig'))
    except (OSError, ValueError) as exc:
        raise ComponentError(f'Invalid active guidance JSON: {exc}') from exc
    if not isinstance(data, dict) or data.get('guidance_version') != entry['version']:
        raise ComponentError('Active guidance data/version mismatch')
    return key, entry, data


def active_rule(name: str) -> tuple[str, dict]:
    if name not in RULE_NAMES:
        raise ComponentError('Not a swappable rule: ' + name)
    key, entry = select_component(name)
    verified_artifact(entry)
    return key, entry
