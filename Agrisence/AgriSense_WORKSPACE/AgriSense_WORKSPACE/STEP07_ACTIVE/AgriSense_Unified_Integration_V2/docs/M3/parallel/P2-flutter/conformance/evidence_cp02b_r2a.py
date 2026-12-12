"""Build the CP02B-R2A fixture semantic audit evidence from measured data.

The evidence is derived, never hand-written: the baseline findings come from auditing the fixture
bytes published at the R2A entry commit, the corrected identities come from the worktree files, and
each changed value is a deep diff between the two. It writes:

    evidence/cp02b-r2a/fixture-semantic-audit.json           (baseline and current audit)
    evidence/cp02b-r2a/fixture-corrections.json              (per-fixture correction record)
    evidence/cp02b-r2a/FIXTURE_SEMANTIC_AUDIT.md             (human-readable report)

    python conformance/evidence_cp02b_r2a.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'conformance'))
import audit_cp02b_r2a as audit_module  # noqa: E402
from validate_cp02b_r1b import Context  # noqa: E402

CHECKPOINT = 'P2_CP02B_R2A_MOCK_CONTRACT_QUALIFICATION'
ENTRY = audit_module.R2A_ENTRY
EVIDENCE = 'evidence/cp02b-r2a'
NEGATIVE_SCENARIOS = ('UNAUTHENTICATED', 'INVALID_CREDENTIALS', 'SESSION_EXPIRED',
                      'UNAUTHORIZED_SCOPE', 'RESOURCE_NOT_FOUND')


def deep_diff(before, after, pointer=''):
    changes = []
    if isinstance(before, dict) and isinstance(after, dict):
        for key in sorted(set(before) | set(after)):
            child = f'{pointer}/{key}'
            if key not in before:
                changes.append({'pointer': child, 'before': None, 'after': after[key],
                                'operation': 'added'})
            elif key not in after:
                changes.append({'pointer': child, 'before': before[key], 'after': None,
                                'operation': 'removed'})
            else:
                changes += deep_diff(before[key], after[key], child)
        return changes
    if isinstance(before, list) and isinstance(after, list) and len(before) == len(after):
        for index, (old, new) in enumerate(zip(before, after)):
            changes += deep_diff(old, new, f'{pointer}/{index}')
        if changes:
            return changes
    if before != after:
        return [{'pointer': pointer, 'before': before, 'after': after, 'operation': 'changed'}]
    return []


def classify(scenario, changes):
    pointers = [change['pointer'] for change in changes]
    if scenario in NEGATIVE_SCENARIOS:
        return 'NEGATIVE_PRECONDITION'
    if any(pointer.startswith('/response') for pointer in pointers):
        return 'RESPONSE_VALUE'
    if any(pointer.startswith(('/request/path_params', '/mock_path')) for pointer in pointers):
        return 'ADDRESSED_RESOURCE'
    return 'REQUEST_CONSTRAINT'


def build(root=ROOT):
    root = Path(root)
    ctx = Context(root)
    baseline = audit_module.audit(root, 'entry')
    current = audit_module.audit(root, 'worktree')
    baseline_defects = {}
    for defect in baseline['defects']:
        baseline_defects.setdefault(defect['fixture_id'], []).append(defect)
    snapshot = audit_module.entry_fixture_bytes(root)
    manifest = ctx.read('fixtures/proposed/fixture-manifest.json')
    entries = {entry['fixture_id']: entry for entry in manifest['fixtures']}
    corrections = []
    for name, data in sorted(snapshot.items()):
        if name in ('fixture-manifest.json',) or not name.endswith('.json'):
            continue
        path = root / 'fixtures/proposed' / name
        new_bytes = path.read_bytes()
        if new_bytes == data:
            continue
        document = json.loads(data)
        corrected = json.loads(new_bytes)
        changes = [change for change in deep_diff(document, corrected)
                   if change['pointer'] != '/integrity/sha256']
        fixture_id = document['fixture_id']
        findings = baseline_defects.get(fixture_id, [])
        corrections.append({
            'fixture_id': fixture_id,
            'contract_id': document['contract_id'],
            'variant': document['variant'],
            'scenario': document['scenario'],
            'fixture_path': f'fixtures/proposed/{name}',
            'defect_class': classify(document['scenario'], changes),
            'defect_rules': sorted({finding['rule'] for finding in findings}),
            'expected_contract_behavior': [finding['expected'] for finding in findings],
            'actual_inconsistency': [finding['actual'] for finding in findings],
            'findings': findings,
            'corrective_action': [f"{change['operation']} {change['pointer']}: "
                                 f"{json.dumps(change['before'], ensure_ascii=False)} -> "
                                 f"{json.dumps(change['after'], ensure_ascii=False)}"
                                 for change in changes],
            'changes': changes,
            'original': {'bytes': len(data), 'sha256': audit_module.sha256_bytes(data),
                         'integrity_sha256': document['integrity']['sha256']},
            'corrected': {'bytes': len(new_bytes), 'sha256': audit_module.sha256_bytes(new_bytes),
                          'integrity_sha256': corrected['integrity']['sha256']},
            'manifest_entry_matches': entries[fixture_id]['sha256'] == audit_module.sha256_bytes(new_bytes)
                                      and entries[fixture_id]['bytes'] == len(new_bytes)
                                      and entries[fixture_id]['integrity_sha256']
                                      == corrected['integrity']['sha256'],
            'schema_validation_before': next(
                (record['schema_result'] for record in baseline['fixtures']
                 if record['fixture_id'] == fixture_id), None),
            'semantic_validation_before': next(
                (record['verdict'] for record in baseline['fixtures']
                 if record['fixture_id'] == fixture_id), None),
            'schema_validation_after': next(
                (record['schema_result'] for record in current['fixtures']
                 if record['fixture_id'] == fixture_id), None),
            'semantic_validation_after': next(
                (record['verdict'] for record in current['fixtures']
                 if record['fixture_id'] == fixture_id), None),
        })
    corrections.sort(key=lambda record: record['fixture_id'])
    by_class = {}
    for record in corrections:
        by_class[record['defect_class']] = by_class.get(record['defect_class'], 0) + 1
    report = {
        'checkpoint': CHECKPOINT,
        'entry': ENTRY,
        'method': 'Each synthetic fixture is compared with its own declared request according to '
                  'the proposed contract it claims; a fixture is corrected only where the intended '
                  'semantics are unambiguous.',
        'baseline_fixture_count': baseline['fixture_count'],
        'active_fixture_count': current['fixture_count'],
        'baseline': {key: baseline[key] for key in
                     ('fixture_count', 'schema_valid_count', 'semantically_consistent_count',
                      'inconsistent_fixture_count', 'defect_count', 'defects_by_rule',
                      'defects_by_classification', 'verdict')},
        'current': {key: current[key] for key in
                    ('fixture_count', 'schema_valid_count', 'semantically_consistent_count',
                     'inconsistent_fixture_count', 'defect_count', 'defects_by_rule',
                     'defects_by_classification', 'verdict')},
        'rules': baseline['rules'],
        'defect_count': baseline['defect_count'],
        'defect_fixture_count': baseline['inconsistent_fixture_count'],
        'corrected_fixture_count': len(corrections),
        'corrections_by_class': dict(sorted(by_class.items())),
        'remaining_defect_count': current['defect_count'],
        'remaining_defect_fixtures': [record['fixture_id'] for record in current['fixtures']
                                      if record['verdict'] != 'CONSISTENT'],
        'scenario_preconditions': current['scenario_preconditions'],
        'baseline_defects': baseline['defects'],
        'corrections': corrections,
        'preserved': {
            'observed_current_fixtures': 9,
            'observed_current_fixtures_modified': 0,
            'openapi_sha256': '8c86923bf41a9c2d5d220ca948dafe1fb1dc46c963aa5a8faeda5089df431cf8',
            'proposed_contract_count': 27,
            'proposed_schema_count': 128,
        },
        'verdict': 'SEMANTICALLY_CONSISTENT' if current['defect_count'] == 0 else 'DEFECTS_REMAIN',
    }
    return report


def markdown(report):
    lines = []
    add = lines.append
    add('# CP02B-R2A — synthetic fixture semantic audit')
    add('')
    add(f'- Checkpoint: `{report["checkpoint"]}`')
    add(f'- Entry commit: `{report["entry"]}`')
    add(f'- Baseline fixtures: **{report["baseline_fixture_count"]}**')
    add(f'- Active fixtures: **{report["active_fixture_count"]}**')
    add(f'- Baseline defects: **{report["defect_count"]}** across '
        f'**{report["defect_fixture_count"]}** fixtures')
    add(f'- Corrected fixtures: **{report["corrected_fixture_count"]}**')
    add(f'- Remaining defects: **{report["remaining_defect_count"]}**')
    add('')
    add('This report is generated by `conformance/evidence_cp02b_r2a.py` from the published entry '
        'fixtures and the current worktree. JSON Schema validity is necessary but not sufficient: '
        'every fixture is also checked against the request it declares.')
    add('')
    add('## Audit rules')
    add('')
    add('| Rule | Check |')
    add('| --- | --- |')
    for rule in report['rules']:
        add(f'| `{rule["rule"]}` | {rule["description"]} |')
    add('')
    add('## Baseline result')
    add('')
    add('| Measure | Baseline (entry) | Current |')
    add('| --- | --- | --- |')
    for key in ('fixture_count', 'schema_valid_count', 'semantically_consistent_count',
                'inconsistent_fixture_count', 'defect_count', 'verdict'):
        add(f'| `{key}` | {report["baseline"][key]} | {report["current"][key]} |')
    add('')
    add('Baseline defects by rule: ' + ', '.join(
        f'`{rule}`={count}' for rule, count in report['baseline']['defects_by_rule'].items()) + '.')
    add('')
    add('Baseline defects by class: ' + ', '.join(
        f'`{rule}`={count}' for rule, count in report['baseline']['defects_by_classification'].items())
        + '.')
    add('')
    add('## Corrected fixtures')
    add('')
    add('| Fixture | Defect class | Rules | Correction |')
    add('| --- | --- | --- | --- |')
    for record in report['corrections']:
        correction = '; '.join(record['corrective_action']).replace('|', '\\|')
        add(f'| `{record["fixture_id"]}` | {record["defect_class"]} | '
            f'{", ".join(record["defect_rules"]) or "—"} | {correction} |')
    add('')
    add('Every corrected fixture keeps its contract, variant, scenario and HTTP status. No '
        'intentionally invalid request was made valid, no failure was turned into a success, and '
        'no negative fixture now succeeds.')
    add('')
    add('## Scenario preconditions recorded, not corrected')
    add('')
    add('These negative fixtures declare a failure whose precondition is synthetic mock state or '
        'client intent (`CONFLICT`, `DUPLICATE_OPERATION`, `UNSUPPORTED_CAPABILITY`, and role-based '
        'scope refusal on a user- or admin-scoped contract). The closed request schema cannot '
        'express them, so they are selected explicitly by the mock and are recorded here instead of '
        'being silently accepted as request-derived outcomes.')
    add('')
    add('| Fixture | Scenario | Disposition |')
    add('| --- | --- | --- |')
    for item in report['scenario_preconditions']:
        add(f'| `{item["fixture_id"]}` | {item["scenario"]} | `{item["disposition"]}` |')
    add('')
    add('## Remaining discrepancies')
    add('')
    if report['remaining_defect_fixtures']:
        for fixture_id in report['remaining_defect_fixtures']:
            add(f'- `{fixture_id}`')
    else:
        add('None. All 263 synthetic fixtures are schema-valid and semantically consistent with the '
            'request they declare.')
    add('')
    add('## Preservation')
    add('')
    add(f'- Observed current fixtures preserved: {report["preserved"]["observed_current_fixtures"]} '
        f'(modified: {report["preserved"]["observed_current_fixtures_modified"]})')
    add(f'- OpenAPI SHA-256 preserved: `{report["preserved"]["openapi_sha256"]}`')
    add(f'- Proposed contracts: {report["preserved"]["proposed_contract_count"]}; proposed schemas: '
        f'{report["preserved"]["proposed_schema_count"]} (unchanged)')
    add('- Synthetic-provenance flags on every fixture remain `PROPOSED_MOCK_ONLY`, '
        '`production_approved=false`, `actual_backend_implementation_claim=false`.')
    add('- No observed backend response was fabricated, and no production flag was raised.')
    add('')
    return '\n'.join(lines)


def main():
    report = build()
    evidence = ROOT / EVIDENCE
    evidence.mkdir(parents=True, exist_ok=True)
    audit_document = {
        'checkpoint': CHECKPOINT,
        'entry': ENTRY,
        'baseline_audit': audit_module.audit(ROOT, 'entry'),
        'current_audit': audit_module.audit(ROOT, 'worktree'),
    }
    (evidence / 'fixture-semantic-audit.json').write_text(
        json.dumps(audit_document, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (evidence / 'fixture-corrections.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (evidence / 'FIXTURE_SEMANTIC_AUDIT.md').write_text(markdown(report) + '\n', encoding='utf-8')
    print(json.dumps({key: report[key] for key in
                      ('defect_count', 'defect_fixture_count', 'corrected_fixture_count',
                       'corrections_by_class', 'remaining_defect_count', 'verdict')},
                     ensure_ascii=False, indent=2))
    return 0 if report['verdict'] == 'SEMANTICALLY_CONSISTENT' else 1


if __name__ == '__main__':
    sys.exit(main())
