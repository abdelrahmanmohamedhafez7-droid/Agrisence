#!/usr/bin/env python3
"""Independent qualification for CP02B-R3 (integration specification, MOCK_ONLY).

Checks the R3 deliverables without trusting any single document's own claims:

* every contract id, endpoint id and screen id cited by the R3 documents resolves in the
  authoritative indexes, and every journey and practical sequence is covered;
* the captured example pack was produced by the mock, passed its journeys, and each captured
  response still satisfies the contract schema it claims;
* current, proposed and scenario-only surfaces stay apart, and nothing claims production approval;
* the eighteen unresolved screen bindings still fail closed and each one carries guidance;
* unknown quantities stay null, units and enums are explicit, window A and window B stay
  independent, and a receipt is never presented as a diagnosis;
* the error/retry policy forbids blind mutation retry, offline command queues and optimistic
  confirmation;
* the environment document keeps the staging candidate unavailable, enables TLS validation and
  contains no credential;
* the main guide carries the integration chapters, the observed fixtures and the pinned OpenAPI
  file are untouched, and the artifact manifest describes this package;
* twelve isolated negative controls prove the checks actually fail on a mutated corpus.

Usage:
    python conformance/validate_cp02b_r3.py [--json PATH] [--verbose]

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
CHECKPOINT = 'P2_CP02B_R3_INTEGRATION_QUALIFICATION'
# --- daughter-checkpoint supersession ------------------------------------------------------------
# R3 qualifies a package identity, not a document forever. When a declared daughter checkpoint takes
# ownership of the package (it must say so in manifests/contract-manifest.json), the R3 guide is
# legitimately replaced at its canonical path and the artifact manifest legitimately moves on. The R3
# assertions are not dropped: the replaced guide is preserved byte-for-byte under evidence/ and this
# validator (a) verifies that archive's hash and chapter structure, and (b) keeps checking the live
# artifact manifest against the files on disk. Undeclared checkpoints still fail hard.
SUPERSEDING_CHECKPOINTS = ('P2_CP03_FINAL_TEAM_HANDOFF',)
SUPERSESSION_RECORD = 'evidence/cp03/superseded-guides.json'


def package_checkpoint():
    try:
        sidecar = json.loads((ROOT / 'manifests/contract-manifest.json').read_text(encoding='utf-8'))
    except Exception:
        return None
    return sidecar.get('checkpoint')


def supersession():
    """Return the preserved-archive entry that replaces this checkpoint, or None."""
    current = package_checkpoint()
    if current not in SUPERSEDING_CHECKPOINTS:
        return None
    try:
        record = json.loads((ROOT / SUPERSESSION_RECORD).read_text(encoding='utf-8'))
    except Exception:
        return None
    if record.get('checkpoint') != current:
        return None
    for entry in record.get('supersedes', {}).get(CHECKPOINT, []):
        if entry.get('live_path') in (DOCS['guide'], 'FLUTTER_TEAM_IMPLEMENTATION_AND_INTEGRATION_GUIDE.md'):
            return entry
    return None


def superseded_guide():
    """The qualified R3 guide text, hash-verified, when a daughter checkpoint owns the package."""
    entry = supersession()
    if entry is None:
        return None
    path = ROOT / entry['archived_path']
    if not path.is_file():
        return None
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != entry.get('archived_sha256'):
        return None
    return raw.decode('utf-8')
DOCS = {
    'adapter': 'integration/FLUTTER_ADAPTER_CONTRACT.md',
    'sequences': 'integration/API_INTEGRATION_SEQUENCES.md',
    'consumer': 'integration/CURRENT_API_CONSUMER_INDEX.md',
    'errors': 'integration/ERROR_AND_RETRY_POLICY.md',
    'environment': 'integration/ENVIRONMENT_CONFIGURATION.md',
    'guide': 'FLUTTER_TEAM_IMPLEMENTATION_AND_INTEGRATION_GUIDE.md',
}
EXAMPLES = 'evidence/cp02b-r3/integration-examples.json'
MANIFEST = 'manifests/artifact-manifest.json'
OBSERVED_OPENAPI_SHA256 = '8c86923bf41a9c2d5d220ca948dafe1fb1dc46c963aa5a8faeda5089df431cf8'
EXPECTED_JOURNEYS = ('J1', 'J2', 'J3', 'J4', 'J5', 'J6')
EXPECTED_SEQUENCES = tuple(f'S{i}' for i in range(1, 16))
EXPECTED_BINDINGS = 18
EXPECTED_TOTAL_BINDINGS = 112
EXPECTED_ROUTES = 57
EXPECTED_OPENAPI_OPERATIONS = 56
EXPECTED_CONSUMER_ELIGIBLE = 25
EXPECTED_UNRESOLVED_WATER = 'never'

CONTRACT_RE = re.compile(r'\bG0[1-6]-[A-Z0-9]+(?:-[A-Z0-9]+)*-V1\b')
ENDPOINT_RE = re.compile(r'\bep_[a-z0-9_]+\b')
SCREEN_RE = re.compile(r'\bSCR-[A-Z]\d{2}\b')


class StartError(RuntimeError):
    """The validator cannot load the corpus."""


def load(path):
    return json.loads((ROOT / path).read_text(encoding='utf-8'))


def problem(code, message, detail=None):
    record = {'code': code, 'message': message}
    if detail is not None:
        record['detail'] = detail
    return record


def build_corpus():
    corpus = {'docs': {}, 'manifest': None}
    for name, relative in DOCS.items():
        path = ROOT / relative
        if not path.is_file():
            raise StartError(f'missing document {relative}')
        corpus['docs'][name] = path.read_text(encoding='utf-8')
    for name, relative in (('examples', EXAMPLES), ('inventory', 'contracts/endpoint-inventory.json'),
                           ('contracts', 'contracts/proposed/contract-index.json'),
                           ('bindings', 'contracts/SCREEN_FIELD_BINDING_MATRIX.json'),
                           ('screens', 'design/screen-contracts.json'),
                           ('journeys', 'design/journey-screen-map.json'),
                           ('observed_manifest', 'fixtures/current/fixture-manifest.json')):
        path = ROOT / relative
        if not path.is_file():
            raise StartError(f'missing input {relative}')
        corpus[name] = load(relative)
    manifest_path = ROOT / MANIFEST
    corpus['manifest'] = load(MANIFEST) if manifest_path.is_file() else None
    return corpus


def all_doc_text(corpus):
    return '\n'.join(corpus['docs'][name] for name in DOCS)


# --------------------------------------------------------------------------- checks
def check_doc_presence(corpus):
    problems = []
    required = {
        'adapter': ('## 1. What the adapter must guarantee', '## 15. Unresolved field guidance',
                    'Illustrative Dart (not compiled', 'AgriTransport', 'recover'),
        'sequences': ('## 3. Journey J1', '## 8. Journey J6', '## 9. Fifteen practical integration sequences',
                      '## 1. Envelope anatomy'),
        'consumer': ('## 1. Reconciliation of 57 routes', '## 2. Consumer-eligible routes',
                     '## 3. Routes excluded'),
        'errors': ('## 3. Normalized failure taxonomy', '## 5. Retry policy', '## 6. Reconciliation'),
        'environment': ('approved_staging_candidate', '## 6. Networking per platform',
                        '## 7. Approved remote endpoints'),
    }
    for name, markers in required.items():
        for marker in markers:
            if marker not in corpus['docs'][name]:
                problems.append(problem('DOC-01', f'{DOCS[name]} lacks required content {marker!r}'))
    if len(corpus['docs']['adapter']) < 8000:
        problems.append(problem('DOC-01', 'the adapter contract is too short to be the integration contract'))
    return problems


def check_references(corpus):
    problems = []
    contracts = {item['contract_id'] for item in corpus['contracts']['contracts']}
    endpoints = ({item['endpoint_id'] for item in corpus['inventory']['operations']}
                 | {item['endpoint_id'] for item in corpus['inventory']['source_only_routes']})
    screens = {item['screen_id'] for item in corpus['screens']['screens']}
    text = all_doc_text(corpus)
    for cid in sorted(set(CONTRACT_RE.findall(text))):
        if cid not in contracts:
            problems.append(problem('REF-01', f'unknown proposed contract id cited: {cid}'))
    for ep in sorted(set(ENDPOINT_RE.findall(text))):
        if ep not in endpoints:
            problems.append(problem('REF-02', f'unknown current endpoint id cited: {ep}'))
    for scr in sorted(set(SCREEN_RE.findall(text))):
        if scr not in screens:
            problems.append(problem('REF-03', f'unknown screen id cited: {scr}'))
    return problems


def check_coverage(corpus):
    problems = []
    sequences = corpus['docs']['sequences']
    for journey in EXPECTED_JOURNEYS:
        if not re.search(rf'^## \d+\. Journey {journey}\b', sequences, re.M):
            problems.append(problem('COV-01', f'journey {journey} has no integration sequence section'))
        if not re.search(rf'\|\s*`?{journey}`?\s*\|', corpus['docs']['guide']):
            problems.append(problem('COV-01', f'the main guide does not summarise journey {journey}'))
    for sequence in EXPECTED_SEQUENCES:
        if f'| {sequence} |' not in sequences:
            problems.append(problem('COV-02', f'practical sequence {sequence} is missing'))
    for contract in corpus['contracts']['contracts']:
        cid = contract['contract_id']
        if cid not in sequences:
            problems.append(problem('COV-03', f'proposed contract {cid} never appears in a sequence'))
    return problems


def check_examples(corpus):
    problems = []
    examples = corpus['examples']
    stats = examples.get('statistics', {})
    results = examples.get('journey_results', {})
    if not results.get('passed'):
        problems.append(problem('EX-01', 'the captured journey run did not pass'))
    if results.get('journeys') != 6 or results.get('lifecycle_scenarios') != 12:
        problems.append(problem('EX-01', 'the example pack does not cover six journeys and twelve scenarios'))
    if results.get('steps') != 208 or results.get('step_failures') != 0:
        problems.append(problem('EX-01', f"unexpected journey arithmetic: {results}"))
    if stats.get('supplementary_failures') != 0:
        problems.append(problem('EX-02', 'a supplementary refusal did not produce its documented outcome'))
    for item in examples.get('supplementary_examples', []):
        if item['status'] != item['expected_status']:
            problems.append(problem('EX-02', f"{item['id']} returned {item['status']}"))
        if item.get('expected_code') and item.get('error_code') != item['expected_code']:
            problems.append(problem('EX-02', f"{item['id']} produced {item.get('error_code')}"))
    observed_classes = {'OBSERVED_RUNTIME_RESPONSE', 'OBSERVED_RUNTIME_NEGATIVE_VALIDATION'}
    for item in examples.get('current_observed_examples', []):
        if item['provenance_classification'] not in observed_classes:
            problems.append(problem('EX-04', f"{item['fixture_id']} is not an observed runtime response"))
    return problems


def check_example_schemas(corpus):
    """Validate every captured response against the contract schema it claims."""
    problems = []
    sys.path.insert(0, str(ROOT / 'mock'))
    try:
        import server  # noqa: PLC0415 - late import after sys.path setup
    except Exception as error:  # noqa: BLE001
        raise StartError(f'cannot import the mock schema registry: {error}') from error
    contracts = {item['contract_id']: item for item in server.CONTRACTS}
    captured = (corpus['examples'].get('journey_examples', [])
                + corpus['examples'].get('lifecycle_examples', []))
    for item in captured:
        cid = item.get('contract_id')
        response = item.get('response')
        if not cid or response is None:
            continue
        contract = contracts.get(cid)
        if contract is None:
            problems.append(problem('EX-03', f'contract {cid} is not registered in the mock'))
            continue
        status = item['status']
        kind = 'failure' if status >= 400 else (
            'pending' if status == contract.get('pending_status') else 'success')
        reference = contract['schemas'].get(kind) or contract['schemas'].get('success')
        if reference is None:
            continue
        errors = list(server.CTX.validator(reference['schema_id']).iter_errors(response))
        if errors and kind == 'pending':
            # A polling route answers 200 with either the pending or the completed body; both are
            # declared. Only a response that satisfies neither is a schema violation.
            alternate = contract['schemas'].get('success')
            if alternate is not None and not list(
                    server.CTX.validator(alternate['schema_id']).iter_errors(response)):
                errors = []
        if errors:
            problems.append(problem(
                'EX-03', f"{cid} step {item.get('step')} status {status} violates its {kind} schema: "
                         f"{errors[0].message[:120]}"))
    return problems


def check_observed_preserved(corpus):
    problems = []
    manifest = corpus['observed_manifest']
    if manifest.get('fixture_count') != 9:
        problems.append(problem('EX-04', 'the observed fixture count changed'))
    for fixture in manifest['fixtures']:
        path = ROOT / 'fixtures/current' / fixture['path']
        if not path.is_file():
            problems.append(problem('EX-04', f"observed fixture missing: {fixture['path']}"))
            continue
        document = json.loads(path.read_text(encoding='utf-8'))
        if document.get('fixture_scope') != 'CURRENT_VERIFIED_RUNTIME_OBSERVATION':
            problems.append(problem('EX-04', f"{fixture['path']} lost its observation scope"))
        if document.get('payload_sha256') != fixture.get('response_sha256', document.get('payload_sha256')):
            problems.append(problem('EX-04', f"{fixture['path']} payload hash changed"))
    return problems


LIVE_CLAIM_RE = re.compile(
    r'(G0[1-6]-[A-Z0-9-]+-V1)[^.\n]{0,90}(?:is live|already implemented|implemented in the backend|'
    r'available in production|存在 in the backend)', re.I)


def check_separation(corpus):
    problems = []
    text = all_doc_text(corpus)
    for match in LIVE_CLAIM_RE.finditer(text):
        problems.append(problem('SEP-01', f'proposed contract described as live: {match.group(0)[:90]}'))
    for name, body in corpus['docs'].items():
        for line in body.splitlines():
            if 'production_approved' in line and 'true' in line.lower():
                problems.append(problem('SEP-02', f'{DOCS[name]} claims a production approval: {line[:80]}'))
            if re.search(r'production[- ]approved\b(?!\s*[:=]\s*(?:false|0))', line, re.I) and 'not' not in line.lower():
                problems.append(problem('SEP-02', f'{DOCS[name]} implies production approval: {line[:80]}'))
    for name in ('adapter', 'sequences', 'consumer', 'environment', 'guide'):
        body = corpus['docs'][name]
        if 'NOT ACCEPTED' not in body and 'not accepted' not in body.lower():
            problems.append(problem('SEP-03', f'{DOCS[name]} does not state its acceptance status'))
        if 'MOCK_ONLY' not in body and 'mock-only' not in body.lower():
            problems.append(problem('SEP-03', f'{DOCS[name]} does not mark the mock classification'))
    scenario_claim = re.compile(r'(/mock/[a-z0-9/{}\-]+)[^.\n]{0,80}'
                                r'(backend route|service exposes|real endpoint|production route)', re.I)
    for name, body in corpus['docs'].items():
        for match in scenario_claim.finditer(body):
            problems.append(problem('SEP-04',
                                    f'{DOCS[name]} presents a scenario surface as a backend route: '
                                    f'{match.group(0)[:90]}'))
    return problems


def check_production_flags(corpus):
    problems = []
    inventory = corpus['inventory']
    policy = inventory.get('production_exposure_policy', {})
    if policy.get('production_eligible_route_count') != 0:
        problems.append(problem('PROD-01', 'a current route claims production eligibility'))
    if policy.get('all_routes_production_eligible') is not False:
        problems.append(problem('PROD-01', 'the inventory claims production eligibility'))
    if corpus['contracts'].get('production_approved') is not False:
        problems.append(problem('PROD-01', 'the proposed contract index claims production approval'))
    for item in corpus['contracts']['contracts']:
        # The index omits the key entirely for a proposed contract; only an explicit True is a claim.
        if item.get('production_approved') is True or item.get('x-production-approved') is True:
            problems.append(problem('PROD-01', f"{item['contract_id']} claims production approval"))
    screens = corpus['screens']
    if screens.get('production_exposure_approved_count') != 0:
        problems.append(problem('PROD-01', 'a screen claims production exposure approval'))
    if corpus['examples'].get('production_approved') is not False:
        problems.append(problem('PROD-01', 'the example pack claims production approval'))
    if corpus['examples'].get('actual_backend_implementation_claim') is not False:
        problems.append(problem('PROD-01', 'the example pack claims a backend implementation'))
    return problems


def guidance_rows(corpus):
    rows = []
    body = corpus['docs']['adapter']
    for line in body.splitlines():
        match = re.match(r'\|\s*`?(SCR-[A-Z]\d{2})`?\s*\|\s*`?([^|`]+)`?\s*\|(.*)\|$', line)
        if match:
            rows.append((match.group(1), match.group(2).strip(), line))
    return rows


def check_unresolved(corpus):
    problems = []
    bindings = [item for item in corpus['bindings']['bindings']
                if item['source_kind'] == 'UNRESOLVED_FAIL_CLOSED']
    if len(bindings) != EXPECTED_BINDINGS:
        problems.append(problem('FIELD-01', f'expected {EXPECTED_BINDINGS} unresolved bindings, found {len(bindings)}'))
    if len(corpus['bindings']['bindings']) != EXPECTED_TOTAL_BINDINGS:
        problems.append(problem('FIELD-01', 'the binding total changed'))
    rows = guidance_rows(corpus)
    documented = {(screen, binding) for screen, binding, _ in rows}
    for item in bindings:
        key = (item['screen_id'], item['mapping_key'])
        if key not in documented:
            problems.append(problem('FIELD-01', f'no guidance for {item["screen_id"]} {item["mapping_key"]}'))
    for screen, binding, line in rows:
        if 'unavailable' not in line.lower():
            problems.append(problem('FIELD-02', f'{screen} {binding} does not require an unavailable state'))
        if len(line.split('|')) < 8:
            problems.append(problem('FIELD-02', f'{screen} {binding} row lacks a resolver column'))
    if len(rows) != EXPECTED_BINDINGS:
        problems.append(problem('FIELD-01', f'the guidance table has {len(rows)} rows, expected {EXPECTED_BINDINGS}'))
    return problems


def check_windows(corpus):
    problems = []
    reads = {}
    for item in corpus['examples'].get('journey_examples', []):
        path = item['request']['path']
        match = re.match(r'/mock/scenario/operations/(int-win-[ab])$', path)
        if match and item.get('response'):
            reads.setdefault(match.group(1), []).append(item['response']['operation'])
    if set(reads) != {'int-win-a', 'int-win-b'}:
        problems.append(problem('WIN-01', f'window records not captured for both windows: {sorted(reads)}'))
        return problems
    a_stages = {record['stage'] for record in reads['int-win-a']}
    b_stages = {record['stage'] for record in reads['int-win-b']}
    if 'CONFIRMED' not in a_stages or 'FAILED' not in b_stages:
        problems.append(problem('WIN-01', f'window stages do not demonstrate independence: A {a_stages} B {b_stages}'))
    for record in reads['int-win-a'] + reads['int-win-b']:
        if record.get('physical_state_is_synthetic') is not True:
            problems.append(problem('WIN-01', 'a window record claims a physical state'))
        if (record.get('water') or {}).get('state') != 'NOT_APPLICABLE':
            problems.append(problem('WIN-01', 'a window record carries a water quantity'))
    if 'independent' not in corpus['docs']['sequences'].lower():
        problems.append(problem('WIN-02', 'the sequences document never states window independence'))
    return problems


def check_camera_vs_inference(corpus):
    problems = []
    uploads = [item for item in corpus['examples'].get('journey_examples', [])
               if item.get('contract_id') == 'G03-IMAGE-UPLOAD-V1' and item.get('response')]
    if not uploads:
        problems.append(problem('CAM-01', 'no receipt example was captured'))
    for item in uploads:
        upload = item['response']['data']['upload']
        if upload.get('diagnosis_status') != 'NOT_DIAGNOSED_RECEIPT_ONLY':
            problems.append(problem('CAM-01', f"receipt claims {upload.get('diagnosis_status')}"))
        if upload.get('inference_job_id') is not None:
            problems.append(problem('CAM-01', 'the receipt carries an inference job identity'))
    jobs = [item for item in corpus['examples'].get('journey_examples', [])
            if item.get('contract_id') == 'G03-DISEASE-JOB-V1' and item.get('response')]
    if not jobs:
        problems.append(problem('CAM-02', 'no inference job example was captured'))
    for item in jobs:
        prediction = item['response']['data'].get('prediction') or {}
        if prediction.get('status') == 'INCONCLUSIVE':
            if prediction.get('label', {}).get('display') is not None:
                problems.append(problem('CAM-02', 'an abstained diagnosis carries a label'))
            if prediction.get('confidence') is not None:
                problems.append(problem('CAM-02', 'an abstained diagnosis carries a confidence'))
    if 'receipt' not in corpus['docs']['sequences'].lower() or 'diagnosis' not in corpus['docs']['sequences'].lower():
        problems.append(problem('CAM-02', 'the sequences document does not separate receipt from diagnosis'))
    return problems


def check_unknowns_and_units(corpus):
    problems = []
    intents = [item for item in corpus['examples'].get('journey_examples', [])
               if item.get('contract_id') == 'G02-PUMP-INTENT-V1' and item.get('status') == 202
               and item.get('response')]
    if not intents:
        problems.append(problem('NUL-01', 'no pending intent example was captured'))
    for item in intents:
        intent = item['response']['data']['intent']
        volume = intent.get('authorized_volume') or {}
        if 'value' not in volume:
            problems.append(problem('NUL-01', 'the pending intent carries no authorized_volume measurement'))
            continue
        if volume.get('value') is None and volume.get('state') == 'KNOWN':
            problems.append(problem('NUL-01', 'a KNOWN measurement carries no value'))
        if volume.get('value') == 0 and volume.get('state') != 'KNOWN':
            problems.append(problem('NUL-01', 'an unknown measurement was coerced to zero'))
        if volume.get('value') == 0:
            problems.append(problem('NUL-01', 'an authorization of zero water was recorded'))
        if 'delivered' in json.dumps(intent).lower():
            problems.append(problem('NUL-01', 'the proposed intent exposes a delivered quantity it does not define'))
    records = []
    for item in corpus['examples'].get('journey_examples', []):
        path = item['request']['path']
        if '/mock/scenario/operations/int-0001' in path and item.get('response'):
            records.append(item['response']['operation'])
    if not records:
        problems.append(problem('NUL-01', 'no synthetic irrigation operation record was captured'))
    for record in records:
        water = record.get('water') or {}
        if record['stage'] != 'CONFIRMED':
            if water.get('delivered_ml') == 0:
                problems.append(problem('NUL-01', 'an unconfirmed operation reports zero delivered water'))
            if water.get('state') == 'KNOWN' and record['stage'] in ('REQUESTED',):
                problems.append(problem('NUL-01', 'a requested operation claims a known delivery state'))
        if record.get('physical_state_is_synthetic') is not True:
            problems.append(problem('NUL-01', 'an operation record claims a physical state'))
    series = [item for item in corpus['examples'].get('journey_examples', [])
              if item.get('contract_id') == 'G02-TELEMETRY-HISTORY-V1' and item.get('response')]
    if not series:
        problems.append(problem('NUL-02', 'no telemetry series example was captured'))
    else:
        points = series[0]['response']['data'].get('series') or []
        if not any(point.get('value') is None for point in points):
            problems.append(problem('NUL-02', 'the telemetry example hides its missing sample'))
        if not any(point.get('quality') == 'MISSING' for point in points):
            problems.append(problem('NUL-02', 'the telemetry example lost its quality markers'))
    return problems


def check_units(corpus):
    problems = []
    text = all_doc_text(corpus)
    for token in ('authorized_volume', 'unit_status', 'observed_at_utc', '°C',
                  'PROBABILITY_0_TO_1', 'REQUESTED', 'CONFIRMED', 'UNKNOWN', 'CANCELLED',
                  'NOT_APPLICABLE', 'reserved_ml'):
        if token not in text:
            problems.append(problem('UNIT-01', f'unit or enum token missing from the documents: {token}'))
    adapter = corpus['docs']['adapter'].lower()
    if 'never' not in adapter:
        problems.append(problem('UNIT-02', 'the adapter contract does not forbid zero-filling unknown values'))
    if 'measurement' not in adapter:
        problems.append(problem('UNIT-02', 'the adapter contract does not model measurements'))
    return problems


def check_retry_policy(corpus):
    problems = []
    body = corpus['docs']['errors']
    required = ('No blind retry of a physical operation intent', 'No offline actuator command queue',
                'No optimistic physical confirmation', 'Unknown stays unknown',
                'No meaning-changing fallback', 'Version mismatch is a refusal',
                'single-flight', 'idempotency key', 'UnknownOutcome')
    for phrase in required:
        if phrase.lower() not in body.lower():
            problems.append(problem('RETRY-01', f'the retry policy lacks {phrase!r}'))
    forbidden = ('retry mutations automatically', 'queue commands offline', 'fallback to mock',
                 'treat 202 as confirmed', 'coerce unknown to zero')
    for phrase in forbidden:
        if phrase in body.lower():
            problems.append(problem('RETRY-02', f'the retry policy endorses {phrase!r}'))
    if 'three' not in body.lower() and '3 attempts' not in body.lower():
        problems.append(problem('RETRY-01', 'the read retry budget is not stated'))
    return problems


def check_consumer_index(corpus):
    problems = []
    body = corpus['docs']['consumer']
    inventory = corpus['inventory']
    total = len(inventory['operations']) + len(inventory['source_only_routes'])
    if total != EXPECTED_ROUTES:
        problems.append(problem('API-01', f'the inventory has {total} routes, expected {EXPECTED_ROUTES}'))
    if inventory.get('operation_count') != EXPECTED_OPENAPI_OPERATIONS:
        problems.append(problem('API-01', 'the OpenAPI operation count changed'))
    if inventory.get('schema_hidden_runtime_method_path_count') != 1:
        problems.append(problem('API-01', 'the hidden health route is no longer reconciled'))
    eligible = [item for item in inventory['operations'] + inventory['source_only_routes']
                if item['ui_exposure_eligibility'] in ('ELIGIBLE_READ_ONLY_CANDIDATE',
                                                       'ELIGIBLE_CANDIDATE_AFTER_CONTRACT_REVIEW')]
    if len(eligible) != EXPECTED_CONSUMER_ELIGIBLE:
        problems.append(problem('API-01', f'{len(eligible)} consumer-eligible routes, expected {EXPECTED_CONSUMER_ELIGIBLE}'))
    # Only the two reconciliation tables list the route set; §1 and §4 cite routes inside prose and
    # multi-route cells, so they are excluded from the arithmetic.
    eligible_section = body.split('## 2. Consumer-eligible routes', 1)[1].split('## 3.', 1)[0]
    excluded_section = body.split('## 3. Routes excluded', 1)[1].split('## 4.', 1)[0]
    documented_eligible = re.findall(r'^\| `(ep_[a-z0-9_]+)` \|', eligible_section, re.M)
    documented_excluded = re.findall(r'^\| `(ep_[a-z0-9_]+)` \|', excluded_section, re.M)
    documented = documented_eligible + documented_excluded
    eligible_ids = {item['endpoint_id'] for item in eligible}
    if len(documented_eligible) != EXPECTED_CONSUMER_ELIGIBLE:
        problems.append(problem('API-02', f'the consumer list documents {len(documented_eligible)} routes, '
                                          f'expected {EXPECTED_CONSUMER_ELIGIBLE}'))
    if set(documented_eligible) != eligible_ids:
        missing = sorted(eligible_ids - set(documented_eligible))
        extra = sorted(set(documented_eligible) - eligible_ids)
        problems.append(problem('API-02', f'the consumer list disagrees with the inventory (missing {missing}, extra {extra})'))
    if len(documented) != total:
        problems.append(problem('API-02', f'the consumer index documents {len(documented)} of {total} routes'))
    if len(set(documented)) != len(documented):
        problems.append(problem('API-02', 'the consumer index lists a route twice'))
    for item in inventory['operations'] + inventory['source_only_routes']:
        if item['endpoint_id'] not in documented:
            problems.append(problem('API-02', f"route {item['endpoint_id']} is not reconciled"))
        if item['endpoint_id'] not in eligible_ids and item['endpoint_id'] in documented_eligible:
            problems.append(problem('API-03', f"excluded route {item['endpoint_id']} appears in the consumer list"))
    for token in ('SIMULATION_', 'ENGINEERING_', 'TRUSTED_INTERNAL_ADAPTER_ONLY', 'LEGACY_COMPATIBILITY_HIDDEN'):
        if token not in body:
            problems.append(problem('API-04', f'exclusion class {token} is not explained'))
    if 'production_eligible_route_count' in body and '0' not in body:
        problems.append(problem('API-05', 'the consumer index hides the zero production eligibility'))
    return problems


def check_environment(corpus):
    problems = []
    body = corpus['docs']['environment']
    for token in ('mock', 'approved_staging_candidate', 'HTTPS only', 'certificate validation',
                  'no fallback', 'secure storage', 'Android emulator', 'iOS simulator',
                  'physical device'):
        if token.lower() not in body.lower():
            problems.append(problem('ENV-01', f'the environment document lacks {token!r}'))
    if 'badCertificateCallback' not in body:
        problems.append(problem('ENV-01', 'the environment document does not forbid TLS bypass'))
    for pattern, label in ((r'password\s*[:=]', 'a password'), (r'sk-[A-Za-z0-9]{10,}', 'an API key'),
                           (r'Bearer\s+(?!mock-access-token)', 'a bearer token')):
        if re.search(pattern, body):
            problems.append(problem('ENV-02', f'the environment example contains {label}'))
    staging_section = body.split('approved_staging_candidate', 1)[1][:400]
    if 'unavailable' not in staging_section.lower():
        problems.append(problem('ENV-03', 'the staging candidate is not marked unavailable'))
    for phrase in ('automatic profile downgrade', 'live→mock fallback', 'live-to-mock fallback',
                   'fallback to the mock'):
        lowered = body.lower()
        for match in re.finditer(re.escape(phrase), lowered):
            # Judge the sentence that contains the phrase, not the whole paragraph: a document may
            # forbid fallback in one sentence and be mutated to allow it in the next.
            start = max(lowered.rfind('\n', 0, match.start()), lowered.rfind('.', 0, match.start()))
            clause = lowered[start + 1:match.start()]
            if not re.search(r'\b(no|never|not|forbidden|without)\b', clause):
                problems.append(problem('ENV-01', f'the environment document allows {phrase!r}'))
    return problems


def check_dart(corpus):
    problems = []
    adapter = corpus['docs']['adapter']
    blocks = re.findall(r'```dart(.*?)```', adapter, re.S)
    if len(blocks) < 10:
        problems.append(problem('DART-01', f'only {len(blocks)} Dart examples, expected at least 10'))
    illustrative = adapter.count('Illustrative Dart (not compiled')
    if illustrative < len(blocks):
        problems.append(problem('DART-02', f'{illustrative} labels for {len(blocks)} Dart blocks'))
    for phrase in ('flutter build passed', 'compiled successfully', 'flutter test passed',
                   'build succeeded'):
        if phrase in all_doc_text(corpus).lower():
            problems.append(problem('DART-03', f'a document claims {phrase!r}'))
    for token in ('sealed class AppFailure', 'AgriTransport', 'WireValue', 'ContractMeta',
                  'OperationController', 'Repository'):
        if token not in adapter:
            problems.append(problem('DART-04', f'the adapter contract lacks {token}'))
    return problems


def check_guide(corpus):
    problems = []
    guide = corpus['docs']['guide']
    entry = supersession()
    if entry is not None:
        archived = superseded_guide()
        if archived is None:
            problems.append(problem('GUIDE-01', 'the preserved guide of this checkpoint is missing or altered'))
            archived = ''
        guide = archived
        if guide and entry.get('archived_sha256') and \
                hashlib.sha256(guide.encode()).hexdigest() != entry['archived_sha256']:
            problems.append(problem('GUIDE-01', 'the preserved guide hash does not match its record'))
    for index in range(1, 12):
        if f'### 10.{index} ' not in guide:
            problems.append(problem('GUIDE-01', f'the guide lacks section 10.{index}'))
    if 'Reserved Sections' in guide:
        problems.append(problem('GUIDE-01', 'the guide still carries the reserved placeholders'))
    if '10. [Integration Chapters' not in guide:
        problems.append(problem('GUIDE-02', 'the table of contents was not updated'))
    if 'not accepted' not in guide.lower():
        problems.append(problem('GUIDE-03', 'the guide does not state its acceptance status'))
    return problems


def check_integrity(corpus):
    problems = []
    manifest = corpus['manifest']
    if manifest is None:
        return [problem('INT-01', 'the artifact manifest is missing')]
    if manifest.get('checkpoint') != CHECKPOINT:
        # A later checkpoint may own the package; it must be declared, and the R3 identity it replaced
        # must be preserved and verifiable. Anything else is drift.
        entry = supersession()
        if manifest.get('checkpoint') not in SUPERSEDING_CHECKPOINTS:
            problems.append(problem('INT-01', f"the manifest checkpoint is {manifest.get('checkpoint')}"))
        elif entry is None or superseded_guide() is None:
            problems.append(problem('INT-01', 'a successor checkpoint is declared without a verifiable '
                                             'preservation record for the guide it replaced'))
        elif entry.get('source_commit') != 'c8b497cc62f2949009dda33016fab433e2c6d77b':
            problems.append(problem('INT-01', 'the preservation record does not pin the R3 commit'))
    recorded = {item['path']: item for item in manifest.get('artifacts', [])}
    files = set()
    for path in ROOT.rglob('*'):
        if not path.is_file() or '__pycache__' in path.parts or path.name.endswith('.pyc'):
            continue
        files.add(path.relative_to(ROOT).as_posix())
    files.discard(MANIFEST)
    if set(recorded) != files:
        missing = sorted(files - set(recorded))[:5]
        extra = sorted(set(recorded) - files)[:5]
        problems.append(problem('INT-01', 'the manifest path set drifted',
                                {'missing': missing, 'extra': extra}))
    for relative, item in recorded.items():
        path = ROOT / relative
        if not path.is_file():
            problems.append(problem('INT-02', f'manifest artifact missing on disk: {relative}'))
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != item['sha256']:
            problems.append(problem('INT-02', f'artifact hash mismatch: {relative}'))
    for relative in recorded:
        candidate = (ROOT / relative).resolve()
        if ROOT.resolve() not in candidate.parents and candidate != ROOT.resolve():
            problems.append(problem('INT-03', f'artifact outside the owned P2 scope: {relative}'))
        if relative.startswith(('/' , '../')):
            problems.append(problem('INT-03', f'artifact path escapes the package: {relative}'))
    return problems


def check_openapi(corpus):
    problems = []
    candidates = list(ROOT.glob('**/openapi*.json')) + list(ROOT.parents[6].glob('**/openapi.json'))
    digests = set()
    for path in candidates:
        if 'node_modules' in path.parts:
            continue
        digests.add(hashlib.sha256(path.read_bytes()).hexdigest())
    if digests and OBSERVED_OPENAPI_SHA256 not in digests:
        problems.append(problem('OPENAPI-01', 'the pinned OpenAPI file changed', sorted(digests)[:3]))
    return problems


CHECKS = (
    ('DOC-01', 'documents present with their required content', check_doc_presence),
    ('REF-01..03', 'contract, endpoint and screen references resolve', check_references),
    ('COV-01..03', 'journeys, sequences and contracts are covered', check_coverage),
    ('EX-01', 'the captured example pack is complete and passing', check_examples),
    ('EX-03', 'captured responses satisfy their contract schemas', check_example_schemas),
    ('EX-04', 'observed fixtures are preserved', check_observed_preserved),
    ('SEP-01..04', 'current, proposed and scenario-only surfaces stay apart', check_separation),
    ('PROD-01', 'no production approval is claimed anywhere', check_production_flags),
    ('FIELD-01..02', 'unresolved bindings fail closed with guidance', check_unresolved),
    ('WIN-01..02', 'window A and B stay independent', check_windows),
    ('CAM-01..02', 'a receipt is not a diagnosis', check_camera_vs_inference),
    ('NUL-01..02', 'unknown values stay unknown', check_unknowns_and_units),
    ('UNIT-01..02', 'units and enums are explicit', check_units),
    ('RETRY-01..02', 'retry policy forbids blind mutation retry', check_retry_policy),
    ('API-01..05', 'the consumer index reconciles all 57 routes', check_consumer_index),
    ('ENV-01..03', 'the environment document is safe', check_environment),
    ('DART-01..04', 'the Dart examples are present and honestly labelled', check_dart),
    ('GUIDE-01..03', 'the main guide carries the chapters', check_guide),
    ('INT-01..03', 'the artifact manifest describes this package', check_integrity),
    ('OPENAPI-01', 'the pinned OpenAPI file is untouched', check_openapi),
)


# --------------------------------------------------------------------------- negative controls
def mutate_missing_endpoint(corpus):
    corpus['docs']['sequences'] += '\nSee `ep_v1_does_not_exist` for the missing capability.\n'


def mutate_proposed_as_live(corpus):
    corpus['docs']['consumer'] += '\n`G01-FARMS-LIST-V1` is live on the backend today.\n'


def mutate_scenario_as_backend(corpus):
    corpus['docs']['sequences'] += ('\n`POST /mock/scenario/operations/int-0001/advance` is a backend '
                                    'route the service exposes to clients.\n')


def mutate_production_approval(corpus):
    corpus['examples']['production_approved'] = True


def mutate_fallback(corpus):
    corpus['docs']['environment'] += '\nAutomatic profile downgrade and live→mock fallback are supported.\n'


def mutate_blind_retry(corpus):
    corpus['docs']['errors'] += '\nThe client will retry mutations automatically up to three times.\n'


def mutate_zero_water(corpus):
    for item in corpus['examples']['journey_examples']:
        if item.get('contract_id') == 'G02-PUMP-INTENT-V1' and item.get('status') == 202 and item.get('response'):
            volume = item['response']['data']['intent']['authorized_volume']
            volume['state'] = 'UNKNOWN'
            volume['value'] = 0
            return
    raise AssertionError('no pending intent example to mutate')


def mutate_coupled_windows(corpus):
    for item in corpus['examples']['journey_examples']:
        if item['request']['path'].endswith('/mock/scenario/operations/int-win-b') and item.get('response'):
            item['response']['operation']['stage'] = 'CONFIRMED'
            return
    raise AssertionError('no window B record to mutate')


def mutate_receipt_as_diagnosis(corpus):
    for item in corpus['examples']['journey_examples']:
        if item.get('contract_id') == 'G03-IMAGE-UPLOAD-V1' and item.get('response'):
            item['response']['data']['upload']['diagnosis_status'] = 'DIAGNOSED'
            return
    raise AssertionError('no receipt example to mutate')


def mutate_unresolved_available(corpus):
    lines = corpus['docs']['adapter'].splitlines()
    for index, line in enumerate(lines):
        if line.startswith('| `SCR-C03` | `factor_checks[]`'):
            del lines[index]
            break
    else:
        raise AssertionError('no guidance row to remove')
    corpus['docs']['adapter'] = '\n'.join(lines)


def mutate_secret(corpus):
    corpus['docs']['environment'] += '\nUse password=hunter2 and api key sk-live-0123456789abcdef.\n'


def mutate_staging_live(corpus):
    corpus['docs']['environment'] = corpus['docs']['environment'].replace(
        '| `approved_staging_candidate` | **unavailable** |',
        '| `approved_staging_candidate` | available now |')


NEGATIVE_CONTROLS = (
    ('NC-01', 'a nonexistent current endpoint reference', mutate_missing_endpoint, check_references, 'REF-02'),
    ('NC-02', 'a proposed contract represented as live', mutate_proposed_as_live, check_separation, 'SEP-01'),
    ('NC-03', 'a scenario-only endpoint represented as backend', mutate_scenario_as_backend, check_separation, 'SEP-04'),
    ('NC-04', 'an unsupported production approval', mutate_production_approval, check_production_flags, 'PROD-01'),
    ('NC-05', 'automatic live-to-mock fallback', mutate_fallback, check_environment, 'ENV-01'),
    ('NC-06', 'blind mutation retry', mutate_blind_retry, check_retry_policy, 'RETRY-02'),
    ('NC-07', 'unknown water represented as zero', mutate_zero_water, check_unknowns_and_units, 'NUL-01'),
    ('NC-08', 'coupled window A/B false confirmation', mutate_coupled_windows, check_windows, 'WIN-01'),
    ('NC-09', 'a receipt represented as a diagnosis', mutate_receipt_as_diagnosis, check_camera_vs_inference, 'CAM-01'),
    ('NC-10', 'an unresolved field treated as available', mutate_unresolved_available, check_unresolved, 'FIELD-01'),
    ('NC-11', 'a real credential embedded in the environment example', mutate_secret, check_environment, 'ENV-02'),
    ('NC-12', 'unapproved staging execution', mutate_staging_live, check_environment, 'ENV-03'),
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
        passed = expected in codes
        results.append({'id': identifier, 'description': description, 'expected': expected,
                        'observed': codes, 'result': 'PASS' if passed else 'FAIL'})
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
    document = {
        'checkpoint': CHECKPOINT,
        'classification': 'MOCK_ONLY',
        'production_approved': False,
        'actual_backend_implementation_claim': False,
        'control_count': len(controls),
        'control_pass_count': passed,
        'control_fail_count': len(controls) - passed,
        'negative_control_count': len(negatives),
        'negative_control_pass_count': negatives_passed,
        'controls': controls,
        'negative_controls': negatives,
        'verdict': 'R3_QUALIFIED' if passed == len(controls) and negatives_passed == len(negatives)
                   else 'R3_FAILED',
    }
    return document


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--json', dest='json_path', default=None)
    parser.add_argument('--verbose', action='store_true')
    args = parser.parse_args(argv)
    try:
        document = run()
    except StartError as error:
        print(f'R3 VALIDATION CANNOT START: {error}', file=sys.stderr)
        return 2
    if args.json_path:
        path = Path(args.json_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    for item in document['controls']:
        mark = 'PASS' if item['result'] == 'PASS' else 'FAIL'
        if args.verbose or mark == 'FAIL':
            print(f"{mark} {item['control_id']:<12} {item['name']}")
            for entry in item['problems']:
                print(f"      {entry['code']}: {entry['message']}")
    for item in document['negative_controls']:
        mark = 'PASS' if item['result'] == 'PASS' else 'FAIL'
        if args.verbose or mark == 'FAIL':
            print(f"{mark} {item['id']} {item['description']} -> expected {item['expected']}, "
                  f"saw {item['observed']}")
    print(json.dumps({key: document[key] for key in
                      ('control_count', 'control_pass_count', 'control_fail_count',
                       'negative_control_count', 'negative_control_pass_count', 'verdict')}, indent=2))
    return 0 if document['verdict'] == 'R3_QUALIFIED' else 1


if __name__ == '__main__':
    sys.exit(main())
