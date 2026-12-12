"""CP02B-R1B semantic validation of the proposed schema package.

Read-only: it reads the package files and the entry commit from the local Git object database, runs no backend,
contacts no network and approves no production exposure. Fourteen verification items are evaluated independently;
every item reports its own measured result, so a single defect fails exactly one item.

Requires `jsonschema` (4.x, with `referencing`) for the schema and fixture items, and `git` for the entry tree.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = ROOT.parents[8]
OWNED_PREFIX = ROOT.relative_to(REPO_ROOT).as_posix() + '/'
ENTRY = '82ea7df529cdcadc9f05894243866b8c24ead3f9'
ENTRY_TREE = 'dd4330fa84a2d4435a60ebaf3869a6e0af14901d'
ENTRY_PARENT = 'fe8b222f6380639bd9d179203273b6d5aa5d47ed'
BASE = 'ad0ee98dfd76346f7e0e341b0558d8a023cf08d3'
BASE_TREE = '2857740bc8733b6db5336f855138c854a476c451'
BASE_PARENT = 'a3ee12cd525292a9c8678ed53597bb0321155aba'
R1A_ENTRY = 'fe8b222f6380639bd9d179203273b6d5aa5d47ed'
PARTIAL_ENTRY = '3754cefb48629ea75aed8a775d207e700755f2a1'
CP02A_ENTRY = '28b9fabcc47a5a9cc627799a7107b39a89ba6f87'
CHECKPOINT = 'P2_CP02B_R1B_PROPOSED_SCHEMA_PACKAGE'
R1A_CHECKPOINT = 'P2_CP02B_R1A_FIELD_QUALIFICATION'
WORKING_BRANCH = 'arena/9531ab45-agrisence'
NEXT_ACTION = 'INDEPENDENT_P2_CENTRAL_CP02B_R1B_REVIEW'
STATUS_VALUE = 'LOCAL_PROPOSED_SCHEMA_PACKAGE_PENDING_CENTRAL_REVIEW'
QUALIFICATION_DOC = 'evidence/cp02b-r1b/r1b-package-qualification.md'
TRANSFER_INVENTORY = 'evidence/cp02b-r1b/transfer-inventory.json'
ARTIFACT_MANIFEST = 'manifests/artifact-manifest.json'
INVENTORY_EXCLUDED = (TRANSFER_INVENTORY, ARTIFACT_MANIFEST)
OPENAPI_SHA = '8c86923bf41a9c2d5d220ca948dafe1fb1dc46c963aa5a8faeda5089df431cf8'
NS = 'urn:agrisense:p2:proposed'
DRAFT = 'https://json-schema.org/draft/2020-12/schema'
SCHEMA_VERSION = '1.0.0'
FLAGS = {
    'x-classification': 'PROPOSED_MOCK_ONLY',
    'x-production-approved': False,
    'x-actual-backend-implementation-claim': False,
}
ERROR_CODES = {
    'INVALID_INPUT': ('VALIDATION', 422),
    'UNAUTHENTICATED': ('AUTHENTICATION', 401),
    'INVALID_CREDENTIALS': ('AUTHENTICATION', 401),
    'SESSION_EXPIRED': ('AUTHENTICATION', 401),
    'UNAUTHORIZED_SCOPE': ('AUTHORIZATION', 403),
    'RESOURCE_NOT_FOUND': ('NOT_FOUND', 404),
    'UNSUPPORTED_CAPABILITY': ('CAPABILITY', 501),
    'CONFLICT': ('CONFLICT', 409),
    'DUPLICATE_OPERATION': ('IDEMPOTENCY', 409),
    'PROVIDER_DEGRADED': ('DEPENDENCY', 503),
    'SERVICE_UNAVAILABLE': ('DEPENDENCY', 503),
}
UNAVAILABLE_CODES = ('PROVIDER_DEGRADED', 'SERVICE_UNAVAILABLE')
LIFECYCLE_STAGES = ['REQUESTED', 'AUTHORIZED', 'DISPATCHED', 'ACKNOWLEDGED', 'CONFIRMED', 'FAILED', 'UNKNOWN',
                    'CANCELLED']
VALUE_STATES = ['KNOWN', 'UNKNOWN', 'UNAVAILABLE', 'NOT_APPLICABLE']
EXPECTED_COUNTS = {
    'CURRENT_OBSERVED': 9, 'CURRENT_SOURCE_DERIVED': 0, 'PRESENTATION_DERIVED': 1,
    'LOCAL_UI_STATE_PROPOSED': 5, 'FUTURE_PROPOSED': 61, 'UNRESOLVED_FAIL_CLOSED': 36,
}
FIELD_SHARED_KEYS = (
    'proposed_contract_id', 'proposed_response_pointer', 'proposed_schema_id', 'proposed_type', 'nullable',
    'required', 'proposed_enum_or_unit', 'proposed_request_constraints', 'proposed_notes', 'ownership_basis',
    'ownership_resolution', 'evidence', 'evidence_classification',
)
OBSERVED_MARKERS = (
    'OBSERVED_RUNTIME_RESPONSE', 'OBSERVED_RUNTIME_NEGATIVE_VALIDATION', 'CURRENT_VERIFIED_RUNTIME_OBSERVATION',
    'runtime_subject', 'verification_environment',
)
SAFETY_CONSTANTS = (
    ('G02-PUMP-INTENT-V1', '/properties/data/properties/intent/properties/execution_authority', 'BACKEND_ONLY',
     'execution_authority'),
    ('G02-PUMP-INTENT-V1',
     '/properties/data/properties/intent/properties/client_direct_actuation_permitted', False,
     'client_direct_actuation_permitted'),
    ('G02-PUMP-STOP-V1', '/properties/data/properties/intent/properties/execution_authority', 'BACKEND_ONLY',
     'execution_authority'),
    ('G02-PUMP-STOP-V1',
     '/properties/data/properties/intent/properties/client_direct_actuation_permitted', False,
     'client_direct_actuation_permitted'),
    ('G02-VENT-INTENT-V1', '/properties/data/properties/window/properties/execution_authority', 'BACKEND_ONLY',
     'execution_authority'),
    ('G02-VENT-INTENT-V1',
     '/properties/data/properties/window/properties/client_direct_actuation_permitted', False,
     'client_direct_actuation_permitted'),
    ('G02-AUTOMATION-PAUSE-V1', '/properties/data/properties/execution_authority', 'BACKEND_ONLY',
     'execution_authority'),
    ('G02-AUTOMATION-PAUSE-V1', '/properties/data/properties/client_direct_actuation_permitted', False,
     'client_direct_actuation_permitted'),
    ('G03-DISEASE-JOB-V1',
     '/properties/data/properties/rule5/properties/advisory/properties/automatic_treatment', False,
     'automatic_treatment'),
    ('G03-DISEASE-JOB-V1',
     '/properties/data/properties/rule5/properties/advisory/properties/diagnosis_confirmed', False,
     'diagnosis_confirmed'),
    ('G03-IMAGE-UPLOAD-V1', '/properties/data/properties/upload/properties/diagnosis_status',
     'NOT_DIAGNOSED_RECEIPT_ONLY', 'diagnosis_status'),
    ('G06-PREPLANT-PERSIST-V1', '/properties/data/properties/safety/properties/actuation_permitted', False,
     'actuation_permitted'),
)


_CACHE = {}


class FieldError(ValueError):
    """A semantic validation failure."""


def require(condition, message):
    if not condition:
        raise FieldError(message)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git_blob(data: bytes) -> str:
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()


def canonical(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')


def _git(*args, input_bytes=None):
    return subprocess.run(['git', *args], cwd=REPO_ROOT, input=input_bytes, capture_output=True, check=True).stdout


def git_rev(rev: str) -> str:
    return _git('rev-parse', rev).decode('utf-8').strip()


def git_is_ancestor(older: str, newer: str) -> bool:
    return subprocess.run(['git', 'merge-base', '--is-ancestor', older, newer], cwd=REPO_ROOT,
                          capture_output=True).returncode == 0


def entry_baseline() -> dict:
    """Every file of the entry commit under the owned root, mapped to its Git blob SHA-1."""
    if 'baseline' not in _CACHE:
        baseline = {}
        for line in _git('ls-tree', '-r', ENTRY, '--', OWNED_PREFIX).decode('utf-8').splitlines():
            meta, path = line.split('\t', 1)
            require(path.startswith(OWNED_PREFIX), f'entry tree path outside the owned root: {path}')
            baseline[path[len(OWNED_PREFIX):]] = meta.split()[2]
        _CACHE['baseline'] = baseline
    return _CACHE['baseline']


def git_blobs(shas) -> dict:
    """Content of Git blobs by SHA-1, read from the local object database (no working-tree access)."""
    missing = sorted({sha for sha in shas if sha not in _CACHE})
    if missing:
        out = _git('cat-file', '--batch', input_bytes=('\n'.join(missing) + '\n').encode('ascii'))
        pos = 0
        for sha in missing:
            end = out.index(b'\n', pos)
            header = out[pos:end].decode('ascii').split()
            require(len(header) == 3 and header[0] == sha and header[1] == 'blob',
                    f'git object is not a blob: {sha}')
            size = int(header[2])
            data = out[end + 1:end + 1 + size]
            require(len(data) == size and out[end + 1 + size:end + 2 + size] == b'\n',
                    f'truncated git object: {sha}')
            _CACHE[sha] = data
            pos = end + 2 + size
    return {sha: _CACHE[sha] for sha in shas}


def schema_id(contract_id: str, kind: str) -> str:
    return f'{NS}:contract:{contract_id}:{kind}:{SCHEMA_VERSION}'


def common_id(name: str) -> str:
    return f'{NS}:common:{name}:{SCHEMA_VERSION}'


def resolve_pointer(doc, pointer):
    node = doc
    for seg in pointer.strip('/').split('/') if pointer.strip('/') else []:
        node = node[int(seg)] if isinstance(node, list) else node[seg]
    return node


def collect_refs(node, out):
    if isinstance(node, dict):
        for key, value in node.items():
            if key == '$ref' and isinstance(value, str):
                out.append(value)
            else:
                collect_refs(value, out)
    elif isinstance(node, list):
        for value in node:
            collect_refs(value, out)


class Context:
    def __init__(self, root):
        self.root = Path(root)
        self._json = {}
        self._schemas = None
        self._registry = None
        self._validators = {}

    def read(self, rel):
        if rel not in self._json:
            self._json[rel] = json.loads((self.root / rel).read_text(encoding='utf-8'))
        return self._json[rel]

    def text(self, rel):
        return (self.root / rel).read_text(encoding='utf-8')

    def baseline(self):
        return entry_baseline()

    def blobs(self, shas):
        return git_blobs(shas)

    def files(self):
        return sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob('*')
                      if p.is_file() and '__pycache__' not in p.parts and not p.name.endswith('.pyc'))

    def schemas(self):
        if self._schemas is None:
            out = {}
            for path in sorted((self.root / 'schemas/proposed').rglob('*.json')):
                if path.name == 'schema-manifest.json':
                    continue
                schema = json.loads(path.read_text(encoding='utf-8'))
                out[schema['$id']] = (path.relative_to(self.root).as_posix(), schema)
            self._schemas = out
        return self._schemas

    def registry(self):
        if self._registry is None:
            from referencing import Registry, Resource
            self._registry = Registry().with_resources(
                [(sid, Resource.from_contents(schema)) for sid, (_, schema) in self.schemas().items()])
        return self._registry

    def validator(self, sid):
        if sid not in self._validators:
            from jsonschema import Draft202012Validator, FormatChecker
            require(sid in self.schemas(), f'unknown schema reference: {sid}')
            self._validators[sid] = Draft202012Validator(self.schemas()[sid][1], registry=self.registry(), format_checker=FormatChecker(formats=["date-time", "date"]))
        return self._validators[sid]

    def first_error(self, sid, instance):
        errors = sorted(self.validator(sid).iter_errors(instance), key=lambda e: list(e.absolute_path))
        if not errors:
            return None
        err = errors[0]
        return f"/{'/'.join(str(p) for p in err.absolute_path)}: {err.message}"


# ---------------------------------------------------------------------------
# Schema pointer derivation (mirrors the R1B field typing rules)
# ---------------------------------------------------------------------------

def _resolve_ref(ref, base, schemas):
    target_id, _, fragment = ref.partition('#')
    if target_id:
        require(target_id in schemas, f'unresolved $ref base: {target_id}')
        base = schemas[target_id][1]
    if not fragment:
        return base, base
    node = base
    for seg in fragment.lstrip('/').split('/'):
        require(isinstance(node, dict) and seg in node, f'unresolved $ref fragment: {ref}')
        node = node[seg]
    return node, base


def _deref(node, base, schemas):
    seen = 0
    while isinstance(node, dict) and '$ref' in node and seen < 20:
        node, base = _resolve_ref(node['$ref'], base, schemas)
        seen += 1
    return node, base


def _unwrap(node, base, schemas):
    node, base = _deref(node, base, schemas)
    if 'oneOf' in node:
        others = [b for b in node['oneOf'] if b != {'type': 'null'}]
        if len(others) == 1:
            return _unwrap(others[0], base, schemas)
    if 'properties' not in node and 'allOf' in node:
        for member in node['allOf']:
            if isinstance(member, dict) and ('properties' in member or '$ref' in member):
                return _unwrap(member, base, schemas)
    return node, base


def locate(schema, pointer, schemas):
    node, base = schema, schema
    required = True
    for seg in pointer.strip('/').split('/'):
        node, base = _unwrap(node, base, schemas)
        require('properties' in node or 'items' in node, f'pointer segment {seg!r} has no properties')
        if seg == '*':
            require('items' in node, 'pointer step * on a non-array schema')
            node = node['items']
            continue
        require(seg in node.get('properties', {}), f'pointer segment {seg!r} does not exist')
        required = seg in node.get('required', [])
        node = node['properties'][seg]
    return node, base, required


def describe(node, base, schemas):
    if isinstance(node, dict) and '$ref' in node:
        target, tbase = _resolve_ref(node['$ref'], base, schemas)
        typ, nullable, enum_or_unit = describe(target, tbase, schemas)
        if 'pattern' in node:
            enum_or_unit = f"pattern: {node['pattern']}"
        return typ, nullable, enum_or_unit
    if 'oneOf' in node:
        branches = node['oneOf']
        others = [b for b in branches if b != {'type': 'null'}]
        if len(others) == 1 and len(others) != len(branches):
            typ, _, enum_or_unit = describe(others[0], base, schemas)
            return typ, True, enum_or_unit
        return describe(branches[0], base, schemas)
    if 'allOf' in node:
        for member in node['allOf']:
            if isinstance(member, dict) and ('$ref' in member or 'type' in member):
                typ, nullable, enum_or_unit = describe(member, base, schemas)
                if 'pattern' in node:
                    enum_or_unit = f"pattern: {node['pattern']}"
                return typ, nullable, enum_or_unit
        return 'object', False, 'none'
    typ = node.get('type')
    if typ is None and 'const' in node:
        value = node['const']
        typ = ('boolean' if isinstance(value, bool) else 'string' if isinstance(value, str)
               else 'integer' if isinstance(value, int) else 'number' if isinstance(value, float) else None)
    if typ is None and 'enum' in node:
        typ = 'string'
    nullable = False
    if isinstance(typ, list):
        nullable = 'null' in typ
        typ = [x for x in typ if x != 'null'][0]
    enum_or_unit = 'none'
    if typ == 'array':
        item, ibase = _deref(node['items'], base, schemas)
        item_type, _, _ = describe(item, ibase, schemas)
        return f'array<{item_type}>', nullable, enum_or_unit
    if typ == 'object' or typ is None:
        return ('object' if typ == 'object' else 'unspecified'), nullable, enum_or_unit
    if 'enum' in node:
        enum_or_unit = ' | '.join(str(v) for v in node['enum'] if v is not None)
    elif 'const' in node:
        enum_or_unit = f"const: {node['const']}"
    elif 'x-unit' in node:
        enum_or_unit = f"unit: {node['x-unit']}"
    elif node.get('format') == 'date-time':
        enum_or_unit = 'UTC timestamp (RFC 3339 with Z suffix)'
    elif 'pattern' in node:
        enum_or_unit = f"pattern: {node['pattern']}"
    return typ, nullable, enum_or_unit


# ---------------------------------------------------------------------------
# Verification items
# ---------------------------------------------------------------------------

def check_schema_package(ctx):
    from jsonschema import Draft202012Validator
    manifest = ctx.read('schemas/proposed/schema-manifest.json')
    require(manifest['classification'] == 'PROPOSED_MOCK_ONLY' and manifest['production_approved'] is False
            and manifest['actual_backend_implementation_claim'] is False and manifest['runtime_verified'] is False,
            'schema manifest flags changed')
    require(manifest['json_schema_dialect'] == DRAFT and manifest['schema_namespace'] == NS
            and manifest['schema_version'] == SCHEMA_VERSION, 'schema manifest dialect, namespace or version changed')
    expected = {e['path']: e['schema_id'] for e in manifest['common']}
    for contract in manifest['contracts']:
        for entry in contract['schemas']:
            expected[entry['path']] = entry['schema_id']
    actual = {rel for rel in ctx.files() if rel.startswith('schemas/proposed/') and rel.endswith('.json')
              and rel != 'schemas/proposed/schema-manifest.json'}
    require(actual == set(expected), 'schema file set differs from the schema manifest')
    require(manifest['schema_count'] == len(expected) == 128 and manifest['common_schema_count'] == 14
            and manifest['contract_schema_count'] == 114, 'schema counts changed')
    schemas = ctx.schemas()
    require(set(schemas) == set(expected.values()), 'schema $id set differs from the schema manifest')
    refs_checked = 0
    for path, sid in expected.items():
        rel, schema = schemas[sid]
        require(rel == path, f'schema {sid} is stored at {rel}, not {path}')
        require(schema.get('$schema') == DRAFT, f'schema {sid} does not declare the 2020-12 dialect')
        require(isinstance(schema.get('title'), str) and schema['title']
                and isinstance(schema.get('description'), str) and schema['description'],
                f'schema {sid} lacks a title or description')
        for key, value in FLAGS.items():
            require(schema.get(key) == value, f'proposed schema flag {key} must be {value!r} in {sid}')
        try:
            Draft202012Validator.check_schema(schema)
        except Exception as exc:  # noqa: BLE001
            raise FieldError(f'schema {sid} is not a valid JSON Schema: {exc}') from None
        refs = []
        collect_refs(schema, refs)
        for ref in refs:
            require(not ref.startswith(('http://', 'https://', '../', '#/components')),
                    f'schema {sid} references something outside the package: {ref}')
            target, _, fragment = ref.partition('#')
            if target:
                require(target in schemas, f'schema {sid} has an unresolved $ref: {ref}')
                base = schemas[target][1]
            else:
                base = schema
            if fragment:
                node = base
                for seg in fragment.lstrip('/').split('/'):
                    require(isinstance(node, dict) and seg in node, f'schema {sid} has an unresolved $ref: {ref}')
                    node = node[seg]
            refs_checked += 1
    envelope = schemas[common_id('error-envelope')][1]
    codes = envelope['$defs']['errorCode']['enum']
    require(sorted(codes) == sorted(ERROR_CODES), 'error code set changed')
    mapping = {}
    for rule in envelope['properties']['error']['allOf']:
        then = rule.get('then', {}).get('properties', {})
        condition = rule.get('if', {}).get('properties', {}).get('code', {})
        if 'const' in then.get('category', {}) and 'const' in then.get('http_status', {}):
            for code in condition.get('enum') or [condition.get('const')]:
                mapping[code] = (then['category']['const'], then['http_status']['const'])
    require(mapping == ERROR_CODES, 'error code to category and status mapping is incomplete or changed')
    return {'schema_count': len(schemas), 'common_schemas': manifest['common_schema_count'],
            'contract_schemas': manifest['contract_schema_count'], 'refs_resolved': refs_checked,
            'error_codes': len(codes)}


def check_contract_index(ctx):
    index = ctx.read('contracts/proposed/contract-index.json')
    screens_doc = ctx.read('design/screen-contracts.json')
    screens = {s['screen_id']: s for s in screens_doc['screens']}
    declared = screens_doc['proposed_future_contracts']
    require(index['classification'] == 'PROPOSED_MOCK_ONLY' and index['production_approved'] is False
            and index['actual_backend_implementation_claim'] is False and index['runtime_verified'] is False,
            'contract index flags changed')
    contracts = index['contracts']
    require(index['contract_count'] == len(contracts) == len(declared) == 27, 'contract count changed')
    require({c['contract_id'] for c in contracts} == set(declared),
            'contract index IDs differ from the screen contracts')
    schema_files = {rel for rel in ctx.files() if rel.startswith('schemas/proposed/')}
    asynchronous = 0
    for contract in contracts:
        cid = contract['contract_id']
        reference = declared[cid]
        require(contract['method'] == reference['method'] and contract['path'] == reference['path']
                and contract['group'] == reference['group'],
                f'contract {cid} method, path or group differs from the screen contract')
        require(contract['path'].startswith('/api/v2/'), f'proposed contract path outside /api/v2/: {cid}')
        require(contract['method'] in ('GET', 'POST', 'PUT'), f'unsupported proposed method on {cid}')
        kinds = list(contract['schemas'])
        require(('request' in kinds) != ('no-body' in kinds), f'contract {cid} must have exactly one request kind')
        for kind in ('success', 'failure', 'unavailable'):
            require(kind in kinds, f'contract {cid} lacks its {kind} schema')
        require(('pending' in kinds) == bool(contract['async']),
                f'contract {cid} must have a pending schema exactly when it is asynchronous')
        require((contract['pending_status'] is not None) == bool(contract['async']),
                f'contract {cid} pending status does not match its asynchronous flag')
        asynchronous += bool(contract['async'])
        require(contract['failure_codes'] and set(contract['failure_codes']) <= set(ERROR_CODES)
                and not set(contract['failure_codes']) & set(UNAVAILABLE_CODES),
                f'contract {cid} declares an unknown failure code')
        require(contract['unavailable_codes'] == list(UNAVAILABLE_CODES),
                f'contract {cid} unavailable codes changed')
        require(contract['screens'] and all(s in screens for s in contract['screens']),
                f'contract {cid} names an unknown screen')
        for screen in contract['screens']:
            require(cid in screens[screen]['proposed_contract_ids'],
                    f'screen {screen} does not list contract {cid}')
        for kind, entry in contract['schemas'].items():
            require(entry['schema_id'] == schema_id(cid, kind), f'contract {cid} {kind} schema id is wrong')
            require(entry['path'] in schema_files, f'contract {cid} {kind} schema file is missing')
        require(contract['fixtures']['count'] == len(contract['fixtures']['ids']) > 0,
                f'contract {cid} fixture list is inconsistent')
        require(contract['safety_invariants'], f'contract {cid} declares no safety invariant')
    groups = {g['group']: g['contract_count'] for g in index['groups']}
    require(groups == {f'G0{i}': sum(1 for c in contracts if c['group'] == f'G0{i}') for i in range(1, 7)}
            and len(groups) == 6, 'contract group counts are inconsistent')
    ownership = index['field_ownership']
    require(ownership['field_count'] == len(ownership['fields']) == 61
            and ownership['resolved_in_r1b'] == 18, 'field ownership counts changed')
    for field in ownership['fields']:
        require(field['owner_contract_id'] in declared, 'field owner is not a proposed contract')
        require(field['response_pointer'].startswith('/data/'), 'field pointer does not address response data')
        require(field['screen_id'] in screens
                and field['owner_contract_id'] in screens[field['screen_id']]['proposed_contract_ids'],
                'field owner is not listed by its screen')
    return {'contracts': len(contracts), 'groups': len(groups), 'asynchronous': asynchronous,
            'field_owners': ownership['field_count']}


def check_safety_boundaries(ctx):
    schemas = ctx.schemas()
    for cid, path, value, label in SAFETY_CONSTANTS:
        sid = schema_id(cid, 'success')
        require(sid in schemas, f'success schema missing for {cid}')
        node = schemas[sid][1]
        for seg in path.strip('/').split('/'):
            require(isinstance(node, dict) and seg in node, f'safety constant {label} is missing in {cid}')
            node = node[seg]
        require(isinstance(node, dict) and node.get('const') == value,
                f'{label} must be {value!r} in {cid}')
    version = schemas[common_id('version-info')][1]['properties']
    for key, value in (('classification', 'PROPOSED_MOCK_ONLY'), ('production_approved', False),
                       ('actual_backend_implementation_claim', False)):
        require(version[key].get('const') == value, f'version-info {key} must be {value!r}')
    lifecycle = schemas[common_id('control-lifecycle')][1]
    require(lifecycle['$defs']['stage']['enum'] == LIFECYCLE_STAGES, 'control lifecycle stages changed')
    states = schemas[common_id('unknown-unavailable')][1]
    require(states['$defs']['valueState']['enum'] == VALUE_STATES, 'value state enumeration changed')
    return {'safety_constants': len(SAFETY_CONSTANTS) + 3,
            'control_contracts': len({c for c, _, _, _ in SAFETY_CONSTANTS if c.startswith('G02')})}


def check_segregation(ctx):
    fixture_manifest = ctx.read('fixtures/proposed/fixture-manifest.json')
    for entry in fixture_manifest['fixtures']:
        text = (ctx.root / entry['path']).read_text(encoding='utf-8')
        for marker in OBSERVED_MARKERS:
            require(marker not in text,
                    f'proposed fixture carries an observed-runtime marker: {entry["path"]} ({marker})')
    for rel in ctx.files():
        if rel.startswith('schemas/proposed/') and rel.endswith('.json'):
            text = (ctx.root / rel).read_text(encoding='utf-8')
            for marker in ('openapi-current', 'schemas/current', 'OBSERVED_RUNTIME'):
                require(marker not in text, f'proposed schema references the current contract: {rel} ({marker})')
    for rel in ('fixtures/current/fixture-manifest.json', 'schemas/current/schema-manifest.json'):
        text = (ctx.root / rel).read_text(encoding='utf-8')
        require('fixtures/proposed/' not in text and 'schemas/proposed/' not in text,
                f'current manifest references a proposed path: {rel}')
    record = ctx.read('evidence/cp02b-r1b/entry-integrity-record.json')
    observed = record['immutable_subjects']['observed_fixture_sha256']
    require(len(observed) == 9, 'observed fixture count changed')
    for name, digest in observed.items():
        data = (ctx.root / 'fixtures/current' / name).read_bytes()
        require(sha256_bytes(data) == digest, f'observed fixture changed: {name}')
    for sid in ctx.schemas():
        require(sid.startswith(NS + ':'), f'proposed schema $id outside the proposed namespace: {sid}')
    return {'proposed_fixtures': len(fixture_manifest['fixtures']), 'observed_fixtures': len(observed),
            'observed_fixtures_unchanged': True}


def check_fixtures(ctx):
    manifest = ctx.read('fixtures/proposed/fixture-manifest.json')
    require(manifest['fixture_scope'] == 'PROPOSED_MOCK_ONLY_SYNTHETIC' and manifest['classification'] ==
            'PROPOSED_MOCK_ONLY' and manifest['production_approved'] is False
            and manifest['actual_backend_implementation_claim'] is False and manifest['runtime_observed'] is False,
            'fixture manifest flags changed')
    entries = manifest['fixtures']
    require(manifest['fixture_count'] == len(entries) == 263 and manifest['contract_count'] == 27,
            'fixture counts changed')
    actual = {rel for rel in ctx.files() if rel.startswith('fixtures/proposed/') and rel.endswith('.json')
              and rel != 'fixtures/proposed/fixture-manifest.json'}
    require(actual == {e['path'] for e in entries}, 'fixture file set differs from the fixture manifest')
    ids = [e['fixture_id'] for e in entries]
    require(len(ids) == len(set(ids)), 'duplicate fixture id')
    index = {c['contract_id']: c for c in ctx.read('contracts/proposed/contract-index.json')['contracts']}
    envelope_id = common_id('fixture-envelope')
    by_variant, by_scenario = Counter(), Counter()
    invalid_requests = 0
    for entry in entries:
        rel = entry['path']
        data = (ctx.root / rel).read_bytes()
        require(len(data) == entry['bytes'] and sha256_bytes(data) == entry['sha256'],
                f'fixture file hash mismatch: {rel}')
        fixture = json.loads(data)
        require(fixture['fixture_id'] == entry['fixture_id'] and fixture['contract_id'] == entry['contract_id']
                and fixture['variant'] == entry['variant'] and fixture['scenario'] == entry['scenario'],
                f'fixture manifest metadata mismatch: {rel}')
        error = ctx.first_error(envelope_id, fixture)
        require(error is None, f'fixture envelope invalid: {rel} at {error}')
        without = {k: v for k, v in fixture.items() if k != 'integrity'}
        require(sha256_bytes(canonical(without)) == fixture['integrity']['sha256'] == entry['integrity_sha256'],
                f'fixture integrity hash mismatch: {rel}')
        require(fixture['response']['status'] == fixture['expected_status'] == entry['expected_status'],
                f'fixture status mismatch: {rel}')
        request_ref, response_ref = fixture['schema_refs']['request'], fixture['schema_refs']['response']
        request_error = ctx.first_error(request_ref, fixture['request'])
        if fixture['request_validation'] == 'VALID':
            require(request_error is None, f'fixture request invalid: {rel} at {request_error}')
        else:
            require(fixture['request_validation'] == 'INTENTIONALLY_INVALID',
                    f'unknown request_validation value: {rel}')
            require(request_error is not None, f'intentionally invalid request validates: {rel}')
            invalid_requests += 1
        body = fixture['response']['body']
        body_error = ctx.first_error(response_ref, body)
        require(body_error is None, f'fixture response body invalid: {rel} at {body_error}')
        by_variant[fixture['variant']] += 1
        by_scenario[fixture['scenario']] += 1
        if fixture['variant'] in ('success', 'pending'):
            success_error = ctx.first_error(schema_id(fixture['contract_id'], 'success'), body)
            require(success_error is None, f'fixture body is not a success response: {rel} at {success_error}')
        else:
            err = body['error']
            require(ERROR_CODES.get(err['code']) == (err['category'], err['http_status']),
                    f'fixture error code, category and status disagree: {rel}')
            require(err['http_status'] == fixture['expected_status'], f'fixture error status mismatch: {rel}')
            if fixture['variant'] == 'unavailable':
                require(err['code'] in UNAVAILABLE_CODES, f'unavailable fixture carries code {err["code"]}: {rel}')
            else:
                require(err['code'] in index[fixture['contract_id']]['failure_codes'],
                        f'failure fixture carries an undeclared code: {rel}')
            if fixture['scenario'] == 'INVALID_INPUT':
                require(err['details'] and err['details'][0]['pointer'], f'invalid-input fixture lacks details: {rel}')
    require(dict(by_variant) == manifest['counts_by_variant'], 'fixture variant counts are inconsistent')
    require(dict(by_scenario) == manifest['counts_by_scenario'], 'fixture scenario counts are inconsistent')
    require(invalid_requests == 27, 'invalid request fixture count changed')
    return {'fixtures': len(entries), 'by_variant': dict(sorted(by_variant.items())),
            'by_scenario': dict(sorted(by_scenario.items())), 'invalid_requests': invalid_requests}


def check_field_ownership(ctx):
    matrix = ctx.read('contracts/SCREEN_FIELD_BINDING_MATRIX.json')
    requirements = ctx.read('contracts/proposed/FIELD_REQUIREMENTS.json')
    fields = [b for b in matrix['bindings'] if b['source_kind'] == 'FUTURE_PROPOSED']
    require(len(fields) == len(requirements['fields']) == requirements['field_count'] == 61,
            'proposed field count changed')
    records = {(r['screen_id'], r['mapping_key']): r for r in requirements['fields']}
    schemas = ctx.schemas()
    resolved = 0
    for binding in fields:
        key = (binding['screen_id'], binding['mapping_key'])
        require(key in records, f'field requirement missing for {key[0]} {key[1]}')
        record = records[key]
        owner = binding['proposed_contract_id']
        require(owner is not None and owner in binding['proposed_contract_ids'],
                f'proposed owner not among candidates: {key[0]} {key[1]}')
        for shared in FIELD_SHARED_KEYS:
            require(binding[shared] == record[shared],
                    f'field requirement differs from the matrix on {shared}: {key[0]} {key[1]}')
        require(binding['endpoint_id'] is None and binding['response_json_pointer'] is None,
                f'proposed field claims a current endpoint or pointer: {key[0]} {key[1]}')
        require(binding['evidence_classification'] == 'PROPOSED_SYNTHETIC_FIXTURE_NOT_OBSERVED'
                and binding['evidence'].startswith('fixtures/proposed/')
                and (ctx.root / binding['evidence']).is_file(),
                f'proposed field evidence is not a proposed fixture: {key[0]} {key[1]}')
        sid = schema_id(owner, 'success')
        require(binding['proposed_schema_id'] == sid, f'proposed schema id is wrong: {key[0]} {key[1]}')
        try:
            node, base, required = locate(schemas[sid][1], binding['proposed_response_pointer'], schemas)
        except FieldError as exc:
            raise FieldError(f'proposed pointer does not resolve: {key[0]} {key[1]} ({exc})') from None
        typ, nullable, enum_or_unit = describe(node, base, schemas)
        require(binding['proposed_type'] == typ, f'proposed field type differs from the schema: {key[0]} {key[1]}')
        require(binding['nullable'] is nullable and binding['required'] is required,
                f'proposed field nullability or requiredness differs from the schema: {key[0]} {key[1]}')
        require(binding['proposed_enum_or_unit'] == enum_or_unit,
                f'proposed field enum or unit differs from the schema: {key[0]} {key[1]}')
        require('TO_BE_SPECIFIED' not in json.dumps(binding), f'placeholder left in a proposed field: {key[0]} {key[1]}')
        basis = binding['ownership_basis']
        require(basis in ('RESOLVED_IN_R1B', 'SINGLE_CANDIDATE_IN_R1A'),
                f'unknown ownership basis: {key[0]} {key[1]}')
        if basis == 'RESOLVED_IN_R1B':
            resolved += 1
            require(len(binding['proposed_contract_ids']) > 1 and binding['ownership_resolution'],
                    f'resolved ownership lacks a resolution note: {key[0]} {key[1]}')
        else:
            require(len(binding['proposed_contract_ids']) == 1 and binding['ownership_resolution'] is None,
                    f'single-candidate ownership is inconsistent: {key[0]} {key[1]}')
    require(resolved == requirements['ownership_resolved_in_r1b'] == 18, 'resolved ownership count changed')
    return {'fields': len(fields), 'resolved_in_r1b': resolved}


def check_unresolved_resolution(ctx):
    report = ctx.read('evidence/cp02b-r1b/field-resolution-report.json')
    matrix = ctx.read('contracts/SCREEN_FIELD_BINDING_MATRIX.json')
    inventory = ctx.read('contracts/endpoint-inventory.json')
    record = ctx.read('evidence/cp02b-r1b/entry-integrity-record.json')
    blobs = record['reviewed_source_blob_sha1']
    operations = {o['endpoint_id']: o for o in inventory['operations'] + inventory['source_only_routes']}
    unresolved = {(b['screen_id'], b['mapping_key']) for b in matrix['bindings']
                  if b['source_kind'] == 'UNRESOLVED_FAIL_CLOSED'}
    require(len(unresolved) == report['field_count'] == len(report['fields']) == 36,
            'unresolved field count changed')
    require({(f['screen_id'], f['mapping_key']) for f in report['fields']} == unresolved,
            'resolution report does not cover every unresolved binding')
    require(report['matrix_changed'] is False and report['runtime_verified'] is False
            and report['backend_modified'] is False,
            'resolution report claims a matrix change, a runtime verification or a backend modification')
    outcomes = report['outcomes']
    require(set(outcomes) == set('ABCDEF'), 'outcome taxonomy is not A-F')
    counts = Counter()
    references = 0
    for field in report['fields']:
        label = f"{field['screen_id']} {field['mapping_key']}"
        outcome = field['outcome']
        require(outcome in outcomes, f'unknown outcome: {label}')
        require(field['outcome_label'] == outcomes[outcome]['label'], f'outcome label mismatch: {label}')
        require(field['matrix_source_kind'] == 'UNRESOLVED_FAIL_CLOSED' and field['matrix_changed'] is False
                and field['runtime_verified'] is False, f'field outcome claims a change or verification: {label}')
        require(field['finding'] and field['recommended_disposition'], f'field outcome lacks a finding: {label}')
        for source in field['source']:
            require(source['git_blob_sha1'] == blobs.get(source['file']),
                    f'source blob sha1 differs from the entry record: {source["file"]}')
            require(1 <= source['line_start'] <= source['line_end'], f'source line range is invalid: {label}')
            references += 1
        operation = field['source_operation']
        if operation is None:
            require(outcome in ('E', 'F'), f'outcome {outcome} without a source operation: {label}')
        else:
            require(operation in operations, f'unknown source operation: {label}')
            method = operations[operation]['method']
            if outcome == 'A':
                require(field['source_operation_listed_by_screen'] is True and field['observed_fixture']
                        and field['observed_pointer'], f'outcome A lacks a listed operation or fixture: {label}')
                fixture = json.loads((ctx.root / field['observed_fixture']).read_text(encoding='utf-8'))
                try:
                    resolve_pointer(fixture['response'], field['observed_pointer'])
                except (KeyError, IndexError, TypeError, ValueError):
                    raise FieldError(f'observed pointer does not resolve in the fixture: {label}') from None
                require(fixture['endpoint_id'] == operation, f'fixture endpoint mismatch: {label}')
            elif outcome == 'B':
                require(method == 'GET' and field['source_operation_listed_by_screen'] is True,
                        f'outcome B requires a listed GET operation: {label}')
            elif outcome == 'C':
                require(field['source_operation_listed_by_screen'] is True and field['source_pointer'],
                        f'outcome C requires a listed operation and a pointer: {label}')
            elif outcome == 'D':
                require(method in ('POST', 'PUT'), f'outcome D requires a POST or PUT operation: {label}')
        if outcome == 'E':
            require(field['source_pointer'] is None, f'client-local field claims a wire pointer: {label}')
        if outcome == 'F':
            require(field['source_pointer'] is None, f'outcome F claims a wire pointer: {label}')
        counts[outcome] += 1
    require(dict(counts) == report['outcome_counts'] == {k: v['count'] for k, v in outcomes.items()},
            'outcome counts are inconsistent')
    require(report['verification']['source_references'] == references
            == report['verification']['source_references_verified'], 'source reference count is inconsistent')
    return {'fields': len(report['fields']), 'outcomes': dict(sorted(counts.items())), 'source_refs': references}


def check_matrix_metadata(ctx):
    matrix = ctx.read('contracts/SCREEN_FIELD_BINDING_MATRIX.json')
    requirements = ctx.read('contracts/proposed/FIELD_REQUIREMENTS.json')
    index = ctx.read('contracts/proposed/contract-index.json')
    screens = ctx.read('design/screen-contracts.json')
    require(matrix['checkpoint'] == CHECKPOINT and matrix['entry'] == ENTRY, 'binding matrix checkpoint or entry is stale')
    r1b = matrix['r1b']
    require(r1b['checkpoint'] == CHECKPOINT and r1b['entry'] == ENTRY
            and r1b['previous_checkpoint'] == R1A_CHECKPOINT and r1b['previous_entry'] == PARTIAL_ENTRY,
            'binding matrix R1B block is inconsistent')
    require(r1b['current_endpoint_claimed_for_proposed_fields'] is False,
            'current endpoint claimed for proposed fields')
    require(r1b['runtime_verified'] is False, 'runtime verification claimed for the proposed package')
    require(r1b['future_proposed_fields'] == 61 and r1b['ownership_resolved_in_r1b'] == 18,
            'binding matrix R1B counts changed')
    for key in ('schema_package', 'contract_index', 'field_resolution_report'):
        require((ctx.root / r1b[key]).is_file(), f'binding matrix R1B path is missing: {r1b[key]}')
    require(requirements['checkpoint'] == 'R1B_PROPOSED_SCHEMAS_TYPED_NOT_APPROVED',
            'field requirements checkpoint is stale')
    require(index['checkpoint'] == CHECKPOINT and index['runtime_verified'] is False
            and index['production_approved'] is False, 'contract index checkpoint or flags are stale')
    require(screens['screen_count'] == len(screens['screens']) == 40
            and screens['production_exposure_approved_count'] == 0, 'screen contract counts changed')
    return {'matrix_checkpoint': matrix['checkpoint'], 'matrix_entry': matrix['entry'], 'screens': 40}


def check_r1a_invariants(ctx):
    path = ctx.root / 'conformance/validate_cp02b_r1a.py'
    spec = importlib.util.spec_from_file_location('r1a_validator', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    try:
        counts = module.validate(root=ctx.root)
    except module.FieldError as exc:
        raise FieldError(f'R1A invariant violated: {exc}') from None
    measured = {kind: counts.get(kind, 0) for kind in EXPECTED_COUNTS}
    require(measured == EXPECTED_COUNTS, 'field category counts changed')
    return {'counts': measured}


def check_current_immutability(ctx):
    openapi = (ctx.root / 'contracts/openapi-current.json').read_bytes()
    require(sha256_bytes(openapi) == OPENAPI_SHA, 'original OpenAPI changed')
    document = json.loads(openapi)
    schema_manifest = ctx.read('schemas/current/schema-manifest.json')
    require(len(document['components']['schemas']) == schema_manifest['schema_count'] == 22,
            'current schema count changed')
    current_schemas = {rel for rel in ctx.files() if rel.startswith('schemas/current/')}
    expected_schemas = {f"schemas/current/{e['path']}" for e in schema_manifest['schemas']} | {
        'schemas/current/schema-manifest.json', 'schemas/current/README.md'}
    require(current_schemas == expected_schemas, 'current schema file set changed')
    for entry in schema_manifest['schemas']:
        require(json.loads((ctx.root / 'schemas/current' / entry['path']).read_text(encoding='utf-8'))
                == document['components']['schemas'][entry['name']], f'current schema changed: {entry["name"]}')
    fixture_manifest = ctx.read('fixtures/current/fixture-manifest.json')
    require(fixture_manifest['fixture_count'] == len(fixture_manifest['fixtures']) == 9, 'current fixture count changed')
    for entry in fixture_manifest['fixtures']:
        data = (ctx.root / 'fixtures/current' / entry['path']).read_bytes()
        require(len(data) == entry['bytes'] and sha256_bytes(data) == entry['sha256'],
                f'current fixture changed: {entry["path"]}')
    inventory = ctx.read('contracts/endpoint-inventory.json')
    routes = inventory['operations'] + inventory['source_only_routes']
    require(len(routes) == 57, 'route count not 57')
    require(inventory['production_exposure_policy']['production_eligible_route_count'] == 0
            and all(r.get('verification', {}).get('ui_exposure_eligible_for_production') is False for r in routes),
            'unapproved production exposure route')
    for rel in ('contracts/error-contract.md', 'contracts/openapi-availability.md', 'contracts/schema-snapshots.json'):
        require((ctx.root / rel).is_file(), f'current contract record is missing: {rel}')
    return {'openapi_sha256': OPENAPI_SHA, 'current_schemas': 22, 'current_fixtures': 9, 'routes': len(routes),
            'production_eligible_routes': 0}


def check_docs_sync(ctx):
    status = ctx.read('STATUS.json')
    require(status['checkpoint'] == CHECKPOINT and status['status'] == STATUS_VALUE,
            'status checkpoint is not R1B')
    require(status['subject_sha'] == ENTRY and status['base_sha'] == BASE
            and status['source_arena_branch'] == WORKING_BRANCH, 'status subject, base or branch is stale')
    require(status['lane_accepted'] is False and status['project_accepted'] is False
            and status['external_team_released'] is False and status['merge_performed'] is False,
            'status acceptance flags changed')
    require(status['field_mapping_counts'] == {kind.lower(): count for kind, count in EXPECTED_COUNTS.items()},
            'status field counts changed')
    require(status['next_action'] == NEXT_ACTION, 'status next action is stale')
    handoff = ctx.read('HANDOFF_MANIFEST.json')
    require(handoff['checkpoint'] == CHECKPOINT, 'handoff manifest checkpoint is stale')
    require(handoff['publication_target']['current_remote_head'] == ENTRY, 'handoff manifest remote head is stale')
    require(handoff['next_action'] == NEXT_ACTION, 'handoff manifest next action is stale')
    require(all(handoff['acceptance'][k] is False for k in ('lane_accepted', 'project_accepted',
                                                            'external_team_released')),
            'handoff manifest acceptance flags changed')
    require(handoff['scope']['shared_source_changed'] is False
            and handoff['scope']['proposed_contract_mock_server_implemented'] is False
            and handoff['scope']['fixture_replay_loopback_adapter_present'] is True
            and (ctx.root / handoff['scope']['fixture_replay_loopback_adapter']).is_file(),
            'handoff manifest scope changed')
    screens = ctx.read('design/screen-contracts.json')
    require(screens['checkpoint'] == CHECKPOINT, 'screen contracts checkpoint is stale')
    contracts = ctx.read('manifests/contract-manifest.json')
    require(contracts['checkpoint'] == CHECKPOINT
            and contracts['field_qualification']['proposed_schema_package_present'] is True
            and contracts['field_qualification']['backend_implementation_added'] is False
            and contracts['field_qualification']['runtime_verified'] is False
            and contracts['fixture_state']['proposed_mock_fixtures_implemented'] == 263,
            'contract manifest does not record the proposed package')
    architecture = ctx.text('architecture/FLUTTER_APPLICATION_ARCHITECTURE.md')
    require('Authorized Diagnostics (`SCR-I05`)' in architecture
            and 'Authorized Diagnostics (`SCR-I06`)' not in architecture,
            'architecture document misnames the authorized diagnostics screen')
    contract_ids = sorted(screens['proposed_future_contracts'])
    documents = {
        'STATUS.md': (CHECKPOINT, ENTRY, NEXT_ACTION),
        'CHANGELOG.md': (CHECKPOINT, ENTRY),
        'README.md': (CHECKPOINT, ENTRY, NEXT_ACTION),
        'RECOVERY.md': (CHECKPOINT, ENTRY, NEXT_ACTION),
        'FUTURE_CONTRACTS.md': (CHECKPOINT, 'PROPOSED_MOCK_ONLY', *contract_ids),
        'contracts/proposed/FIELD_REQUIREMENTS.md': ('CP02B-R1B',),
        'gaps/current-future-gap-matrix.md': (CHECKPOINT,),
        'evidence/cp02b-r1b/FIELD_RESOLUTION_REPORT.md': (CHECKPOINT,),
        QUALIFICATION_DOC: (CHECKPOINT,),
    }
    for rel, needles in documents.items():
        require((ctx.root / rel).is_file(), f'required document is missing: {rel}')
        text = ctx.text(rel)
        for needle in needles:
            require(needle in text, f'document {rel} does not mention {needle}')
    return {'documents_checked': len(documents) + 5}


def check_artifact_manifest(ctx):
    manifest = ctx.read('manifests/artifact-manifest.json')
    require(manifest['manifest_self_hash'] == 'NOT_RECORDED_SELF_REFERENTIAL', 'artifact manifest self hash changed')
    require(manifest['checkpoint'] == CHECKPOINT and manifest['entry'] == ENTRY and manifest['backend_base'] == BASE,
            'artifact manifest checkpoint, entry or base is stale')
    require(manifest['lane_accepted'] is False and manifest['project_accepted'] is False
            and manifest['external_team_released'] is False, 'artifact manifest acceptance flags changed')
    files = set(ctx.files()) - {'manifests/artifact-manifest.json'}
    listed = {a['path']: a for a in manifest['artifacts']}
    require(len(listed) == len(manifest['artifacts']) == manifest['artifact_count'] == len(files),
            'artifact manifest path set differs from the package files')
    require(set(listed) == files, 'artifact manifest path set differs from the package files')
    total = 0
    for rel, artifact in listed.items():
        data = (ctx.root / rel).read_bytes()
        require(len(data) == artifact['bytes'] and sha256_bytes(data) == artifact['sha256']
                and git_blob(data) == artifact['git_blob'], f'artifact manifest hash mismatch: {rel}')
        total += len(data)
    require(total == manifest['total_bytes_excluding_manifest'], 'artifact manifest total bytes mismatch')
    return {'artifact_count': len(files), 'total_bytes_excluding_manifest': total}


def check_transfer_inventory(ctx):
    require((ctx.root / TRANSFER_INVENTORY).is_file(), f'transfer inventory is missing: {TRANSFER_INVENTORY}')
    inventory = ctx.read(TRANSFER_INVENTORY)
    require(inventory['checkpoint'] == CHECKPOINT and inventory['base'] == ENTRY,
            'transfer inventory checkpoint or base is stale')
    require(set(inventory['excluded']) == set(INVENTORY_EXCLUDED), 'transfer inventory exclusions changed')
    baseline = ctx.baseline()
    expected = {}
    for rel in sorted((set(baseline) | set(ctx.files())) - set(INVENTORY_EXCLUDED)):
        path = ctx.root / rel
        if path.is_file() and rel not in baseline:
            expected[rel] = ('added', path.read_bytes())
        elif rel in baseline and not path.is_file():
            expected[rel] = ('deleted', ctx.blobs([baseline[rel]])[baseline[rel]])
        elif path.is_file():
            data = path.read_bytes()
            if git_blob(data) != baseline[rel]:
                expected[rel] = ('modified', data)
    entries = {e['path']: e for e in inventory['entries']}
    require(len(entries) == len(inventory['entries']) == inventory['file_count'],
            'transfer inventory has duplicate or missing entries')
    require(set(entries) == set(expected), 'transfer inventory entries differ from the entry-to-package delta')
    for rel, entry in entries.items():
        operation, data = expected[rel]
        require(entry['operation'] == operation and entry['bytes'] == len(data)
                and entry['sha256'] == sha256_bytes(data) and entry['git_blob'] == git_blob(data),
                f'transfer inventory hash mismatch: {rel}')
    counts = Counter(operation for operation, _ in expected.values())
    expected_counts = {name: counts.get(name, 0) for name in ('added', 'modified', 'deleted')}
    require(inventory['counts'] == expected_counts, 'transfer inventory counts are inconsistent')
    return {'entries': len(entries), **expected_counts}


def check_entry_integrity(ctx):
    record = ctx.read('evidence/cp02b-r1b/entry-integrity-record.json')
    require(record['checkpoint'] == CHECKPOINT, 'entry record checkpoint changed')
    require(record['expected_entry'] == ENTRY == git_rev(ENTRY)
            and record['expected_entry_tree'] == ENTRY_TREE == git_rev(f'{ENTRY}^{{tree}}')
            and record['expected_entry_parent'] == ENTRY_PARENT == git_rev(f'{ENTRY}^'), 'entry identity changed')
    require(record['expected_base'] == BASE and record['expected_base_tree'] == BASE_TREE == git_rev(f'{BASE}^{{tree}}')
            and record['expected_base_parent'] == BASE_PARENT == git_rev(f'{BASE}^'), 'base identity changed')
    require(record['base_is_ancestor_of_entry'] is True and git_is_ancestor(BASE, ENTRY),
            'base is not an ancestor of the entry')
    require(record['remote_designated_ref'] == ENTRY, 'designated remote ref does not point at the entry')
    start = record['entry_integrity_at_start']
    require(start['total_package_files'] == 120 and start['artifact_manifest_entries'] == 119
            and start['artifact_manifest_verified'] == 119 and not start['artifact_manifest_failures']
            and start['all_manifest_entries_matched_entry_byte_for_byte'] is True,
            'entry manifest verification is not 119 of 119')
    require(start['base_to_entry_out_of_scope_paths'] == 0, 'entry commit changed a path outside the owned root')
    require(start['r1a_transfer_inventory_entries'] == start['r1a_transfer_inventory_verified'] == 16
            and not start['r1a_transfer_inventory_failures'],
            'R1A transfer inventory was not verified at the entry')
    clean = start['working_tree_clean_at_start']
    require(isinstance(clean, bool), 'working tree flag is not a boolean')
    if not clean:
        require('working_tree_clean_at_start=false' in ctx.text(QUALIFICATION_DOC),
                'entry record reports a working tree that was not clean at start and the qualification document '
                'does not disclose it')
    subjects = record['immutable_subjects']
    require(subjects['openapi_preserved'] is True and subjects['openapi_sha256'] == OPENAPI_SHA
            and subjects['openapi_component_schema_count'] == 22,
            'entry record does not preserve the OpenAPI hash')
    require(subjects['observed_fixtures_unchanged_since_cp01_r4'] is True
            and subjects['observed_fixture_count'] == 9 and len(subjects['observed_fixture_sha256']) == 9,
            'entry record does not preserve the observed fixtures')
    baseline = ctx.baseline()
    require(len(baseline) == start['total_package_files'] == 120,
            'entry tree file count differs from the entry record')
    contents = ctx.blobs(sorted(set(baseline.values())))
    unchanged = changed = absent = 0
    for rel, sha in sorted(baseline.items()):
        require(git_blob(contents[sha]) == sha, f'entry blob does not hash to its tree entry: {rel}')
        path = ctx.root / rel
        if not path.is_file():
            absent += 1
        elif git_blob(path.read_bytes()) == sha:
            unchanged += 1
        else:
            changed += 1
    verified = 0
    for historical in record['historical_inventories']:
        document = ctx.read(historical['inventory'])
        key = 'files' if 'files' in document else 'entries'
        path_key = 'relative_path' if key == 'files' else 'path'
        listed = document[key]
        require(len(listed) == historical['entries'] and historical['verified'] == historical['entries']
                and not historical['failures'], f'historical inventory not verified: {historical["inventory"]}')
        blobs = ctx.blobs([entry['git_blob'] for entry in listed])
        for entry in listed:
            data = blobs[entry['git_blob']]
            require(len(data) == entry['bytes'] and sha256_bytes(data) == entry['sha256'],
                    f'historical inventory entry does not match its git blob: {historical["inventory"]} '
                    f'{entry[path_key]}')
            verified += 1
    require(not record['reviewed_source_blob_sha1_missing']
            and len(record['reviewed_source_blob_sha1']) == 28, 'reviewed source blob set changed')
    require(record['scope'] == {'backend_source_modified': False, 'runtime_probe_executed': False,
                                'production_exposure_approved': False}, 'entry record scope changed')
    return {'entry_files': len(baseline), 'unchanged': unchanged, 'modified': changed, 'absent': absent,
            'historical_inventory_entries_reverified': verified,
            'historical_inventories': len(record['historical_inventories']),
            'reviewed_source_files': len(record['reviewed_source_blob_sha1']),
            'working_tree_clean_at_start': clean}


CHECKS = (
    ('schema_package', check_schema_package),
    ('contract_index', check_contract_index),
    ('safety_boundaries', check_safety_boundaries),
    ('segregation', check_segregation),
    ('fixtures', check_fixtures),
    ('field_ownership', check_field_ownership),
    ('unresolved_resolution', check_unresolved_resolution),
    ('matrix_metadata', check_matrix_metadata),
    ('r1a_invariants', check_r1a_invariants),
    ('current_immutability', check_current_immutability),
    ('docs_sync', check_docs_sync),
    ('artifact_manifest', check_artifact_manifest),
    ('transfer_inventory', check_transfer_inventory),
    ('entry_integrity', check_entry_integrity),
)


def validate(root=ROOT):
    """Run every verification item independently and return the measured results."""
    ctx = Context(root)
    items = {}
    for name, check in CHECKS:
        try:
            items[name] = {'ok': True, 'error': None, 'measured': check(ctx)}
        except FieldError as exc:
            items[name] = {'ok': False, 'error': str(exc), 'measured': None}
        except Exception as exc:  # noqa: BLE001
            items[name] = {'ok': False, 'error': f'{type(exc).__name__}: {exc}', 'measured': None}
    return {'ok': all(item['ok'] for item in items.values()), 'checkpoint': CHECKPOINT, 'entry': ENTRY,
            'root': str(ctx.root), 'verification_items': len(CHECKS), 'items': items}


if __name__ == '__main__':
    import sys
    result = validate()
    try:
        from importlib.metadata import version
        result['jsonschema'] = version('jsonschema')
    except Exception:  # noqa: BLE001
        result['jsonschema'] = 'unknown'
    print(json.dumps(result, ensure_ascii=False, indent=2))
    sys.exit(0 if result['ok'] else 1)
