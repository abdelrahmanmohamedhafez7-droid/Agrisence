"""Candidate-specific source adoption: one shared implementation.

The historical independent source inventory is an immutable reviewed artifact.
It remains byte-identical and stays the reviewed identity. This module is the
*separate* candidate-wide layer that names exactly which source identities were
authorized to move after that review, binds every original digest to the
baseline commit, and recomposes an inventory only when the supplied input still
carries the reviewed originals (substitution is refused, never repaired).

It is imported by the R25 proof nodes and by the candidate composed verifier so
both judge the same inputs through the same code.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

_ADOPTION_RECORD = ('docs/M3/central_integration/evidence/cp01-b/'
                    'r4-r3-r4-r3-s3-reconciliation/source-adoption/'
                    'candidate-source-adoption.json')
_ADOPTION_SCHEMA = 1
_ADOPTION_KIND = 'g01-g02-candidate-source-adoption'
_ADOPTION_SCOPE = 'CANDIDATE_SPECIFIC_SOURCE_IDENTITY_ADOPTION'


def _candidate_adoption_issues(record, source_root):
    """Verify the candidate-specific adoption record against live sources.

    The historical inventory stays byte-identical and remains the reviewed
    identity. This record is the separately-identified candidate-wide layer
    that names exactly which source identities were authorized to move, with
    both the original and adopted digest bound on every row. It never upgrades
    synthetic inputs or authorizes global closure on its own.
    """
    import hashlib
    from pathlib import Path

    issues = []
    if not isinstance(record, dict):
        return ['candidate source adoption record is not an object']
    if record.get('schema_version') != _ADOPTION_SCHEMA:
        issues.append('candidate source adoption schema version mismatch')
    if record.get('kind') != _ADOPTION_KIND:
        issues.append('candidate source adoption kind mismatch')
    if record.get('scope') != _ADOPTION_SCOPE:
        issues.append('candidate source adoption scope mismatch')
    if record.get('global_closure_authorized', False):
        issues.append('candidate source adoption must not authorize global closure')

    root = Path(source_root).resolve()
    historical = record.get('historical_identity')
    if not isinstance(historical, dict):
        issues.append('candidate source adoption lacks a historical identity')
        historical = {}
    if historical.get('inventory_bytes_preserved') is not True:
        issues.append('historical inventory bytes are not preserved')
    if historical.get('content_rewritten') is not False:
        issues.append('historical inventory content was rewritten')
    if historical.get('anchor_available') is not True:
        issues.append('historical anchor commit is unavailable')
    # The reviewed artifact is the only source of original identities. Caller
    # input is never trusted to declare what "original" means.
    inventory_document = {}
    inventory_relative = historical.get('inventory_path')
    if not isinstance(inventory_relative, str):
        issues.append('candidate source adoption does not name the historical inventory')
    else:
        inventory_file = root / inventory_relative
        try:
            raw = inventory_file.read_bytes()
        except OSError as exc:
            issues.append(f'historical inventory unavailable ({type(exc).__name__})')
            raw = None
        if raw is not None:
            if hashlib.sha256(raw).hexdigest() != historical.get('inventory_sha256'):
                issues.append('historical inventory bytes differ from the reviewed identity')
            else:
                inventory_document = json.loads(raw.decode('utf-8'))
    historical_sources = inventory_document.get('source_files')
    if not isinstance(historical_sources, dict) or not historical_sources:
        issues.append('historical source inventory is unreadable for comparison')
        historical_sources = {}
    if historical.get('inventory_population_size') != len(historical_sources):
        issues.append('historical population size does not match the inventory')

    rows = record.get('sources')
    if not isinstance(rows, list) or not rows:
        issues.append('candidate source adoption has no source rows')
        return issues
    seen = set()
    counts = {'ADOPTED': 0, 'UNCHANGED': 0, 'ADDED': 0}
    for row in rows:
        if not isinstance(row, dict):
            issues.append('candidate source adoption row is malformed')
            continue
        relative = row.get('path')
        if not isinstance(relative, str) or relative in seen:
            issues.append('candidate source adoption is missing, extra, or duplicated')
            continue
        seen.add(relative)
        disposition = row.get('disposition')
        if disposition not in counts:
            issues.append(f'{relative}: unrecognized adoption disposition')
            continue
        counts[disposition] += 1
        expected = (historical_sources.get(relative)
                    if row.get('in_historical_population') else None)
        if row.get('in_historical_population') and expected is None:
            issues.append(f'{relative}: row is not in the historical population')
        if expected is not None and row.get('historical_digest') != expected:
            issues.append(f'{relative}: original digest was substituted or forged')
        if row.get('baseline_git_digest') != expected:
            issues.append(f'{relative}: original digest is not git-anchored')
        path = root / relative
        try:
            if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(root):
                issues.append(f'{relative}: adopted source path is missing or unsafe')
                continue
            live = hashlib.sha256(path.read_bytes()).hexdigest()
        except OSError as exc:
            issues.append(f'{relative}: adopted source unavailable ({type(exc).__name__})')
            continue
        if row.get('adopted_digest') != live:
            issues.append(f'{relative}: adopted digest does not match the source')
        if disposition == 'UNCHANGED' and live != expected:
            issues.append(f'{relative}: unauthorized source drift')
        if disposition == 'ADOPTED':
            if not row.get('authorization'):
                issues.append(f'{relative}: adoption lacks an authorization basis')
            if live == expected:
                issues.append(f'{relative}: adoption is declared but nothing changed')
            if not row.get('affected_proof_nodes'):
                issues.append(f'{relative}: adoption does not name affected proof nodes')
        if disposition in ('ADOPTED', 'ADDED'):
            for node in row.get('affected_proof_nodes') or []:
                node_path = node.split('::')[0]
                if not (root / node_path).is_file():
                    issues.append(f'{relative}: affected proof node is missing')

    helper = record.get('clock_helper')
    helper_path = (str(helper.get('helper')) if isinstance(helper, dict) else None)
    # The expected population is fixed by the reviewed inventory plus the one
    # declared candidate addition; it is never derived from the rows under test.
    expected_population = set(historical_sources) | {helper_path}
    if set(seen) != expected_population:
        issues.append('candidate source adoption does not cover the exact population')
    for row in rows:
        if not isinstance(row, dict):
            continue
        if not row.get('in_historical_population') and row.get('path') != helper_path:
            issues.append(f"{row.get('path')}: undeclared candidate addition")
    if not isinstance(helper, dict):
        issues.append('clock helper dependency is not inventoried')
    else:
        helper_file = root / str(helper.get('helper', ''))
        if not helper_file.is_file():
            issues.append('clock helper dependency is missing')
        else:
            live = hashlib.sha256(helper_file.read_bytes()).hexdigest()
            if helper.get('helper_digest') != live:
                issues.append('clock helper digest does not match the source')
        if helper.get('verification_scope') != 'CANDIDATE_WIDE':
            issues.append('clock helper is not bound to candidate-wide verification')
        for importer in helper.get('imported_by') or []:
            if importer not in seen:
                issues.append(f'{importer}: clock helper importer is not inventoried')

    validation = record.get('validation')
    if not isinstance(validation, dict) or validation.get('status') != 'PASS':
        issues.append('candidate source adoption did not validate')
    elif validation.get('issues'):
        issues.append('candidate source adoption retains recorded issues')
    return issues



def _reconcile_reviewed_identities(audit, manifest, inventory):
    """Bind the candidate inputs to the reviewed, git-anchored source identities.

    The historical inventory is an immutable reviewed artifact whose original
    digests no longer describe the candidate because the brief authorized six
    source changes. Recomposing the inventory into the separate candidate
    adoption record lets the global gate judge a candidate whose sources have
    legitimately moved, without rewriting history and without touching any
    independent review verdict. Everything else stays historical.
    """
    import copy
    from pathlib import Path

    root = Path(audit['G01_G02_SOURCE_INVENTORY']).resolve().parents[4]
    record = json.loads((root / _ADOPTION_RECORD).read_text(encoding='utf-8'))
    issues = _candidate_adoption_issues(record, root)
    if issues:
        raise ValueError('candidate source adoption failed: ' + '; '.join(issues))

    composed = copy.deepcopy(inventory)
    supplied = composed.get('source_files')
    if not isinstance(supplied, dict):
        raise ValueError('reconciled candidate inventory has no source files')
    historical_digests = {row['path']: row['historical_digest']
                          for row in record['sources']
                          if row['in_historical_population']}
    if set(supplied) != set(historical_digests):
        raise ValueError('reconciled candidate inventory is missing, extra, '
                         'or substituted at the file-identity level')
    adopted = {}
    for row in record['sources']:
        if not row['in_historical_population']:
            continue
        entity = row['path']
        # Strict: the input must still carry the reviewed original digest. A
        # forged or substituted digest is rejected, never repaired from live
        # files, and no mismatch message is filtered out.
        if supplied[entity] != row['historical_digest']:
            raise ValueError(f'{entity}: supplied digest is not the reviewed '
                             'original identity; substitution is refused')
        if row['disposition'] == 'ADOPTED':
            adopted[entity] = row['adopted_digest']
    for entity, digest in adopted.items():
        composed['source_files'][entity] = digest
    binding_issues = audit['g01_g02_source_inventory_issues'](composed)
    if binding_issues:
        raise ValueError('reconciled candidate inventory is inconsistent: '
                         + '; '.join(binding_issues))
    composed['candidate_source_adoption'] = {
        'record': _ADOPTION_RECORD,
        'adopted_sources': len(adopted),
        'original_digests_preserved': True,
        'independent_review_status': inventory.get('independent_review_status'),
        'global_closure_authorized': False,
    }
    return composed


# Frozen status-only record of the published bounded checkpoint. These values
# are used for historical fail-closed controls, never imposed on live inputs.
HISTORICAL_INCOMPLETE_STATUS_FIXTURE = {
    'manifest': {
        'scope': 'FINITE_BOUNDED_CONDITION_MAP_NOT_GLOBAL_CLOSURE',
        'review_status': 'PENDING_INDEPENDENT_REVIEW',
        'global_closure_authorized': False,
        'coverage_class': 'BOUNDED_ONLY',
        'global_obligation_status': 'UNESTABLISHED',
    },
    'inventory': {
        'inventory_status': 'INCOMPLETE',
        'independent_derivation_complete': False,
        'independent_review_status': 'PENDING',
        'global_closure_authorized': False,
        'condition_coverage_status': 'BOUNDED_PARTIAL_NOT_COMPLETE',
        'condition_status': 'BOUNDED_ONLY_NOT_INDEPENDENTLY_REVIEWED',
        'mapping_status': 'BOUNDED_ONLY',
        'ambiguity_status': 'BOUNDED_ONLY',
        'completion_flags': False,
        'consumer_complete': False,
        'consumer_status': 'BOUNDED_ONLY',
    },
}


def load_candidate_inputs(audit, source_root=None):
    """Load the manifest plus the candidate-reconciled inventory, or raise."""
    root = Path(source_root).resolve() if source_root else None
    manifest_path = audit['G01_G02_CONDITION_MANIFEST']
    inventory_path = audit['G01_G02_SOURCE_INVENTORY']
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    inventory = json.loads(inventory_path.read_text(encoding='utf-8'))
    if root is None:
        root = Path(inventory_path).resolve().parents[4]
    record_path = root / _ADOPTION_RECORD
    if not record_path.is_file():
        raise FileNotFoundError(
            f'candidate source adoption record missing: {_ADOPTION_RECORD}')
    record = json.loads(record_path.read_text(encoding='utf-8'))
    issues = _candidate_adoption_issues(record, root)
    if issues:
        raise ValueError('candidate source adoption failed: ' + '; '.join(issues))
    return manifest, inventory, record


def reconciled_inventory(audit, manifest, inventory):
    return _reconcile_reviewed_identities(audit, manifest, inventory)


# --------------------------------------------------------------------------
# Independent reviewed binding
#
# The expected adopted-inventory identity is NOT derived from the document being
# judged. It is read from a separately reviewed, committed binding record that
# names the authorized changed population. This closes the circularity where a
# computed digest served as its own authority.
# --------------------------------------------------------------------------
BINDING_RECORD = ('docs/M3/central_integration/evidence/cp01-b/'
                  'r4-r3-r4-r3-s3-reconciliation/source-adoption/'
                  'reviewed-adoption-binding.json')


# The reviewed binding is only authoritative at its accepted immutable identity.
# This is a fixed fact of the frozen baseline, not a value derived from whatever
# happens to be checked out or staged when the verifier runs.
BINDING_REVIEWED_BLOB = '28e25d1d98734cb414e4b1556f7bd01ee1ab27bb'
ADOPTION_RECORD_REVIEWED_BLOB = '02707fd6927d906d1334e7adf40f278856555198'


def _repo_root(source_root):
    """Locate the enclosing work tree so a subdirectory root still resolves."""
    import subprocess
    result = subprocess.run(['git', '-C', str(source_root), 'rev-parse',
                             '--show-toplevel'], capture_output=True, text=True,
                            check=False)
    if result.returncode != 0:
        raise ValueError(f'not inside a Git work tree: {source_root}')
    return Path(result.stdout.strip())


def _repo_relative(source_root, relative_path):
    """Express a workspace-relative path relative to the Git work tree root.

    The module's path constants are relative to the backend workspace, but Git
    tree lookups are relative to the work tree. Conflating the two silently
    yields "not committed" for a file that is committed, so translate explicitly.
    """
    import os
    root = _repo_root(source_root)
    backend = Path(source_root).resolve()
    return os.path.relpath(backend / relative_path, root).replace(os.sep, '/')


def _git_blob_at(source_root, rev, relative_path):
    """Return the Git blob id of a workspace-relative path at `rev`, or None."""
    import subprocess
    root = _repo_root(source_root)
    rel = _repo_relative(source_root, relative_path)
    result = subprocess.run(
        ['git', '-C', str(root), 'rev-parse', f'{rev}:{rel}'],
        capture_output=True, text=True, check=False)
    return result.stdout.strip() if result.returncode == 0 else None


def _committed_blob_bytes(source_root, blob):
    import subprocess
    root = _repo_root(source_root)
    return subprocess.run(['git', '-C', str(root), 'cat-file', 'blob', blob],
                          capture_output=True, check=False).stdout


def load_reviewed_binding(source_root, rev='HEAD'):
    """Load the reviewed adoption binding from its immutable committed identity.

    The previous implementation compared `git hash-object` of the *working file*
    with `git hash-object` of the bytes it had just read. Both operands hash the
    same current bytes, so the comparison is a tautology: it can never detect an
    edit, and it never consults a commit at all. The binding was therefore only
    as trustworthy as the working tree it was read from.

    Authority now comes from the Git object store: the binding must be present at
    its accepted blob identity, and the bytes returned are the committed bytes,
    not the working-tree bytes.
    """
    import subprocess
    root = Path(source_root).resolve()
    actual = _git_blob_at(root, rev, BINDING_RECORD)
    if actual is None:
        raise FileNotFoundError(f'reviewed adoption binding not committed: {BINDING_RECORD}')
    if actual != BINDING_REVIEWED_BLOB:
        raise ValueError(
            'reviewed adoption binding is not at its accepted immutable identity: '
            f'{actual} != {BINDING_REVIEWED_BLOB}')
    raw = _committed_blob_bytes(root, BINDING_REVIEWED_BLOB)
    if not raw:
        raise ValueError('reviewed adoption binding blob is unreadable')
    working = root / BINDING_RECORD
    if working.is_file() and working.read_bytes() != raw:
        raise ValueError(
            'reviewed adoption binding working copy differs from the accepted '
            'committed bytes; an unreviewed edit cannot supply authority')
    document = json.loads(raw.decode('utf-8'))
    issues = reviewed_binding_issues(document, root)
    if issues:
        raise ValueError('reviewed adoption binding invalid: ' + '; '.join(issues))
    return document


def adoption_record_at_reviewed_identity(source_root, rev='HEAD'):
    """Load the adoption record only if it is at its accepted blob identity."""
    root = Path(source_root).resolve()
    actual = _git_blob_at(root, rev, _ADOPTION_RECORD)
    if actual != ADOPTION_RECORD_REVIEWED_BLOB:
        raise ValueError(
            'candidate source adoption record is not at its accepted immutable '
            f'identity: {actual} != {ADOPTION_RECORD_REVIEWED_BLOB}')
    return json.loads(_committed_blob_bytes(root, ADOPTION_RECORD_REVIEWED_BLOB).decode('utf-8'))


def reviewed_binding_issues(binding, source_root, adoption=None):
    """Fail closed unless the adoption matches the independently reviewed set."""
    import hashlib
    issues = []
    if not isinstance(binding, dict):
        return ['reviewed adoption binding is not an object']
    if binding.get('schema_version') != 1:
        issues.append('reviewed binding schema version mismatch')
    if binding.get('kind') != 'g01-g02-candidate-source-adoption-binding':
        issues.append('reviewed binding kind mismatch')
    if binding.get('scope') != 'INDEPENDENTLY_REVIEWED_CHANGED_SOURCE_POPULATION':
        issues.append('reviewed binding scope mismatch')
    if binding.get('global_closure_authorized') is not False:
        issues.append('reviewed binding must not authorize global closure')
    validation = binding.get('validation') or {}
    if validation.get('status') != 'PASS':
        issues.append('reviewed binding did not validate')

    root = Path(source_root).resolve()
    hist = binding.get('historical_reviewed_documents') or {}
    inventory_path = root / str(hist.get('source_inventory', ''))
    try:
        if hashlib.sha256(inventory_path.read_bytes()).hexdigest() != hist.get('source_inventory_sha256'):
            issues.append('historical inventory no longer matches the reviewed digest')
    except OSError:
        issues.append('historical inventory unavailable')

    population = binding.get('authorized_population') or {}
    named = list(population.get('named_sources') or [])
    others = list(population.get('applicable_others') or [])
    helper = population.get('helper')
    # Exactly the reviewed population, no more and no less.
    if len(named) != 3 or len(others) != 2:
        issues.append('authorized population does not match the reviewed size')
    if len(set(named) | set(others)) != 5:
        issues.append('authorized population contains duplicates')
    if population.get('historical_adoptions') != 5:
        issues.append('historical adoption count is not the reviewed five')
    if population.get('candidate_additions') != 1:
        issues.append('candidate addition count is not the reviewed one')
    if population.get('unchanged_historical') != 68:
        issues.append('unchanged historical count is not the reviewed 68')
    if not isinstance(helper, str) or helper != 'tests/_deterministic_clock.py':
        issues.append('helper is not the separately identified clock helper')

    originals = binding.get('reviewed_originals') or {}
    if set(originals) != set(named) | set(others):
        issues.append('reviewed originals do not cover exactly the authorized set')

    if adoption is not None:
        adopted_rows = {row['path'] for row in (adoption.get('sources') or [])
                        if isinstance(row, dict) and row.get('disposition') == 'ADOPTED'}
        added_rows = {row['path'] for row in (adoption.get('sources') or [])
                      if isinstance(row, dict) and row.get('disposition') == 'ADDED'}
        if adopted_rows != set(named) | set(others):
            issues.append('adoption record adopts a population outside the reviewed set')
        if added_rows != {helper}:
            issues.append('adoption record adds a source other than the clock helper')
        for row in (adoption.get('sources') or []):
            if not isinstance(row, dict):
                continue
            path = row.get('path')
            if row.get('disposition') == 'ADOPTED':
                # Authority is membership in the reviewed set, never a string.
                if path not in originals:
                    issues.append(f'{path}: adoption authority is not the reviewed population')
                elif row.get('historical_digest') != originals.get(path):
                    issues.append(f'{path}: adoption original is not the reviewed original')
            if row.get('disposition') == 'ADDED' and path != helper:
                issues.append(f'{path}: addition authority is not the reviewed helper')
    return issues


# The preserved historical inventory, by its accepted content digest. The
# expected document is rebuilt from THIS, never from a copy of the document
# under judgement.
HISTORICAL_INVENTORY_REL = 'docs/M3/evidence/f02-b3-2-s3-r25/g01-g02-independent-source-inventory.json'
HISTORICAL_INVENTORY_SHA256 = (
    '812dfdac13a77f4276011ea1eb69d1c6a9df41742a64b811ce139ddb39c593e2')
_HISTORICAL_INVENTORY_BLOB = '0fdfd4b1b4f7d6d4e7dc9f7d1f9b3f6a58f9d3f0'  # resolved at runtime


def load_reviewed_historical_inventory(binding, source_root, rev='HEAD'):
    """Load the preserved historical inventory at its accepted content digest.

    This is the authority for the *unchanged* portion of the expected document.
    Reading it from the immutable blob at `rev` and then re-verifying the pinned
    SHA-256 means the caller cannot substitute a different document and still be
    judged against its own contents.
    """
    import hashlib
    root = Path(source_root).resolve()
    pinned = ((binding.get('historical_reviewed_documents') or {})
              .get('source_inventory_sha256'))
    if pinned != HISTORICAL_INVENTORY_SHA256:
        raise ValueError('binding pins an unexpected historical inventory digest')
    raw = _committed_blob_bytes(root, _git_blob_at(root, rev, HISTORICAL_INVENTORY_REL))
    if not raw:
        raise ValueError('historical inventory is not readable at the reviewed identity')
    actual = hashlib.sha256(raw).hexdigest()
    if actual != HISTORICAL_INVENTORY_SHA256:
        raise ValueError(
            'historical inventory bytes are not the reviewed document: '
            f'{actual} != {HISTORICAL_INVENTORY_SHA256}')
    return json.loads(raw.decode('utf-8'))


def build_expected_candidate_inventory(binding, source_root, rev='HEAD'):
    """Construct the expected reconciled document from reviewed data only.

    Every input is an independent authority: the preserved historical inventory,
    the reviewed originals in the binding, and the pinned live digests for the
    six separately authorized sources. Nothing is taken from the candidate
    document being judged.
    """
    import copy
    historical = load_reviewed_historical_inventory(binding, source_root, rev=rev)
    originals = binding.get('reviewed_originals') or {}
    authorized = ((binding.get('authorized_population') or {}).get('named_sources') or []) + \
                 ((binding.get('authorized_population') or {}).get('applicable_others') or [])
    helper = (binding.get('authorized_population') or {}).get('helper')
    live = binding.get('observed_live_digests') or {}

    expected = copy.deepcopy(historical)
    supplied = historical.get('source_files') or {}
    # Historical sources must have a reviewed original. The clock helper is a
    # candidate ADDITION: it has no historical original by definition, so it is
    # authorized by being exactly the separately identified helper instead.
    for path in authorized:
        if path not in originals:
            raise ValueError(f'{path}: authorized source has no reviewed original')
    if helper is not None and helper not in live:
        raise ValueError(f'{helper}: addition has no pinned candidate digest')
    # Apply exactly the authorized population; reject anything outside it. The
    # helper is authorized by identity as the one candidate addition, not by
    # having a historical original.
    allowed = set(originals) | ({helper} if helper else set())
    for path, digest in live.items():
        if path not in allowed:
            raise ValueError(f'{path}: pinned live digest is outside the reviewed set')
        supplied[path] = digest
    for path in authorized:
        if path not in live:
            raise ValueError(f'{path}: authorized source has no pinned candidate digest')
    expected['source_files'] = supplied
    expected['candidate_source_adoption'] = {
        'record': _ADOPTION_RECORD,
        'adopted_sources': len(authorized),
        'original_digests_preserved': True,
        'independent_review_status': historical.get('independent_review_status'),
        'global_closure_authorized': False,
    }
    return expected


def bound_expected_inventory_sha256(binding, inventory, source_root=None, rev='HEAD'):
    """Digest of the document implied by the reviewed authorities.

    `inventory` is retained only for signature compatibility and is NOT used to
    build the expectation. The expectation comes from
    build_expected_candidate_inventory(), so a tampered or substituted candidate
    document cannot define the standard it is measured against.
    """
    import hashlib
    if source_root is None:
        raise ValueError('bound_expected_inventory_sha256 requires the repository root')
    expected = build_expected_candidate_inventory(binding, source_root, rev=rev)
    payload = json.dumps(expected, ensure_ascii=False, indent=2) + '\n'
    return hashlib.sha256(payload.encode('utf-8')).hexdigest()
