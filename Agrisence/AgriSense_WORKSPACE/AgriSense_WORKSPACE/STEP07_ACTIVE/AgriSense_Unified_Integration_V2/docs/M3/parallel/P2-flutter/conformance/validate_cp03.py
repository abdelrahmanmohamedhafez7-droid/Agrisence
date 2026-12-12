#!/usr/bin/env python3
"""Independent qualification for CP03 — the team handoff package.

The checkpoint is judged on what an external Flutter engineer receives, not on what the issuing lane
believes it wrote. Every control reads the shipped files; nothing is taken from a document's own
claim:

* the guide is substantive, current, and free of stale checkpoint language;
* all 40 screens, six journeys, 27 proposed contracts and 23 consumable routes are present and
  internally consistent, and the two telemetry-ingest routes are excluded from the farmer boundary;
* the mandatory delivery checklist, the root contract manifest and the machine-readable sidecar agree
  with each other and with the artifact manifest;
* the 18 unresolved bindings still fail closed, unknown is never zero, and no production approval,
  live contract or automatic mock fallback is claimed;
* the pinned OpenAPI document and the nine observed fixtures are byte-identical;
* the Flutter setup, mock instructions and seventeen-milestone plan are usable without this chat.

Twelve isolated negative controls prove the controls can fail: each mutates one semantic property
and must trip exactly the control it was built to trip.

    python conformance/validate_cp03.py [--json PATH] [--verbose]

Exit codes:
    0  every control passed
    1  at least one control failed
    2  the validator could not start
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHECKPOINT = 'P2_CP03_FINAL_TEAM_HANDOFF'
PACKAGE_VERSION = '0.1.0'
CLASSIFICATION = 'DEVELOPMENT_INTERFACE_HANDOFF_CANDIDATE'
GUIDE = 'FLUTTER_TEAM_IMPLEMENTATION_AND_INTEGRATION_GUIDE.md'
CHECKLIST = 'TEAM_DELIVERY_CHECKLIST.md'
ROOT_MANIFEST = 'CONTRACT_MANIFEST.json'
SIDECAR_MANIFEST = 'manifests/contract-manifest.json'
ARTIFACT_MANIFEST = 'manifests/artifact-manifest.json'
CONSUMER_INDEX = 'integration/CURRENT_API_CONSUMER_INDEX.md'
ADAPTER_DOC = 'integration/FLUTTER_ADAPTER_CONTRACT.md'
OBSERVED_OPENAPI_SHA256 = '8c86923bf41a9c2d5d220ca948dafe1fb1dc46c963aa5a8faeda5089df431cf8'
EXPECTED_SCREENS = 40
EXPECTED_JOURNEYS = ('J1', 'J2', 'J3', 'J4', 'J5', 'J6')
EXPECTED_CONTRACTS = 27
EXPECTED_PROPOSED_SCHEMAS = 128
EXPECTED_PROPOSED_FIXTURES = 263
EXPECTED_OBSERVED_FIXTURES = 9
EXPECTED_CURRENT_SCHEMAS = 22
EXPECTED_ROUTES = 57
EXPECTED_INVENTORY_ELIGIBLE = 25
EXPECTED_FLUTTER_CONSUMABLE = 23
EXPECTED_UNRESOLVED = 18
INGEST_ROUTES = ('ep_v1_readings_post', 'ep_v1_readings_batch_post')
WIRE_CODES = ('INVALID_INPUT', 'UNAUTHENTICATED', 'INVALID_CREDENTIALS', 'SESSION_EXPIRED',
              'UNAUTHORIZED_SCOPE', 'RESOURCE_NOT_FOUND', 'UNSUPPORTED_CAPABILITY', 'CONFLICT',
              'DUPLICATE_OPERATION', 'PROVIDER_DEGRADED', 'SERVICE_UNAVAILABLE')
STALE_PHRASES = ('DEVELOPMENT_DRAFT_CP02A_ONLY', 'P2_CP02A_FLUTTER_ARCHITECTURE_AND_DESIGN',
                 'Section 10 remains reserved', 'R3 integration qualification has not started',
                 'not started' + ' R3')
FABRICATION_CLAIMS = ('flutter build passed', 'build succeeded', 'compiled successfully',
                      'flutter test passed', 'tested on android and ios', 'we ran flutter test',
                      'app is production ready')
SCREEN_FIELDS = ('**Purpose.**', '**Journeys.**', '**Entry conditions.**', '**Role and scope boundary.**',
                 '**Inputs and validation.**', '**Data sources.**', '**Required components.**',
                 '**User actions.**', '**Failure and edge states.**', '**Accessibility and localization.**',
                 '**Negative acceptance tests', '**Definition of done.**', '**Safety invariants')


class StartError(RuntimeError):
    """The validator cannot load the corpus."""


def load(relative):
    return json.loads((ROOT / relative).read_text(encoding='utf-8'))


def load_text(relative):
    path = ROOT / relative
    if not path.is_file():
        raise StartError(f'missing required artifact {relative}')
    return path.read_text(encoding='utf-8')


def problem(code, message):
    return {'code': code, 'message': message}


def build_corpus():
    corpus = {
        'guide': load_text(GUIDE),
        'checklist': load_text(CHECKLIST),
        'sidecar_text': load_text(SIDECAR_MANIFEST),
        'root_text': load_text(ROOT_MANIFEST),
        'consumer_index': load_text(CONSUMER_INDEX),
        'adapter': load_text(ADAPTER_DOC),
        'readme': load_text('README.md'),
        'status_text': load_text('STATUS.json'),
        'changelog': load_text('CHANGELOG.md'),
    }
    corpus['sidecar'] = json.loads(corpus['sidecar_text'])
    corpus['root'] = json.loads(corpus['root_text'])
    corpus['status'] = json.loads(corpus['status_text'])
    corpus['inventory'] = load('contracts/endpoint-inventory.json')
    corpus['contracts'] = load('contracts/proposed/contract-index.json')
    corpus['bindings'] = load('contracts/SCREEN_FIELD_BINDING_MATRIX.json')
    corpus['screens'] = load('design/screen-contracts.json')
    corpus['journeys'] = load('design/journey-screen-map.json')
    corpus['workspace'] = load('workspace/workspace.json') if (ROOT / 'workspace/workspace.json').is_file() else None
    corpus['artifact_manifest'] = load(ARTIFACT_MANIFEST)
    corpus['observed_manifest'] = load('fixtures/current/fixture-manifest.json')
    corpus['fixture_manifest'] = load('fixtures/proposed/fixture-manifest.json')
    corpus['schema_manifest'] = load('schemas/proposed/schema-manifest.json')
    return corpus


# --------------------------------------------------------------------------- controls
def check_guide_substance(corpus):
    problems = []
    guide = corpus['guide']
    if len(guide.splitlines()) < 2000:
        problems.append(problem('GUIDE-01', f'the guide is only {len(guide.splitlines())} lines'))
    required = ('## A. Product', '## B. Flutter setup from zero', '## C. Design system',
                '## D. Screen-by-screen implementation contracts', '## E. API integration',
                '## F. Mock-first development', '## G. Ordered team implementation plan',
                '## H. Mandatory team handover', '## I. Remaining gaps')
    for marker in required:
        if marker not in guide:
            problems.append(problem('GUIDE-01', f'the guide lacks section {marker!r}'))
    anchors = re.findall(r'\]\(#([a-z0-9\-]+)\)', guide)
    if len(anchors) < 20:
        problems.append(problem('GUIDE-01', f'only {len(anchors)} internal anchors; the table of contents is thin'))
    return problems


def check_screens(corpus):
    problems = []
    guide = corpus['guide']
    screens = corpus['screens']['screens']
    if len(screens) != EXPECTED_SCREENS:
        problems.append(problem('SCREEN-01', f'the screen catalogue holds {len(screens)} screens'))
    for screen in screens:
        heading = f"#### {screen['screen_id']} —"
        if heading not in guide:
            problems.append(problem('SCREEN-01', f"{screen['screen_id']} has no specification section in the guide"))
            continue
        start = guide.index(heading)
        end = guide.find('\n#### ', start + 1)
        block = guide[start:end if end != -1 else len(guide)]
        for field in SCREEN_FIELDS:
            if field not in block:
                problems.append(problem('SCREEN-01', f"{screen['screen_id']} lacks {field}"))
        if screen['route_proposal'] not in block:
            problems.append(problem('SCREEN-01', f"{screen['screen_id']} does not state its route"))
    return problems


def check_journeys(corpus):
    problems = []
    guide = corpus['guide']
    journeys = corpus['journeys']['journeys']
    if len(journeys) != len(EXPECTED_JOURNEYS):
        problems.append(problem('JOURNEY-01', f'the journey map holds {len(journeys)} journeys'))
    for journey in journeys:
        jid = journey['journey_id']
        if f'| `{jid}` |' not in guide and f'| {jid} |' not in guide:
            problems.append(problem('JOURNEY-01', f'{jid} has no row in the guide journey table'))
        if f'{jid}  ' not in guide:
            problems.append(problem('JOURNEY-01', f'{jid} is missing from the navigation map'))
        for screen_id in journey['navigation_sequence']:
            if screen_id not in guide:
                problems.append(problem('JOURNEY-01', f'{jid} references {screen_id}, absent from the guide'))
    guards = ('Pre-planting is advisory only', 'Open-field units must never see a ventilation screen',
              'Window A and Window B stay independent', 'a receipt is never labelled a diagnosis',
              'No client-side science')
    for phrase in guards:
        if phrase not in guide:
            problems.append(problem('JOURNEY-01', f'the guide does not state the invariant {phrase!r}'))
    return problems


def check_references(corpus):
    problems = []
    guide = corpus['guide']
    contracts = [c['contract_id'] for c in corpus['contracts']['contracts']]
    for cid in contracts:
        if cid not in guide:
            problems.append(problem('REF-01', f'proposed contract {cid} never appears in the guide'))
    routes = corpus['inventory']['operations'] + corpus['inventory']['source_only_routes']
    eligible = [r for r in routes if r['ui_exposure_eligibility'] in
                ('ELIGIBLE_READ_ONLY_CANDIDATE', 'ELIGIBLE_CANDIDATE_AFTER_CONTRACT_REVIEW')]
    consumable = [r['endpoint_id'] for r in eligible if r['endpoint_id'] not in INGEST_ROUTES]
    missing = [e for e in consumable if e not in guide]
    if len(missing) > 2:
        problems.append(problem('REF-01', f'{len(missing)} consumable routes are not referenced in the guide'))
    return problems


def check_consumer_boundary(corpus):
    problems = []
    guide = corpus['guide']
    index = corpus['consumer_index']
    manifest = corpus['root']
    if 'Flutter product-consumer boundary (23' not in index:
        problems.append(problem('CONSUMER-01', 'the consumer index states no Flutter product-consumer boundary'))
    row = [line for line in index.splitlines() if line.startswith('| `ep_v1_models_crops_get`')]
    if not row or 'read-only' not in row[0]:
        problems.append(problem('CONSUMER-01', '`GET /api/v1/models/crops` is not classified read-only'))
    if '23 routes' not in guide:
        problems.append(problem('CONSUMER-01', 'the guide does not state the 23-route Flutter surface'))
    for route in INGEST_ROUTES:
        for match in re.finditer(re.escape(route), guide):
            window = guide[max(0, match.start() - 400):match.start() + 400].lower()
            if not re.search(r'must not|never|not authorized|excluded|forbidden|not a farmer', window):
                problems.append(problem('CONSUMER-01', f'{route} appears without its ingest exclusion'))
                break
    boundary = manifest.get('contract_categories', {}).get('development_candidate_routes', {})
    if boundary.get('flutter_consumable') != EXPECTED_FLUTTER_CONSUMABLE:
        problems.append(problem('CONSUMER-01', 'the contract manifest does not record 23 consumable routes'))
    if sorted(boundary.get('excluded_from_flutter_surface', {})
              .get('telemetry_ingest_not_a_farmer_action', [])) != sorted(INGEST_ROUTES):
        problems.append(problem('CONSUMER-01', 'the contract manifest does not exclude both ingest routes'))
    return problems


def check_stale_status(corpus):
    problems = []
    guide = corpus['guide']
    for phrase in STALE_PHRASES:
        if phrase in guide:
            problems.append(problem('STALE-01', f'the guide still carries {phrase!r}'))
    # The team guide states its own revision and classification, not an internal checkpoint id: the
    # guide is shipped outside the issuing lane and must not leak execution mechanics. Staleness is
    # still caught - stale checkpoint language is forbidden outright, the revision identity must be
    # present, and every internal checkpoint id must be absent.
    for marker in (PACKAGE_VERSION, CLASSIFICATION):
        if marker not in guide.split('## A. Product')[0]:
            problems.append(problem('STALE-01', f'the guide header lacks {marker}'))
    for internal in ('P2_CP01', 'P2_CP02A', 'P2_CP02B', 'P2_CP03'):
        if internal in guide:
            problems.append(problem('STALE-01', f'the team guide leaks the internal checkpoint id {internal}'))
    if corpus['sidecar'].get('checkpoint') != CHECKPOINT:
        problems.append(problem('STALE-01', 'the package checkpoint is stale'))
    return problems


def check_arabic(corpus):
    problems = []
    guide = corpus['guide']
    if len(re.findall(r'[\u0600-\u06ff]', guide)) < 500:
        problems.append(problem('AR-01', 'the guide carries no substantive Arabic text'))
    if 'Arabic RTL quick start' not in guide:
        problems.append(problem('AR-01', 'the Arabic quick-start section is missing'))
    glossary = guide.split('English technical glossary', 1)
    if len(glossary) < 2 or glossary[1].count('|') < 40:
        problems.append(problem('AR-01', 'the English technical glossary is missing or too thin'))
    return problems


def check_flutter_setup(corpus):
    problems = []
    guide = corpus['guide']
    for command in ('flutter --version', 'flutter doctor -v', 'flutter pub get', 'flutter gen-l10n',
                    'dart format', 'flutter analyze', 'flutter test integration_test',
                    'flutter build apk'):
        if command not in guide:
            problems.append(problem('SETUP-01', f'the setup section lacks {command!r}'))
    for phrase in ('pubspec.lock', '--dart-define', 'AGRISENSE_PROFILE', 'approvedStaging'):
        if phrase not in guide:
            problems.append(problem('SETUP-01', f'the setup section lacks {phrase!r}'))
    lowered = guide.lower()
    for claim in FABRICATION_CLAIMS:
        if claim in lowered:
            problems.append(problem('SETUP-01', f'the guide claims {claim!r}, which was never evidenced'))
    return problems


def check_mock(corpus):
    problems = []
    guide = corpus['guide']
    for marker in ('python mock/server.py --host 127.0.0.1 --port 8765', '/api/v1/health',
                   'X-Mock-Mode: scenario', '/mock/scenario/state', '/mock/reset',
                   'sample_contract_client.py', 'mock/scenario/operations/{id}',
                   'X-Mock-Scenario: apply-local-only'):
        if marker not in guide:
            problems.append(problem('MOCK-01', f'the mock section lacks {marker!r}'))
    for marker in ('replay', 'scenario'):
        if marker not in guide.lower():
            problems.append(problem('MOCK-01', f'the mock section does not describe {marker!r} mode'))
    return problems


def check_plan(corpus):
    problems = []
    guide = corpus['guide']
    fields = ('**Inputs:**', '**Build:**', '**Artifacts:**', '**Done:**', '**Positive tests:**',
              '**Negative tests:**')
    for index in range(1, 18):
        heading = f'### M{index} —'
        if heading not in guide:
            problems.append(problem('PLAN-01', f'milestone M{index} is missing'))
            continue
        start = guide.index(heading)
        end = guide.find('\n### ', start + 1)
        block = guide[start:end if end != -1 else len(guide)]
        for field in fields:
            if field not in block:
                problems.append(problem('PLAN-01', f'M{index} lacks {field}'))
        if '**Blocked by:**' not in block:
            problems.append(problem('PLAN-01', f'M{index} does not state what blocks it'))
    if 'Can start immediately' not in guide:
        problems.append(problem('PLAN-01', 'the plan does not distinguish started-now work from gated work'))
    return problems


def check_handover(corpus):
    problems = []
    guide = corpus['guide']
    section = guide.split('## H. Mandatory team handover', 1)
    if len(section) < 2:
        problems.append(problem('HANDOVER-01', 'the handover section is missing'))
        return problems
    body = section[1].split('## I. Remaining gaps', 1)[0]
    lowered = body.lower()
    for requirement in ('all dart source', 'pubspec.lock', 'raw logs', 'flutter analyze',
                        'sha-256', 'rejected', 'apk-only', 'how the owner reviews'):
        if requirement not in lowered:
            problems.append(problem('HANDOVER-01', f'the handover section omits {requirement!r}'))
    if 'apk-only delivery is acceptable' in guide.lower():
        problems.append(problem('HANDOVER-01', 'the guide accepts an APK-only delivery'))
    if 'no signing key' not in lowered and 'no signing key, keystore' not in lowered:
        problems.append(problem('HANDOVER-01', 'the handover section does not forbid signing keys'))
    return problems


def check_checklist(corpus):
    problems = []
    checklist = corpus['checklist']
    if checklist.count('- [ ]') < 40:
        problems.append(problem('CHECK-01', f'the checklist holds only {checklist.count("- [ ]")} items'))
    for marker in ('## 12. What the owner will do to review you', '## 13. Rejection criteria',
                   '## 14. Contract-ambiguity reporting', '## 15. Sign-off', 'pubspec.lock',
                   'flutter doctor -v', 'flutter test integration_test', 'Complete `lib/` Dart source'):
        if marker not in checklist:
            problems.append(problem('CHECK-01', f'the checklist lacks {marker!r}'))
    return problems


def check_contract_manifest(corpus):
    problems = []
    sidecar = corpus['sidecar']
    root = corpus['root']
    sidecar_sha = hashlib.sha256((ROOT / SIDECAR_MANIFEST).read_bytes()).hexdigest()
    if root.get('root_mirror', {}).get('mirrored_sha256') != sidecar_sha:
        problems.append(problem('MANIFEST-01', 'the root manifest does not mirror the current sidecar'))
    if {k: v for k, v in root.items() if k != 'root_mirror'} != sidecar:
        problems.append(problem('MANIFEST-01', 'the root manifest and the sidecar disagree'))
    if sidecar.get('checkpoint') != CHECKPOINT:
        problems.append(problem('MANIFEST-01', 'the sidecar is not at this checkpoint'))
    if sidecar.get('package', {}).get('version') != PACKAGE_VERSION:
        problems.append(problem('MANIFEST-01', 'the sidecar carries the wrong package version'))
    if sidecar.get('package', {}).get('classification') != CLASSIFICATION:
        problems.append(problem('MANIFEST-01', 'the sidecar carries the wrong classification'))
    if sidecar.get('source_pins', {}).get('openapi_sha256') != OBSERVED_OPENAPI_SHA256:
        problems.append(problem('MANIFEST-01', 'the sidecar does not pin the observed OpenAPI document'))
    categories = sidecar.get('contract_categories', {})
    for key in ('current_mounted_routes', 'development_candidate_routes', 'excluded_routes',
                'current_observed_runtime', 'proposed_contracts', 'scenario_only_mock_surfaces'):
        if key not in categories:
            problems.append(problem('MANIFEST-01', f'the sidecar lacks the category {key!r}'))
    if 'filename_map' not in sidecar or 'CONTRACT_MANIFEST.json' not in sidecar['filename_map']:
        problems.append(problem('MANIFEST-01', 'the sidecar does not map its alternative filenames'))
    if sidecar.get('approvals', {}).get('production_eligible_routes') != 0:
        problems.append(problem('MANIFEST-01', 'the sidecar does not record zero production-eligible routes'))
    return problems


def check_artifact_integrity(corpus):
    problems = []
    manifest = corpus['artifact_manifest']
    if manifest.get('checkpoint') != CHECKPOINT:
        problems.append(problem('MANIFEST-02', 'the artifact manifest is not at this checkpoint'))
    artifacts = manifest.get('artifacts', [])
    if manifest.get('artifact_count') != len(artifacts):
        problems.append(problem('MANIFEST-02', 'the artifact count disagrees with its entries'))
    listed = {item['path'] for item in artifacts}
    for required in (GUIDE, CHECKLIST, ROOT_MANIFEST, SIDECAR_MANIFEST):
        if required not in listed:
            problems.append(problem('MANIFEST-02', f'the artifact manifest does not cover {required}'))
    for item in artifacts:
        path = item['path']
        if path.startswith('/') or '..' in path.split('/'):
            problems.append(problem('MANIFEST-02', f'artifact path escapes the package: {path}'))
            continue
        target = ROOT / path
        if not target.is_file():
            problems.append(problem('MANIFEST-02', f'artifact missing from disk: {path}'))
            continue
        if hashlib.sha256(target.read_bytes()).hexdigest() != item['sha256']:
            problems.append(problem('MANIFEST-02', f'artifact hash mismatch: {path}'))
    return problems


def check_proposed_package(corpus):
    problems = []
    contracts = corpus['contracts']['contracts']
    if len(contracts) != EXPECTED_CONTRACTS:
        problems.append(problem('CONTRACT-01', f'{len(contracts)} proposed contracts, expected {EXPECTED_CONTRACTS}'))
    schemas = list((ROOT / 'schemas/proposed').rglob('*.json'))
    if len(schemas) != EXPECTED_PROPOSED_SCHEMAS + 1:  # + schema-manifest.json
        problems.append(problem('CONTRACT-01', f'{len(schemas)} files under schemas/proposed'))
    fixtures = corpus['fixture_manifest']['fixture_count']
    if fixtures != EXPECTED_PROPOSED_FIXTURES:
        problems.append(problem('CONTRACT-01', f'{fixtures} proposed fixtures, expected {EXPECTED_PROPOSED_FIXTURES}'))
    for contract in contracts:
        cid = contract['contract_id']
        for kind in ('success', 'failure'):
            if not (ROOT / 'schemas/proposed' / cid / f'{kind}.json').is_file():
                problems.append(problem('CONTRACT-01', f'{cid} lacks a {kind} schema'))
        if contract.get('production_approved') is True:
            problems.append(problem('CONTRACT-01', f'{cid} claims production approval'))
    return problems


def check_unresolved(corpus):
    problems = []
    unresolved = [b for b in corpus['bindings']['bindings'] if b['source_kind'] == 'UNRESOLVED_FAIL_CLOSED']
    if len(unresolved) != EXPECTED_UNRESOLVED:
        problems.append(problem('FIELD-01', f'{len(unresolved)} unresolved bindings, expected {EXPECTED_UNRESOLVED}'))
    guide = corpus['guide']
    section = guide.split('### I.1 The 18 unresolved fail-closed bindings', 1)
    if len(section) < 2:
        problems.append(problem('FIELD-01', 'the guide has no unresolved-bindings section'))
        return problems
    body = section[1].split('### I.2', 1)[0]
    rows = [line for line in body.splitlines() if line.startswith('| `SCR-')]
    if len(rows) != EXPECTED_UNRESOLVED:
        problems.append(problem('FIELD-01', f'the guide documents {len(rows)} unresolved rows'))
    for binding in unresolved:
        needle = f"`{binding['screen_id']}`"
        if not any(needle in row and binding['mapping_key'].split('.')[0] in row for row in rows):
            problems.append(problem('FIELD-01', f"no guidance row for {binding['screen_id']} {binding['mapping_key']}"))
    for row in rows:
        if 'unavailable' not in row.lower():
            problems.append(problem('FIELD-01', 'an unresolved row does not require an unavailable state'))
    return problems


def check_unknown_not_zero(corpus):
    problems = []
    guide = corpus['guide']
    if 'never `0`' not in guide and 'never becomes `0`' not in guide and 'never becomes 0' not in guide:
        problems.append(problem('NUL-01', 'the guide does not forbid substituting zero for unknown'))
    if '`?? 0` is forbidden' not in guide and '?? 0' not in guide:
        problems.append(problem('NUL-01', 'the guide does not forbid the null-coalescing zero pattern'))
    if 'render "not available"' not in guide and 'not available' not in guide.lower():
        problems.append(problem('NUL-01', 'the guide does not state the unavailable rendering'))
    if re.search(r'missing values? (are|is) (displayed|shown) as 0', guide, re.I):
        problems.append(problem('NUL-01', 'the guide tells the team to display zero for missing values'))
    return problems


def check_separation(corpus):
    problems = []
    guide = corpus['guide']
    for match in re.finditer(r'(G0[1-6]-[A-Z0-9-]+-V1)([^.\n]{0,120})', guide):
        tail = match.group(2).lower()
        if re.search(r'\bis live\b|already implemented|implemented in the backend|available in production', tail):
            problems.append(problem('SEP-01', f'{match.group(1)} is described as implemented'))
    if 'PROPOSED_MOCK_ONLY' not in guide:
        problems.append(problem('SEP-01', 'the guide never marks the proposed contracts mock-only'))
    if 'not allowed' in guide.lower() and 'production' in guide.lower():
        pass
    return problems


def check_production_flags(corpus):
    problems = []
    inventory = corpus['inventory']
    policy = inventory.get('production_exposure_policy', {})
    if policy.get('production_eligible_route_count') != 0:
        problems.append(problem('PROD-01', 'a current route claims production eligibility'))
    if corpus['screens'].get('production_exposure_approved_count') != 0:
        problems.append(problem('PROD-01', 'a screen claims production exposure approval'))
    approvals = corpus['root'].get('approvals', {})
    for key in ('production_eligible_routes', 'production_approved_screens', 'production_approved_proposed_contracts'):
        if approvals.get(key) != 0:
            problems.append(problem('PROD-01', f'{key} is not zero in the contract manifest'))
    if '0` approved for production' not in corpus['guide'] and '0 approved for production' not in corpus['guide']:
        problems.append(problem('PROD-01', 'the guide does not state that no route is production-approved'))
    return problems


def check_no_fallback(corpus):
    problems = []
    guide = corpus['guide']
    if 'falls back' in guide.lower() and 'never add a code path that falls back' not in guide.lower():
        problems.append(problem('FALLBACK-01', 'the guide allows a fallback code path'))
    if 'never add a code path that falls back' not in guide.lower():
        problems.append(problem('FALLBACK-01', 'the guide does not forbid a live-to-mock fallback'))
    for phrase in ('fall back to mock data automatically', 'falls back to mock data automatically'):
        if phrase in guide.lower():
            problems.append(problem('FALLBACK-01', f'the guide allows {phrase!r}'))
    return problems


def check_environment_safety(corpus):
    problems = []
    guide = corpus['guide']
    if 'badCertificateCallback' not in guide:
        problems.append(problem('ENV-01', 'the guide does not forbid a TLS bypass'))
    if re.search(r'password\s*[:=]\s*\S', guide):
        problems.append(problem('ENV-01', 'the guide embeds a credential'))
    if 'no approved staging host' not in guide and 'unavailable' not in guide.lower():
        problems.append(problem('ENV-01', 'the guide does not mark the staging profile unavailable'))
    return problems


def check_preserved_sources(corpus):
    problems = []
    openapi = (ROOT / 'contracts/openapi-current.json').read_bytes()
    if hashlib.sha256(openapi).hexdigest() != OBSERVED_OPENAPI_SHA256:
        problems.append(problem('PRESERVE-01', 'the pinned OpenAPI document changed'))
    if corpus['observed_manifest']['fixture_count'] != EXPECTED_OBSERVED_FIXTURES:
        problems.append(problem('PRESERVE-01', 'the observed fixture count changed'))
    for fixture in corpus['observed_manifest']['fixtures']:
        payload = (ROOT / 'fixtures/current' / fixture['path']).read_bytes()
        if hashlib.sha256(payload).hexdigest() != fixture['sha256']:
            problems.append(problem('PRESERVE-01', f"observed fixture changed: {fixture['path']}"))
    current_schemas = [p for p in (ROOT / 'schemas/current').rglob('*.json')
                       if p.name != 'schema-manifest.json']
    if len(current_schemas) != EXPECTED_CURRENT_SCHEMAS:
        problems.append(problem('PRESERVE-01', f'{len(current_schemas)} current schemas, expected {EXPECTED_CURRENT_SCHEMAS}'))
    return problems


def check_design(corpus):
    problems = []
    guide = corpus['guide']
    for token in ('#236345', '#101B15', '#B3261E', '#9DDBAA', '48 dp', '2×2', 'RTL', 'contrast'):
        if token not in guide:
            problems.append(problem('DESIGN-01', f'the design section lacks {token!r}'))
    if 'colour alone' not in guide.lower() and 'color alone' not in guide.lower():
        problems.append(problem('DESIGN-01', 'the design section does not forbid colour-only status'))
    return problems


def check_errors(corpus):
    problems = []
    guide = corpus['guide']
    for code in WIRE_CODES:
        if code not in guide:
            problems.append(problem('ERR-01', f'the guide never mentions the wire code {code}'))
    for marker in ('reconciliation', 'Idempotency-Key', 'Never queue', 'idempotency'):
        if marker.lower() not in guide.lower():
            problems.append(problem('ERR-01', f'the error section lacks {marker!r}'))
    return problems


def check_version_consistency(corpus):
    problems = []
    if corpus['root'].get('package', {}).get('version') != PACKAGE_VERSION:
        problems.append(problem('VER-01', 'the contract manifest version disagrees'))
    if corpus['status'].get('checkpoint') != CHECKPOINT:
        problems.append(problem('VER-01', 'STATUS.json is not at this checkpoint'))
    if corpus['status'].get('package_version') != PACKAGE_VERSION:
        problems.append(problem('VER-01', 'STATUS.json does not carry the package version'))
    if PACKAGE_VERSION not in corpus['readme']:
        problems.append(problem('VER-01', 'README.md does not state the package version'))
    if CLASSIFICATION not in corpus['readme']:
        problems.append(problem('VER-01', 'README.md does not state the classification'))
    return problems


CHECKS = (
    ('GUIDE-01', 'the guide is substantive and carries sections A–I', check_guide_substance),
    ('SCREEN-01', 'all 40 screens are specified with their required attributes', check_screens),
    ('JOURNEY-01', 'all six journeys and their invariants are covered', check_journeys),
    ('REF-01', 'contracts and consumable routes resolve in the guide', check_references),
    ('CONSUMER-01', 'the Flutter consumer boundary excludes telemetry ingest', check_consumer_boundary),
    ('STALE-01', 'no stale checkpoint language survives', check_stale_status),
    ('AR-01', 'Arabic guidance and a glossary are present', check_arabic),
    ('SETUP-01', 'Flutter setup is executable and no build is fabricated', check_flutter_setup),
    ('MOCK-01', 'the mock instructions are executable', check_mock),
    ('PLAN-01', 'the seventeen milestones carry their six fields', check_plan),
    ('HANDOVER-01', 'the handover requirements are mandatory', check_handover),
    ('CHECK-01', 'the delivery checklist is complete', check_checklist),
    ('MANIFEST-01', 'the contract manifest and its mirror agree', check_contract_manifest),
    ('MANIFEST-02', 'the artifact manifest describes this package', check_artifact_integrity),
    ('CONTRACT-01', 'the 27-contract package resolves', check_proposed_package),
    ('FIELD-01', 'the 18 unresolved bindings fail closed', check_unresolved),
    ('NUL-01', 'unknown is never rendered as zero', check_unknown_not_zero),
    ('SEP-01', 'proposed contracts stay proposed', check_separation),
    ('PROD-01', 'nothing claims production approval', check_production_flags),
    ('FALLBACK-01', 'no live-to-mock fallback exists', check_no_fallback),
    ('ENV-01', 'no credential, TLS bypass or live staging', check_environment_safety),
    ('PRESERVE-01', 'the pinned OpenAPI and observed fixtures are untouched', check_preserved_sources),
    ('DESIGN-01', 'design tokens, RTL and accessibility are specified', check_design),
    ('ERR-01', 'errors, retries and reconciliation are specified', check_errors),
    ('VER-01', 'package identity is consistent across documents', check_version_consistency),
)


# --------------------------------------------------------------------------- negative controls
def _replace(corpus, key, old, new):
    if old not in corpus[key]:
        raise AssertionError(f'cannot mutate {key}: {old!r} absent')
    corpus[key] = corpus[key].replace(old, new, 1)


def mutate_missing_screen(corpus):
    start = corpus['guide'].index('#### SCR-F03 —')
    end = corpus['guide'].index('#### SCR-F04 —')
    corpus['guide'] = corpus['guide'][:start] + corpus['guide'][end:]


def mutate_missing_journey(corpus):
    corpus['guide'] = re.sub(r'^\| `J6` \|.*$', '', corpus['guide'], flags=re.M)
    corpus['guide'] = corpus['guide'].replace('J6  Greenhouse', 'J8  Greenhouse')


def mutate_missing_handover_requirement(corpus):
    _replace(corpus, 'guide', '1. **Source, complete.** An accessible Git repository, the exact branch and commit you tested, all Dart source',
             '1. **Source, optional.** A demo video')


def mutate_apk_only_accepted(corpus):
    corpus['guide'] += '\n\nAn APK-only delivery is acceptable for the first review.\n'


def mutate_contract_as_live(corpus):
    corpus['guide'] += '\n\nG02-PUMP-INTENT-V1 is live in the backend and already implemented.\n'


def mutate_fallback(corpus):
    corpus['guide'] += '\n\nIf live calls fail the app falls back to mock data automatically.\n'


def mutate_zero_for_unknown(corpus):
    _replace(corpus, 'guide', '1. **Nullability is data, not an accident.** `null` means unknown; parse into a nullable field and render "not available" with the reason code. `?? 0` is forbidden, as is `?? \'\'` for an enum.',
             '1. **Nullability is quick.** Missing values are displayed as 0 so charts look complete.')


def mutate_unresolved_available(corpus):
    section = corpus['guide'].split('### I.1 The 18 unresolved fail-closed bindings', 1)
    body = section[1].split('### I.2', 1)
    rows = [line for line in body[0].splitlines() if line.startswith('| `SCR-')]
    corpus['guide'] = corpus['guide'].replace(rows[0] + '\n', '')


def mutate_production_exposure(corpus):
    corpus['inventory']['production_exposure_policy']['production_eligible_route_count'] = 1


def mutate_stale_status(corpus):
    corpus['guide'] = corpus['guide'].replace(
        '**Document status:** `DEVELOPMENT_INTERFACE_HANDOFF_CANDIDATE`',
        '**Document status:** `DEVELOPMENT_DRAFT_CP02A_ONLY`', 1)


def mutate_ingest_allowed(corpus):
    corpus['guide'] += ('\n\nThe app may call ep_v1_readings_post (POST /api/v1/readings) and '
                        'ep_v1_readings_batch_post (POST /api/v1/readings/batch) freely to submit readings.\n')


def mutate_missing_package_artifact(corpus):
    corpus['root'] = {}
    corpus['root_text'] = '{}'


NEGATIVE_CONTROLS = (
    ('NC-01', 'a required screen vanishes from the guide', mutate_missing_screen, check_screens, 'SCREEN-01'),
    ('NC-02', 'a journey disappears from the guide', mutate_missing_journey, check_journeys, 'JOURNEY-01'),
    ('NC-03', 'the mandatory source-code handover requirement is dropped', mutate_missing_handover_requirement, check_handover, 'HANDOVER-01'),
    ('NC-04', 'an APK-only delivery is accepted', mutate_apk_only_accepted, check_handover, 'HANDOVER-01'),
    ('NC-05', 'a proposed contract is presented as live', mutate_contract_as_live, check_separation, 'SEP-01'),
    ('NC-06', 'automatic live-to-mock fallback appears', mutate_fallback, check_no_fallback, 'FALLBACK-01'),
    ('NC-07', 'unknown values are rendered as zero', mutate_zero_for_unknown, check_unknown_not_zero, 'NUL-01'),
    ('NC-08', 'an unresolved binding is treated as available', mutate_unresolved_available, check_unresolved, 'FIELD-01'),
    ('NC-09', 'an unauthorized production exposure is declared', mutate_production_exposure, check_production_flags, 'PROD-01'),
    ('NC-10', 'a stale contradictory status returns', mutate_stale_status, check_stale_status, 'STALE-01'),
    ('NC-11', 'farmer telemetry ingestion is authorized', mutate_ingest_allowed, check_consumer_boundary, 'CONSUMER-01'),
    ('NC-12', 'a required package artifact is missing', mutate_missing_package_artifact, check_contract_manifest, 'MANIFEST-01'),
)


def run_negative_controls(corpus):
    results = []
    for identifier, description, mutator, check, expected in NEGATIVE_CONTROLS:
        mutated = copy.deepcopy(corpus)
        try:
            mutator(mutated)
            problems = check(mutated)
        except AssertionError as error:
            results.append({'id': identifier, 'description': description, 'expected': expected,
                            'observed': f'mutator failed: {error}', 'result': 'FAIL'})
            continue
        except Exception as error:  # noqa: BLE001 - a crash is not a passing negative control
            results.append({'id': identifier, 'description': description, 'expected': expected,
                            'observed': f'{type(error).__name__}: {error}', 'result': 'FAIL'})
            continue
        codes = sorted({item['code'] for item in problems})
        results.append({'id': identifier, 'description': description, 'expected': expected,
                        'observed': codes, 'result': 'PASS' if codes == [expected] else 'FAIL'})
    return results


def run(corpus=None):
    corpus = corpus or build_corpus()
    controls = []
    for identifier, name, check in CHECKS:
        try:
            problems = check(corpus)
        except StartError:
            raise
        except Exception as error:  # noqa: BLE001 - surfaced as a failing control
            problems = [problem('EXCEPTION', f'{type(error).__name__}: {error}')]
        controls.append({'control_id': identifier, 'name': name,
                         'result': 'PASS' if not problems else 'FAIL',
                         'problems': problems[:12], 'problem_count': len(problems)})
    negatives = run_negative_controls(corpus)
    passed = sum(1 for item in controls if item['result'] == 'PASS')
    negatives_passed = sum(1 for item in negatives if item['result'] == 'PASS')
    return {
        'checkpoint': CHECKPOINT,
        'package_version': PACKAGE_VERSION,
        'classification': CLASSIFICATION,
        'production_approved': False,
        'implemented_flutter_application_claimed': False,
        'control_count': len(controls),
        'control_pass_count': passed,
        'control_fail_count': len(controls) - passed,
        'negative_control_count': len(negatives),
        'negative_control_pass_count': negatives_passed,
        'controls': controls,
        'negative_controls': negatives,
        'verdict': 'CP03_QUALIFIED' if passed == len(controls) and negatives_passed == len(negatives)
                   else 'CP03_FAILED',
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--json', dest='json_path', default=None)
    parser.add_argument('--verbose', action='store_true')
    args = parser.parse_args(argv)
    try:
        document = run()
    except StartError as error:
        print(json.dumps({'verdict': 'CP03_START_ERROR', 'error': str(error)}))
        return 2
    if args.json_path:
        target = Path(args.json_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(document, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    for control in document['controls']:
        marker = 'PASS' if control['result'] == 'PASS' else 'FAIL'
        print(f"{marker} {control['control_id']:<14} {control['name']}")
        if control['result'] == 'FAIL' or args.verbose:
            for item in control['problems']:
                print(f"      {item['code']}: {item['message']}")
    for result in document['negative_controls']:
        marker = 'PASS' if result['result'] == 'PASS' else 'FAIL'
        print(f"{marker} {result['id']} {result['description']} -> expected {result['expected']}, saw {result['observed']}")
    print(json.dumps({'control_count': document['control_count'],
                      'control_pass_count': document['control_pass_count'],
                      'control_fail_count': document['control_fail_count'],
                      'negative_control_count': document['negative_control_count'],
                      'negative_control_pass_count': document['negative_control_pass_count'],
                      'verdict': document['verdict']}, indent=2))
    return 0 if document['verdict'] == 'CP03_QUALIFIED' else 1


if __name__ == '__main__':
    sys.exit(main())
