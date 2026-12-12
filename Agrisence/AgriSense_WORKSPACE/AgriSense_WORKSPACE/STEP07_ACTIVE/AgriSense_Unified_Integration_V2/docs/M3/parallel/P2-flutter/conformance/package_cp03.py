#!/usr/bin/env python3
"""Derive the CP03 transfer inventory and refresh the package integrity manifest.

The transfer inventory is computed against the verified entry commit of this allocation
(`c8b497cc…`, tree `dc0941de…`, parent `5c46450b…` = the CP02B-R3 entry) with the two
self-referential records excluded, so neither file has to describe its own bytes. The artifact
manifest covers every package file except itself and is rebuilt here, so the path set and hashes
describe the CP03 package.

    python conformance/package_cp03.py [--check]

Exit codes: 0 the records were written (or verified with --check), 1 `--check` disagreed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = ROOT.parents[8]
OWNED_PREFIX = ROOT.relative_to(REPO_ROOT).as_posix() + '/'
CHECKPOINT = 'P2_CP03_FINAL_TEAM_HANDOFF'
ENTRY = 'c8b497cc62f2949009dda33016fab433e2c6d77b'
ENTRY_TREE = 'dc0941de09cac7f5a9473318f84e1e698b97c6ad'
ENTRY_PARENT = '5c46450ba0bf8eeb2be87c9fb216b6837c97928c'
BASE = 'ad0ee98dfd76346f7e0e341b0558d8a023cf08d3'
WORKING_BRANCH = 'arena/39c0fe61-agrisence'
TRANSFER_INVENTORY = 'evidence/cp03/transfer-inventory.json'
ARTIFACT_MANIFEST = 'manifests/artifact-manifest.json'
INVENTORY_EXCLUDED = (TRANSFER_INVENTORY, ARTIFACT_MANIFEST)


def sha256_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git_blob_sha(data):
    return hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()


def git(*args):
    return subprocess.run(['git', '-C', str(REPO_ROOT), *args], capture_output=True, text=True,
                          check=True).stdout


def package_files():
    files = set()
    for path in ROOT.rglob('*'):
        if not path.is_file():
            continue
        if '__pycache__' in path.parts or path.name.endswith('.pyc'):
            continue
        files.add(path.relative_to(ROOT).as_posix())
    return files


def baseline_blobs():
    listing = git('ls-tree', '-r', '--full-tree', ENTRY)
    blobs = {}
    for line in listing.splitlines():
        meta, _, path = line.partition('\t')
        if not path.startswith(OWNED_PREFIX):
            continue
        _, kind, sha = meta.split()
        if kind == 'blob':
            blobs[path[len(OWNED_PREFIX):]] = sha
    return blobs


def build_inventory():
    blobs = baseline_blobs()
    files = package_files()
    changes = {}
    for rel in sorted((set(blobs) | files) - set(INVENTORY_EXCLUDED)):
        path = ROOT / rel
        if path.is_file() and rel not in blobs:
            changes[rel] = ('added', path.read_bytes())
        elif not path.is_file():
            changes[rel] = ('deleted', None)
        else:
            data = path.read_bytes()
            if git_blob_sha(data) != blobs[rel]:
                changes[rel] = ('modified', data)
    entries = []
    for rel, (operation, data) in sorted(changes.items()):
        if operation == 'deleted':
            entries.append({'path': rel, 'operation': operation, 'bytes': None, 'sha256': None,
                            'git_blob': blobs[rel]})
        else:
            entries.append({'path': rel, 'operation': operation, 'bytes': len(data),
                            'sha256': hashlib.sha256(data).hexdigest(),
                            'git_blob': git_blob_sha(data)})
    counts = Counter(operation for operation, _ in changes.values())
    return {
        'checkpoint': CHECKPOINT,
        'base': ENTRY,
        'base_tree': ENTRY_TREE,
        'base_parent': ENTRY_PARENT,
        'backend_base': BASE,
        'working_branch': WORKING_BRANCH,
        'scope_root': OWNED_PREFIX,
        'comparison': 'entry commit to working package, Git blob SHA-1 per path',
        'excluded': list(INVENTORY_EXCLUDED),
        'exclusion_reason': 'self-referential records: neither can describe its own bytes',
        'unchanged_file_count': len(set(blobs) & files),
        'file_count': len(entries),
        'counts': {name: counts.get(name, 0) for name in ('added', 'modified', 'deleted')},
        'entries': entries,
    }


def build_manifest():
    files = sorted(package_files() - {ARTIFACT_MANIFEST})
    artifacts = []
    total = 0
    for rel in files:
        data = (ROOT / rel).read_bytes()
        artifacts.append({'path': rel, 'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest(),
                          'git_blob': git_blob_sha(data)})
        total += len(data)
    return {
        'manifest': 'P2 CP03 artifact integrity manifest',
        'checkpoint': CHECKPOINT,
        'entry': ENTRY,
        'entry_tree': ENTRY_TREE,
        'backend_base': BASE,
        'manifest_self_hash': 'NOT_RECORDED_SELF_REFERENTIAL',
        'excluded_from_self': [ARTIFACT_MANIFEST],
        'lane_accepted': False,
        'project_accepted': False,
        'external_team_released': False,
        'merge_performed': False,
        'artifact_count': len(artifacts),
        'total_bytes_excluding_manifest': total,
        'artifacts': artifacts,
    }


def write(path, document):
    target = ROOT / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(document, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args(argv)
    inventory = build_inventory()
    if not args.check:
        # The inventory must exist on disk before the manifest is built, otherwise the manifest would
        # describe a package that does not yet contain the record.
        write(TRANSFER_INVENTORY, inventory)
    manifest = build_manifest()
    if args.check:
        stored_inventory = json.loads((ROOT / TRANSFER_INVENTORY).read_text(encoding='utf-8'))
        stored_manifest = json.loads((ROOT / ARTIFACT_MANIFEST).read_text(encoding='utf-8'))
        report = {'inventory_matches': stored_inventory == inventory,
                  'manifest_matches': stored_manifest == manifest}
        print(json.dumps(report, indent=2))
        return 0 if all(report.values()) else 1
    write(ARTIFACT_MANIFEST, manifest)
    print(json.dumps({'checkpoint': CHECKPOINT, 'entry': ENTRY,
                      'transfer_inventory': {'file_count': inventory['file_count'],
                                             'unchanged_file_count': inventory['unchanged_file_count'],
                                             'counts': inventory['counts']},
                      'artifact_manifest': {'artifact_count': manifest['artifact_count']}},
                     indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
