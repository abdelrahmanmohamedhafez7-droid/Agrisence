#!/usr/bin/env python3
"""Build the package contract manifest and its root mirror.

Two filenames are required by the handoff instruction: `CONTRACT_MANIFEST.json` at the package root
and `manifests/contract-manifest.json` as the machine-readable sidecar. They must never disagree, so
both are generated here from the same authoritative JSON sources, and the root copy records the
SHA-256 of the sidecar it mirrors. Editing either file by hand is a packaging defect.

    python conformance/build_contract_manifest.py [--check]

Exit codes: 0 written (or verified with --check), 1 `--check` disagreed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SIDECAR = 'manifests/contract-manifest.json'
ROOT_MIRROR = 'CONTRACT_MANIFEST.json'
CHECKPOINT = 'P2_CP03_FINAL_TEAM_HANDOFF'
PACKAGE_VERSION = '0.1.0'
CLASSIFICATION = 'DEVELOPMENT_INTERFACE_HANDOFF_CANDIDATE'
INGEST_ROUTES = ('ep_v1_readings_post', 'ep_v1_readings_batch_post')
ELIGIBLE = ('ELIGIBLE_READ_ONLY_CANDIDATE', 'ELIGIBLE_CANDIDATE_AFTER_CONTRACT_REVIEW')


def load(relative):
    return json.loads((ROOT / relative).read_text(encoding='utf-8'))


def sha256_text(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def build():
    inventory = load('contracts/endpoint-inventory.json')
    contracts = load('contracts/proposed/contract-index.json')
    bindings = load('contracts/SCREEN_FIELD_BINDING_MATRIX.json')
    fixtures = load('fixtures/proposed/fixture-manifest.json') if (ROOT / 'fixtures/proposed/fixture-manifest.json').is_file() else None
    observed = load('fixtures/current/fixture-manifest.json')
    screens = load('design/screen-contracts.json')
    artifacts = load('manifests/artifact-manifest.json')

    routes = inventory['operations'] + inventory['source_only_routes']
    eligible = [r for r in routes if r['ui_exposure_eligibility'] in ELIGIBLE]
    flutter = [r for r in eligible if r['endpoint_id'] not in INGEST_ROUTES]
    excluded = [r for r in routes if r['ui_exposure_eligibility'] not in ELIGIBLE]
    by_class = {}
    for route in excluded:
        by_class.setdefault(route['ui_exposure_eligibility'], []).append(route['endpoint_id'])
    unresolved = [b for b in bindings['bindings'] if b['source_kind'] == 'UNRESOLVED_FAIL_CLOSED']

    return {
        'manifest': 'P2 AgriSense Flutter contract manifest',
        'checkpoint': CHECKPOINT,
        'package': {
            'name': 'AgriSense Flutter team handoff package',
            'version': PACKAGE_VERSION,
            'classification': CLASSIFICATION,
            'owned_root': 'Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/'
                          'AgriSense_Unified_Integration_V2/docs/M3/parallel/P2-flutter/',
            'team_guide': 'FLUTTER_TEAM_IMPLEMENTATION_AND_INTEGRATION_GUIDE.md',
            'delivery_checklist': 'TEAM_DELIVERY_CHECKLIST.md',
            'production_approved': False,
            'implemented_flutter_application_claimed': False,
        },
        'source_pins': {
            'repository': 'abdelrahmanmohamedhafez7-droid/Agrisence',
            'backend_base': inventory['source_commit'],
            'backend_base_tree': inventory['source_tree'],
            'api_version': inventory['api_version'],
            'openapi_version': inventory['openapi_version'],
            'openapi_document': 'contracts/openapi-current.json',
            'openapi_sha256': '8c86923bf41a9c2d5d220ca948dafe1fb1dc46c963aa5a8faeda5089df431cf8',
            'published_r3_entry': 'c8b497cc62f2949009dda33016fab433e2c6d77b',
        },
        'contract_categories': {
            'current_mounted_routes': {
                'count': len(routes),
                'openapi_operations': inventory['operation_count'],
                'openapi_paths': inventory['openapi_path_count'],
                'component_schemas': 22,
                'schema_hidden_routes': inventory['schema_hidden_runtime_method_path_count'],
                'production_eligible': inventory['production_exposure_policy']['production_eligible_route_count'],
                'inventory': 'contracts/endpoint-inventory.json',
                'openapi': 'contracts/openapi-current.json',
                'schemas': 'schemas/current/',
            },
            'development_candidate_routes': {
                'inventory_eligible': len(eligible),
                'flutter_consumable': len(flutter),
                'excluded_from_flutter_surface': {
                    'telemetry_ingest_not_a_farmer_action': list(INGEST_ROUTES),
                },
                'boundary_note': 'inventory eligibility is not product authorization: telemetry ingest '
                                 'belongs to devices and internal adapters, never to the farmer application',
                'index': 'integration/CURRENT_API_CONSUMER_INDEX.md',
            },
            'excluded_routes': {
                'count': len(excluded),
                'by_class': {name: sorted(ids) for name, ids in sorted(by_class.items())},
            },
            'current_observed_runtime': {
                'fixture_count': observed['fixture_count'],
                'manifest': 'fixtures/current/fixture-manifest.json',
                'classification': 'CURRENT_OBSERVED (8 GETs) + one observed negative validation (422)',
            },
            'proposed_contracts': {
                'count': len(contracts['contracts']),
                'version': 'V1',
                'classification': 'PROPOSED_MOCK_ONLY',
                'async_contracts': sorted(c['contract_id'] for c in contracts['contracts'] if c.get('async')),
                'schemas': 'schemas/proposed/',
                'schema_count': sum(1 for _ in (ROOT / 'schemas/proposed').rglob('*.json')),
                'fixtures': 'fixtures/proposed/',
                'fixture_count': fixtures['fixture_count'] if fixtures else None,
                'index': 'contracts/proposed/contract-index.json',
                'production_approved': 0,
            },
            'scenario_only_mock_surfaces': {
                'classification': 'MOCK_ONLY',
                'paths': ['/mock/scenario/session', '/mock/scenario/state', '/mock/scenario/journeys',
                          '/mock/scenario/operations/{id}', '/mock/scenario/operations/{id}/advance',
                          '/mock/scenario/lifecycles/{id}', '/mock/reset'],
                'never_a_product_api': True,
            },
        },
        'field_qualification': {
            'matrix': 'contracts/SCREEN_FIELD_BINDING_MATRIX.json',
            'total_bindings': len(bindings['bindings']),
            'unresolved_fail_closed': len(unresolved),
            'guidance': 'integration/FLUTTER_ADAPTER_CONTRACT.md §15 and the team guide §I.1',
            'screens': screens['screen_count'],
            'production_approved_screens': screens['production_exposure_approved_count'],
        },
        'compatibility': {
            'package_version': PACKAGE_VERSION,
            'fixed_for_this_handoff': True,
            'additive_change_policy': 'new optional field or new enum value (treated as unknown) is compatible',
            'breaking_change_policy': 'field removal, rename, unit change or enum narrowing fails closed and '
                                      'requires a new contract version',
            'unknown_enum_behaviour': 'UnknownBackendEnum(raw) rendered as an unrecognised value, never defaulted',
        },
        'integrity': {
            'artifact_manifest': 'manifests/artifact-manifest.json',
            'artifact_count': artifacts['artifact_count'],
            'transfer_inventory': 'evidence/cp03/transfer-inventory.json',
        },
        'sidecars': {
            'contracts/endpoint-inventory.json': 'every mounted route, eligibility and exclusion class',
            'contracts/openapi-current.json': 'pinned OpenAPI 3.1.0 document (hash pinned above)',
            'contracts/SCREEN_FIELD_BINDING_MATRIX.json': 'field ownership for 112 bindings',
            'contracts/proposed/contract-index.json': 'the 27 proposed contracts with schema and fixture refs',
            'contracts/proposed/FIELD_REQUIREMENTS.json': 'typed requirements for proposed fields',
            'schemas/proposed/schema-manifest.json': 'every proposed schema with its id and digest',
            'fixtures/proposed/fixture-manifest.json': 'every synthetic fixture with its digest',
            'fixtures/current/fixture-manifest.json': 'the nine observed fixtures with their digests',
            'design/screen-contracts.json': 'the 40 screen contracts this manifest indexes',
            'design/journey-screen-map.json': 'the six journeys and their ordered screens',
            'integration/CURRENT_API_CONSUMER_INDEX.md': 'the 57-route reconciliation and the Flutter boundary',
            'manifests/artifact-manifest.json': 'integrity of every file in the package',
        },
        'filename_map': {
            'CONTRACT_MANIFEST.json': 'root mirror of manifests/contract-manifest.json (same content, plus this map)',
            'manifests/contract-manifest.json': 'authoritative machine-readable contract manifest',
            'manifests/artifact-manifest.json': 'file integrity manifest; not a contract manifest',
            'FLUTTER_TEAM_IMPLEMENTATION_AND_INTEGRATION_GUIDE.md': 'authoritative team guide',
            'TEAM_DELIVERY_CHECKLIST.md': 'mandatory delivery checklist',
        },
        'approvals': {
            'production_eligible_routes': inventory['production_exposure_policy']['production_eligible_route_count'],
            'production_approved_screens': screens['production_exposure_approved_count'],
            'production_approved_proposed_contracts': 0,
            'lane_accepted': (load('CP04_ACCEPTANCE.json').get('verdict') == 'LANE_ACCEPTED_BOUNDED' if (ROOT / 'CP04_ACCEPTANCE.json').is_file() else False),
            'project_accepted': False,
            'external_team_released': False,
        },
    }


def write(document, mirror_sha=None):
    sidecar = ROOT / SIDECAR
    sidecar.parent.mkdir(parents=True, exist_ok=True)
    sidecar_text = json.dumps(document, ensure_ascii=False, indent=2) + '\n'
    sidecar.write_text(sidecar_text, encoding='utf-8')
    mirror = dict(document)
    mirror['root_mirror'] = {
        'mirrors': SIDECAR,
        'mirrored_sha256': sha256_text(sidecar_text),
        'policy': 'both files are generated by conformance/build_contract_manifest.py; a mismatch is a '
                  'packaging defect, not an editorial choice',
    }
    (ROOT / ROOT_MIRROR).write_text(json.dumps(mirror, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args(argv)
    document = build()
    if args.check:
        sidecar = json.loads((ROOT / SIDECAR).read_text(encoding='utf-8'))
        mirror = json.loads((ROOT / ROOT_MIRROR).read_text(encoding='utf-8'))
        sidecar_sha = hashlib.sha256((ROOT / SIDECAR).read_bytes()).hexdigest()
        report = {
            'sidecar_matches': sidecar == document,
            'mirror_records_current_sidecar_sha256': mirror.get('root_mirror', {}).get('mirrored_sha256') == sidecar_sha,
            'mirror_matches_sidecar': {k: v for k, v in mirror.items() if k != 'root_mirror'} == sidecar,
        }
        print(json.dumps(report, indent=2))
        return 0 if all(report.values()) else 1
    write(document)
    print(json.dumps({'sidecar': SIDECAR, 'root_mirror': ROOT_MIRROR,
                      'flutter_consumable_routes': document['contract_categories']
                      ['development_candidate_routes']['flutter_consumable'],
                      'proposed_contracts': document['contract_categories']['proposed_contracts']['count']}, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
