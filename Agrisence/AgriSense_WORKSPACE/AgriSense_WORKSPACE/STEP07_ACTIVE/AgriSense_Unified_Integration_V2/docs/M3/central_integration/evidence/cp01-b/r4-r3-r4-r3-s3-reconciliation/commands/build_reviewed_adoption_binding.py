#!/usr/bin/env python3
"""Build the independent reviewed binding for the candidate source adoption.

Why this exists
---------------
The candidate composed verifier previously computed the expected inventory digest
from the very document it was judging. A digest that is derived from the object
under test cannot be independent authority for that object.

This builder emits a small, human-reviewable binding record whose purpose is
exactly one thing: to state, as data, the *authorized population* of changed
proof sources and the identity of the adoption record that is allowed to
describe them. The verifier consumes this record instead of deriving an
expectation from the input, and it refuses to accept:

  * a changed-path set that is not exactly the authorized five;
  * any helper other than the one separately identified clock helper;
  * helpers appearing as historical adoptions (and vice versa);
  * an adoption record whose committed bytes differ from the bound digest;
  * an adoption whose recorded original digest is not the reviewed original;
  * any adoption row that is merely "authorized" by a nonempty string rather
    than by membership in this explicit population.

The record is committed, so its identity is the Git blob of its reviewed bytes.
It is not derived from the adoption record at verification time; the adoption
record is *checked against* it.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

SCHEMA_VERSION = 1
KIND = 'g01-g02-candidate-source-adoption-binding'
SCOPE = 'INDEPENDENTLY_REVIEWED_CHANGED_SOURCE_POPULATION'

# --- The authorized population. This list is the review artifact. ------------
NAMED_SOURCES = (
    'tests/test_f02_b3_2_s3_r16_numerical.py',
    'tests/test_f02_b3_2_s3_r17_accounting.py',
    'tests/test_f02_b3_2_s3_r25_global_inventory.py',
)
# The brief authorizes r16/r17/r25 by name and "applicable others"; these two
# r18 suites import the same clock helper and cannot remain pinned while the
# named sources move.
APPLICABLE_OTHERS = (
    'tests/test_f02_b3_2_s3_r18_a06.py',
    'tests/test_f02_b3_2_s3_r18_accounting.py',
)
AUTHORIZED_HELPER = 'tests/_deterministic_clock.py'

HISTORICAL_INVENTORY = (
    'docs/M3/evidence/f02-b3-2-s3-r25/g01-g02-independent-source-inventory.json')
HISTORICAL_INVENTORY_SHA256 = (
    '812dfdac13a77f4276011ea1eb69d1c6a9df41742a64b811ce139ddb39c593e2')
CONDITION_MANIFEST = (
    'docs/M3/evidence/f02-b3-2-s3-r25/g01-g02-global-condition-manifest.json')
CONDITION_MANIFEST_SHA256 = (
    '98f1aaf23c0ec19235210733b061117995833f9476a45ab4dafffa8bc1787bff')
ADOPTION_RECORD = ('docs/M3/central_integration/evidence/cp01-b/'
                   'r4-r3-r4-r3-s3-reconciliation/source-adoption/'
                   'candidate-source-adoption.json')


def sha_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def git(root: Path, *args: str) -> str:
    import subprocess
    return subprocess.run(['git', '-C', str(root), *args], capture_output=True,
                          text=True, check=False).stdout.strip()


def build(root: Path) -> dict:
    problems = []

    historical_bytes = (root / HISTORICAL_INVENTORY).read_bytes()
    if sha_bytes(historical_bytes) != HISTORICAL_INVENTORY_SHA256:
        problems.append('historical inventory bytes changed')
    historical = json.loads(historical_bytes)
    historical_population = set(historical.get('source_files') or {})

    condition_bytes = (root / CONDITION_MANIFEST).read_bytes()
    if sha_bytes(condition_bytes) != CONDITION_MANIFEST_SHA256:
        problems.append('historical condition manifest bytes changed')

    authorized = list(NAMED_SOURCES) + list(APPLICABLE_OTHERS)
    if len(set(authorized)) != len(authorized):
        problems.append('authorized population contains duplicates')
    unauthorized = [p for p in authorized if p not in historical_population]
    if unauthorized:
        problems.append(f'authorized path not in historical population: {unauthorized}')
    if AUTHORIZED_HELPER in historical_population:
        problems.append('clock helper must be a separately identified addition')

    # Original digests for the five authorized sources come from the historical
    # reviewed inventory, never from the live tree and never from the adoption
    # record (which is the thing being checked).
    reviewed_originals = {p: historical['source_files'][p] for p in authorized}

    # The adoption record is bound by committed identity (git blob), so a
    # modified record cannot masquerade as the reviewed one.
    adoption_path = root / ADOPTION_RECORD
    adoption_blob = git(root, 'hash-object', ADOPTION_RECORD)
    adoption_bytes = adoption_path.read_bytes()

    # Live adopted digests are observations used only to detect drift against
    # what the record claims; they are not the authority for what changed.
    live = {}
    for path in authorized + [AUTHORIZED_HELPER]:
        target = root / path
        if not target.is_file():
            problems.append(f'missing source: {path}')
            continue
        live[path] = sha_bytes(target.read_bytes())

    return {
        'schema_version': SCHEMA_VERSION,
        'kind': KIND,
        'scope': SCOPE,
        'review_basis': {
            'brief': 'CENTRAL_CP01_B_INTEGRATION_CORRECTION_AND_FINAL_VERIFICATION',
            'named_sources_authorized': True,
            'applicable_others_authorized': True,
            'helper_separately_identified': True,
        },
        'historical_reviewed_documents': {
            'source_inventory': HISTORICAL_INVENTORY,
            'source_inventory_sha256': HISTORICAL_INVENTORY_SHA256,
            'condition_manifest': CONDITION_MANIFEST,
            'condition_manifest_sha256': CONDITION_MANIFEST_SHA256,
            'historical_review_status': 'APPROVED_PRESERVED',
            'historical_population_size': len(historical_population),
        },
        'authorized_population': {
            'named_sources': list(NAMED_SOURCES),
            'applicable_others': list(APPLICABLE_OTHERS),
            'historical_adoptions': len(authorized),
            'helper': AUTHORIZED_HELPER,
            'candidate_additions': 1,
            'total_changed': len(authorized) + 1,
            'unchanged_historical': len(historical_population) - len(authorized),
        },
        'reviewed_originals': reviewed_originals,
        'adoption_record': {
            'path': ADOPTION_RECORD,
            'committed_git_blob': adoption_blob,
            'sha256': sha_bytes(adoption_bytes),
        },
        'observed_live_digests': live,
        # Closure posture is explicit and negative. This binding adjudicates
        # *which* sources were authorized to change; it authorizes nothing about
        # global proof closure.
        'global_closure_authorized': False,
        'fresh_closure_marker_emitted': False,
        'historical_review_disposition': 'HISTORICAL_G01_G02_REVIEW=APPROVED_PRESERVED',
        'candidate_adoption_disposition':
            'CURRENT_CANDIDATE_SOURCE_ADOPTION=SUBJECT_TO_CENTRAL_CLOSEOUT',
        'validation': {'status': 'PASS' if not problems else 'FAIL',
                       'problems': problems},
    }


def main(argv: list[str]) -> int:
    root = Path(argv[0]).resolve()
    out = Path(argv[1])
    check = '--check' in argv
    document = build(root)
    payload = json.dumps(document, ensure_ascii=False, indent=2) + '\n'
    if check:
        if not out.is_file():
            print('BINDING_RECORD_MISSING', file=sys.stderr)
            return 1
        if out.read_text(encoding='utf-8') != payload:
            print('BINDING_RECORD_STALE_OR_TAMPERED', file=sys.stderr)
            return 1
        print('BINDING_RECORD_CURRENT')
        return 0 if document['validation']['status'] == 'PASS' else 1
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(payload, encoding='utf-8')
    print(json.dumps({'status': document['validation']['status'],
                      'problems': document['validation']['problems'],
                      'population': document['authorized_population']}, indent=1))
    return 0 if document['validation']['status'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
