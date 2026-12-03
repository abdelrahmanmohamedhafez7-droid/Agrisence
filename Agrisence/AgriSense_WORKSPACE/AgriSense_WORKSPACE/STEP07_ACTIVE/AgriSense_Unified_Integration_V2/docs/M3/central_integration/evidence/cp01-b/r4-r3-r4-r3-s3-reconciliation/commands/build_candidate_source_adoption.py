#!/usr/bin/env python3
"""Build the candidate-specific source adoption record for G01/G02 R25.

The historical independent source inventory is an immutable reviewed artifact.
This builder never rewrites it: it emits a *separate* record that names, for the
exact 73-file inventory population, which source identities were authorized to
change after the historical review, and binds both the original (git-anchored)
and adopted (live) digests on every row.

Non-self-referential: the record contains no digest of itself. Its identity is
recorded externally by the verifier's --emit-identity mode.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

SCHEMA_VERSION = 1
KIND = 'g01-g02-candidate-source-adoption'

INVENTORY = 'docs/M3/evidence/f02-b3-2-s3-r25/g01-g02-independent-source-inventory.json'
HISTORICAL_BASELINE = 'bca1ad5a580492f15c9b2f5df672aeb0fb3bbe0d'
# Independently reviewed identity of the immutable historical inventory.
HISTORICAL_INVENTORY_SHA256 = (
    '812dfdac13a77f4276011ea1eb69d1c6a9df41742a64b811ce139ddb39c593e2'
)

# Candidate-wide source changes authorized by the correction brief: the three
# named sources (r16/r17/r25) plus the two r18 accounting sources the criteria
# cover as "applicable others", which share the clock-helper dependency.
AUTHORIZED_SOURCES = {
    'tests/test_f02_b3_2_s3_r16_numerical.py': {
        'authorization': 'BRIEF_7_NAMED_SOURCE',
        'reason': 'deterministic test-only clock adoption for numerical proofs',
    },
    'tests/test_f02_b3_2_s3_r17_accounting.py': {
        'authorization': 'BRIEF_7_NAMED_SOURCE',
        'reason': 'deterministic test-only clock adoption for accounting proofs',
    },
    'tests/test_f02_b3_2_s3_r25_global_inventory.py': {
        'authorization': 'BRIEF_7_NAMED_SOURCE',
        'reason': 'candidate-specific strict preflight and global gate input lifecycle',
    },
    'tests/test_f02_b3_2_s3_r18_a06.py': {
        'authorization': 'BRIEF_7_APPLICABLE_OTHER',
        'reason': 'same clock-helper dependency; impossible to pin while r16/r17 move',
    },
    'tests/test_f02_b3_2_s3_r18_accounting.py': {
        'authorization': 'BRIEF_7_APPLICABLE_OTHER',
        'reason': 'same clock-helper dependency; impossible to pin while r16/r17 move',
    },
}

# Candidate-wide additions that are not part of the historical 73-file
# population but must be inventoried because the authorized sources import them.
ADDED_SOURCES = {
    'tests/_deterministic_clock.py': {
        'authorization': 'BRIEF_7_CLOCK_HELPER',
        'reason': 'single deterministic clock fixture imported by the authorized sources',
    },
}

AFFECTED_PROOF_NODES = {
    'tests/test_f02_b3_2_s3_r16_numerical.py': [
        'tests/test_f02_b3_2_s3_r16_numerical.py',
    ],
    'tests/test_f02_b3_2_s3_r17_accounting.py': [
        'tests/test_f02_b3_2_s3_r17_accounting.py',
    ],
    'tests/test_f02_b3_2_s3_r18_a06.py': [
        'tests/test_f02_b3_2_s3_r18_a06.py',
    ],
    'tests/test_f02_b3_2_s3_r18_accounting.py': [
        'tests/test_f02_b3_2_s3_r18_accounting.py',
    ],
    'tests/test_f02_b3_2_s3_r25_global_inventory.py': [
        'tests/test_f02_b3_2_s3_r25_global_inventory.py::'
        'test_g01_g02_global_gate_is_conditional_and_accepts_complete_inputs',
        'tests/test_f02_b3_2_s3_r25_global_inventory.py::'
        'test_g01_g02_global_gate_rejects_identity_and_source_inventory_mutations',
        'tests/test_f02_b3_2_s3_r25_global_inventory.py::'
        'test_g01_g02_global_gate_requires_child_and_generator_prerequisites',
    ],
    'tests/_deterministic_clock.py': [
        'tests/test_f02_b3_2_s3_r16_numerical.py',
        'tests/test_f02_b3_2_s3_r17_accounting.py',
        'tests/test_f02_b3_2_s3_r18_a06.py',
        'tests/test_f02_b3_2_s3_r18_accounting.py',
    ],
}


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def git_blob_at(root: Path, commit: str, relative: str) -> str | None:
    """Return the blob digest of `relative` at `commit`, or None when absent."""
    prefix = subprocess.run(
        ['git', 'rev-parse', '--show-prefix'],
        cwd=str(root), capture_output=True, check=False, text=True)
    if prefix.returncode != 0:
        return None
    repo_relative = f'{prefix.stdout.strip()}{relative}'
    result = subprocess.run(
        ['git', 'show', f'{commit}:{repo_relative}'],
        cwd=str(root), capture_output=True, check=False)
    if result.returncode != 0:
        return None
    return sha256_bytes(result.stdout)


def git_commit_exists(root: Path, commit: str) -> bool:
    return subprocess.run(
        ['git', 'cat-file', '-e', f'{commit}^{{commit}}'],
        cwd=str(root), capture_output=True, check=False).returncode == 0


def build(root: Path) -> tuple[dict, list[str]]:
    issues: list[str] = []
    inventory_path = root / INVENTORY
    raw = inventory_path.read_bytes()
    if sha256_bytes(raw) != HISTORICAL_INVENTORY_SHA256:
        issues.append('historical inventory bytes differ from the reviewed identity')
    historical = json.loads(raw)
    source_files = historical.get('source_files')
    if not isinstance(source_files, dict):
        raise SystemExit('historical inventory has no source_files mapping')

    baseline_known = git_commit_exists(root, HISTORICAL_BASELINE)
    if not baseline_known:
        issues.append('historical baseline commit is unavailable for git anchoring')

    rows: list[dict] = []
    for relative in sorted(source_files):
        original = source_files[relative]
        live = sha256_bytes((root / relative).read_bytes())
        anchored = git_blob_at(root, HISTORICAL_BASELINE, relative) if baseline_known else None
        if baseline_known and anchored != original:
            issues.append(f'{relative}: historical digest is not anchored to the baseline commit')
        authorized = relative in AUTHORIZED_SOURCES
        disposition = 'ADOPTED' if authorized else 'UNCHANGED'
        if not authorized and live != original:
            issues.append(f'{relative}: unauthorized source drift')
        record = {
            'path': relative,
            'in_historical_population': True,
            'historical_digest': original,
            'baseline_git_digest': anchored,
            'adopted_digest': live,
            'disposition': disposition,
            'changed': live != original,
        }
        if authorized:
            record['authorization'] = AUTHORIZED_SOURCES[relative]['authorization']
            record['authorization_reason'] = AUTHORIZED_SOURCES[relative]['reason']
            record['affected_proof_nodes'] = AFFECTED_PROOF_NODES[relative]
        rows.append(record)

    for relative, meta in sorted(ADDED_SOURCES.items()):
        path = root / relative
        if not path.is_file():
            issues.append(f'{relative}: candidate addition is missing')
            continue
        live = sha256_bytes(path.read_bytes())
        anchored = git_blob_at(root, HISTORICAL_BASELINE, relative) if baseline_known else None
        rows.append({
            'path': relative,
            'in_historical_population': False,
            'historical_digest': None,
            'baseline_git_digest': anchored,
            'adopted_digest': live,
            'disposition': 'ADDED',
            'changed': True,
            'authorization': meta['authorization'],
            'authorization_reason': meta['reason'],
            'affected_proof_nodes': AFFECTED_PROOF_NODES[relative],
        })

    clock_importers = sorted(
        row['path'] for row in rows
        if row.get('authorization') == 'BRIEF_7_CLOCK_HELPER')
    clock_dependency = {
        'helper': 'tests/_deterministic_clock.py',
        'helper_digest': next(
            (row['adopted_digest'] for row in rows
             if row['path'] == 'tests/_deterministic_clock.py'), None),
        'imported_by': sorted(
            relative for relative in AUTHORIZED_SOURCES
            if relative != 'tests/test_f02_b3_2_s3_r25_global_inventory.py'),
        'verification_scope': 'CANDIDATE_WIDE',
        'note': ('the helper is inventoried and digest-bound even though it is '
                 'outside the historical 73-file population'),
    }

    adopted = [row for row in rows if row['disposition'] in ('ADOPTED', 'ADDED')]
    unchanged = [row for row in rows if row['disposition'] == 'UNCHANGED']
    document = {
        'schema_version': SCHEMA_VERSION,
        'kind': KIND,
        'scope': 'CANDIDATE_SPECIFIC_SOURCE_IDENTITY_ADOPTION',
        'historical_identity': {
            'inventory_path': INVENTORY,
            'inventory_sha256': HISTORICAL_INVENTORY_SHA256,
            'inventory_bytes_preserved': sha256_bytes(raw) == HISTORICAL_INVENTORY_SHA256,
            'inventory_population_size': len(source_files),
            'condition_manifest_path':
                'docs/M3/evidence/f02-b3-2-s3-r25/g01-g02-global-condition-manifest.json',
            'anchor_baseline_commit': HISTORICAL_BASELINE,
            'anchor_available': baseline_known,
            'anchor_kind': 'GIT_BLOB_AT_BASELINE_COMMIT',
            'content_rewritten': False,
        },
        'population': {
            'historical_sources': len(source_files),
            'candidate_additions': len(rows) - len(source_files),
            'total_verified': len(rows),
            'adopted': len(adopted),
            'unchanged': len(unchanged),
        },
        'authorized_changes': {
            'named_sources': sorted(
                path for path, meta in AUTHORIZED_SOURCES.items()
                if meta['authorization'] == 'BRIEF_7_NAMED_SOURCE'),
            'applicable_others': sorted(
                path for path, meta in AUTHORIZED_SOURCES.items()
                if meta['authorization'] == 'BRIEF_7_APPLICABLE_OTHER'),
            'clock_helper': clock_importers,
            'historical_adoptions': len(
                [row for row in adopted if row['in_historical_population']]),
            'candidate_additions': len(
                [row for row in adopted if not row['in_historical_population']]),
            'total': len(adopted),
        },
        # Adoption reconciles source identity only. It never promotes a
        # synthetic COMPLETE/PROVEN fixture into real G01/G02 global proof.
        'global_closure_authorized': False,
        # Every candidate-specific proof node this record introduces, so the
        # composed verifier can derive its expected population without a
        # hardcoded delta.
        'candidate_control_nodes': [
            'tests/test_f02_b3_2_s3_r25_global_inventory.py::'
            'test_g01_g02_candidate_source_adoption_is_separate_and_fail_closed',
        ],
        'clock_helper': clock_dependency,
        'sources': rows,
        'validation': {
            'status': 'PASS' if not issues else 'FAIL',
            'issues': issues,
            'self_referential_hashing': False,
            'digests_sourced_from': 'FILESYSTEM_AND_GIT_BASELINE_BLOBS',
        },
    }
    return document, issues


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    document, issues = build(root)
    payload = json.dumps(document, ensure_ascii=False, indent=2) + '\n'
    output = Path(args.output)
    if args.check:
        if not output.is_file():
            print('ADOPTION_RECORD_MISSING', file=sys.stderr)
            return 1
        if output.read_text(encoding='utf-8') != payload:
            print('ADOPTION_RECORD_STALE_OR_TAMPERED', file=sys.stderr)
            return 1
        print('ADOPTION_RECORD_CURRENT')
        return 0 if document['validation']['status'] == 'PASS' else 1
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(payload, encoding='utf-8')
    print(json.dumps({
        'status': document['validation']['status'],
        'issues': issues,
        'population': document['population'],
    }, indent=2))
    return 0 if document['validation']['status'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
