#!/usr/bin/env python3
"""Read-only snapshot of AgriSense Step07 SOURCE (never of weights, DBs, or secrets).

Stdlib-only. Writes solely beneath the supplied --out directory, which must
be outside the project. Existing files are never modified/overwritten.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sys
from uuid import uuid4
from zipfile import ZipFile, ZIP_DEFLATED

MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_TOTAL_BYTES = 35 * 1024 * 1024
MAX_FILES = 5000
ALLOW_EXT = {'.py', '.json', '.yaml', '.yml', '.toml', '.ini', '.cfg', '.md', '.rst', '.txt', '.csv', '.ps1', '.bat'}
OMIT_DIRS = {
    '.git', '.venv', 'venv', 'env', 'node_modules', '__pycache__',
    '.pytest_cache', '.mypy_cache', '.ruff_cache', '.tox', '.idea', '.vscode',
    '_gates', 'data', 'datasets', 'dataset', 'uploads', 'weights', 'checkpoints',
    'artifacts', 'backup', 'backups', 'output', 'outputs', 'dist', 'build',
    'logs', 'cache', 'tmp', 'temp', 'wheels', 'site-packages',
}
PRIVATE_NAME = re.compile(
    r'(^\.env($|\.)|credential|secret|private[_-]?key|service[_-]?account|'
    r'api[_-]?key|password|\.pem$|\.p12$|\.pfx$|id_rsa|\.sqlite|\.db$)',
    re.IGNORECASE,
)


def digest_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def digest_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def load_object(p: Path) -> dict | None:
    try:
        o = json.loads(p.read_text(encoding='utf-8-sig'))
        return o if isinstance(o, dict) else None
    except (OSError, ValueError):
        return None


def manifest_hashes(path: Path) -> dict:
    try:
        lines = path.read_text(encoding='utf-8-sig').splitlines()
    except OSError:
        return {}
    found = {}
    for line in lines:
        parts = line.strip().split(None, 1)
        if len(parts) == 2 and re.fullmatch('[0-9a-fA-F]{64}', parts[0]):
            found[parts[1].lstrip('*').strip().replace('\\', '/')] = parts[0].lower()
    return found


def source_files(project: Path):
    total = 0
    included = []
    stats = {'excluded_directory_entries': 0, 'skipped_private_filename': 0,
             'skipped_binary_or_other_extension': 0, 'skipped_large_file': 0,
             'skipped_symlinks': 0}
    for root, dirs, files in os.walk(project, topdown=True, followlinks=False):
        base = Path(root)
        safe_dirs = []
        for d in sorted(dirs):
            p = base / d
            if d.lower() in OMIT_DIRS or PRIVATE_NAME.search(d):
                stats['excluded_directory_entries'] += 1
            elif p.is_symlink():
                stats['skipped_symlinks'] += 1
            else:
                safe_dirs.append(d)
        dirs[:] = safe_dirs
        for fname in sorted(files):
            p = base / fname
            if p.is_symlink():
                stats['skipped_symlinks'] += 1
                continue
            if PRIVATE_NAME.search(fname):
                stats['skipped_private_filename'] += 1
                continue
            if p.suffix.lower() not in ALLOW_EXT:
                stats['skipped_binary_or_other_extension'] += 1
                continue
            try:
                fsize = p.stat().st_size
            except OSError as e:
                raise RuntimeError('Unreadable project source file: ' + str(p)) from e
            if fsize > MAX_FILE_BYTES:
                stats['skipped_large_file'] += 1
                continue
            total += fsize
            if total > MAX_TOTAL_BYTES or len(included) >= MAX_FILES:
                raise RuntimeError('Source exceeds safe capture limits; no files were changed')
            included.append((p.relative_to(project).as_posix(), p, fsize))
    return included, stats


def evidence_status(p: Path, kind: str) -> dict:
    o = load_object(p)
    if o is None:
        return {'present': False, 'accepted': False}
    if kind == 'm11c':
        accepted = (o.get('slice') == 'M11C_SCOPED_ADVISORY_DECISION_HISTORY'
                    and o.get('result') == 'PASS' and o.get('full_test_exit_code') == 0
                    and (o.get('pytest_passed') or 0) >= 855)
    elif kind == 'm11d':
        accepted = (o.get('slice') == 'M11D_READ_ONLY_REAL_DISEASE_WEIGHTS_SMOKE'
                    and o.get('status') == 'PASS' and o.get('prior_m11c_accepted') is True)
    else:
        raise ValueError(kind)
    return {'present': True, 'accepted': accepted,
            'slice': o.get('slice'), 'result': o.get('result', o.get('status'))}


def capture(project: Path, gates: Path, outdir: Path, expected_path: Path) -> Path:
    if not project.is_dir() or project.is_symlink():
        raise RuntimeError('Expected AgriSense_Unified_Integration_V2 project missing')
    if project.name != 'AgriSense_Unified_Integration_V2' or gates.name != '_GATES':
        raise RuntimeError('Wrong project/_GATES directory structure')
    if gates.resolve() != project.parent.joinpath('_GATES').resolve():
        raise RuntimeError('Project and _GATES are not siblings')
    if not expected_path.is_file():
        raise RuntimeError('Kit expected-SHA file missing')
    expected = load_object(expected_path)
    if expected is None or len(expected) < 8:
        raise RuntimeError('Invalid expected baseline SHA file')
    project_root = project.resolve()
    output_root = outdir.resolve()
    if output_root == project_root or project_root in output_root.parents:
        raise RuntimeError('Output location must be OUTSIDE project')
    included, excluded = source_files(project)
    if len(included) < 70 or not any(r == 'api/app.py' for r, _, _ in included):
        raise RuntimeError('Unexpectedly incomplete source tree; refusing capture')
    registered = manifest_hashes(project / 'SHA256SUMS.txt')
    pin = {}
    for rel, sha in sorted(expected.items()):
        f = project / rel
        actual = digest_file(f) if f.is_file() and not f.is_symlink() else None
        pin[rel] = {'exists': actual is not None, 'matches_accepted_m11c': actual == sha,
                    'matches_project_manifest': registered.get(rel) == sha}
    baseline_ok = all(c['matches_accepted_m11c'] and c['matches_project_manifest'] for c in pin.values())
    m11c = evidence_status(gates / 'GATE04_IMPLEMENTATION' / 'M11C_DECISION_HISTORY' /
                           'GATE04_M11C_WINDOWS_EVIDENCE.json', 'm11c')
    m11d = evidence_status(gates / 'GATE04_IMPLEMENTATION' / 'M11D_REAL_DISEASE_SMOKE' /
                           'GATE04_M11D_REAL_DISEASE_WINDOWS_EVIDENCE.json', 'm11d')
    outdir.mkdir(parents=True, exist_ok=True)
    stem = 'AgriSense_P0_CURRENT_SOURCE_' + datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f') + '_' + uuid4().hex[:6]
    target = outdir / (stem + '.zip')
    entries = []
    total = 0
    for rel, f, length in included:
        # Mustn't follow an unexpected symlink into external sources.
        if f.is_symlink() or not f.resolve().is_relative_to(project_root):
            raise RuntimeError('Unsafe link within source tree: ' + rel)
        data = f.read_bytes()
        if len(data) != length or len(data) > MAX_FILE_BYTES:
            raise RuntimeError('Source changed during scan: ' + rel)
        entries.append((rel, data))
        total += length
    audit = {
        'type': 'AGRISENSE_GATE04_P0_SOURCE_CAPTURE_READ_ONLY',
        'captured_utc': datetime.now(timezone.utc).isoformat(),
        'contains_model_weights': False,
        'contains_databases': False,
        'project_mutated': False,
        'snapshot_mode': 'allowed_source_extensions_only',
        'source_file_count': len(entries),
        'source_bytes': total,
        'exclusion_counts': excluded,
        'evidence': {'m11c': m11c, 'm11d': m11d},
        'm11c_accepted_source_hashes_all_match': baseline_ok,
        'critical_source_hash_checks': pin,
        'source_files': [{'relative_path': rel, 'sha256': digest_bytes(data), 'bytes': len(data)}
                         for rel, data in entries],
        'notes': ['This snapshot does not test software functionality.',
                  'M11D PASS does not establish diagnostic accuracy.',
                  'Source may still contain embedded credentials; review before sharing.'],
    }
    readme = ('AgriSense Gate04 P0 — Read-only source snapshot\n\n'
              'Captured ONLY text/source/config/test files from STEP07_ACTIVE.\n'
              'No .venv, model weights, databases, .env, private keys, or datasets.\n'
              'Project files were not modified.\n'
              'Please review ZIP contents before sharing to ensure no credentials or personal data are embedded in source.\n'
              'The baseline SHA comparison is an integrity check, not an acceptance of Gate04.\n')
    try:
        with ZipFile(target, 'x', compression=ZIP_DEFLATED, compresslevel=6, allowZip64=True) as z:
            for rel, data in entries:
                z.writestr('project_source/' + rel, data)
            z.writestr('P0_AUDIT_MANIFEST.json', json.dumps(audit, ensure_ascii=False, indent=2).encode('utf-8'))
            z.writestr('README_FIRST.txt', readme.encode('utf-8'))
        with ZipFile(target) as z:
            invalid = z.testzip()
            if invalid:
                raise RuntimeError('ZIP validation failed: ' + invalid)
    except BaseException:
        if target.exists():
            target.unlink()
        raise
    print('P0 SOURCE CAPTURE: PASS')
    print('SOURCE_FILES:', len(entries), 'SOURCE_BYTES:', total)
    print('M11C_ACCEPTED_EVIDENCE:', m11c['accepted'])
    print('M11D_ACCEPTED_EVIDENCE:', m11d['accepted'])
    print('M11C_PINNED_SOURCE_SHA:', 'PASS' if baseline_ok else 'MISMATCH - REVIEW BEFORE EDITING')
    print('PROJECT_SOURCE_MODIFIED: NO')
    print('MODEL_WEIGHTS_DB_ENV_INCLUDED: NO')
    print('OUTPUT_ZIP:', target)
    print('OUTPUT_SHA256:', digest_file(target))
    if not (baseline_ok and m11c['accepted'] and m11d['accepted']):
        print('NOTICE: Evidence/source baseline has drift/missing fields; upload the snapshot for audit, but do not install further patches.')
    return target


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--project', type=Path, required=True)
    parser.add_argument('--gates', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    try:
        capture(args.project, args.gates, args.out, Path(__file__).resolve().parent / 'EXPECTED_M11C_CRITICAL_SHA256.json')
    except Exception as e:
        print('P0 SOURCE CAPTURE: FAIL:', e, file=sys.stderr)
        sys.exit(1)


if __name__ == '__main__':
    main()
