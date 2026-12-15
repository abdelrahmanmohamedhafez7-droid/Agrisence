#!/usr/bin/env python3
"""Fail-closed current P8 docs, source, artifact and qualification-matrix validator."""
from __future__ import annotations
import json,sys,hashlib,subprocess
from pathlib import Path
PROJECT=Path(__file__).resolve().parents[3]
REPO_ROOT=PROJECT.parents[4]
DOCS=PROJECT/'docs/M3/parallel/P8-release-preparation'
sys.path.insert(0,str(Path(__file__).resolve().parent))
from closeout_guard import (CloseoutValidationError,require_documents,validate_links,
    validate_source_identity,validate_requirement_ids,validate_dependency_rows,
    validate_future_states,validate_claim_sources)

def validate_candidate(project=PROJECT, repo_root=REPO_ROOT):
    project=Path(project);root=Path(repo_root);docs=project/'docs/M3/parallel/P8-release-preparation'
    require_documents(docs);validate_links(docs)
    matrix=json.loads((docs/'FINAL_QUALIFICATION_MATRIX.json').read_text())
    rows=matrix.get('requirements');ids={r.get('id') for r in rows}
    sets=matrix.get('required_requirement_sets',{})
    expected=set(sum((list(v) for key,v in sets.items() if key!='P8_T01_T11'),[]))
    missing=expected-ids
    if missing:raise CloseoutValidationError('qualification matrix is missing required ID(s): '+', '.join(sorted(missing)))
    validate_requirement_ids(rows,expected)
    validate_dependency_rows(rows);validate_future_states(rows)
    for row in rows:
        if not row.get('authority') or not row.get('evidence_paths') or not row.get('responsible_authority') or not row.get('future_execution_subject') or not row.get('pass_criteria') or not row.get('failure_criteria'):
            raise CloseoutValidationError('matrix row incomplete: '+str(row.get('id')))
        if row.get('current_acceptance_state') in {'PASS','ACCEPTED'} and row.get('execution_status')!='EXECUTED':
            raise CloseoutValidationError('unexecuted future requirement asserted PASS: '+str(row.get('id')))
    # The exact named sets must each be present, not hidden by union-only checks.
    for key,required in [('M5',[f'M5-0{i}' for i in range(1,6)]),('G01_G06',[f'G{i:02d}' for i in range(1,7)]),('J1_J6',[f'J{i}' for i in range(1,7)]),('MOD_01_12',[f'MOD-{i:02d}' for i in range(1,13)]),('P8_T01_T11',[f'P8-T{i:02d}' for i in range(1,12)])]:
        if sets.get(key)!=required:raise CloseoutValidationError('required ID set mismatch: '+key)
    inventory=json.loads((docs/'SOURCE_INVENTORY.json').read_text());test_nodes={r['node_id'] for r in inventory['test_inventory']}
    coverage=matrix.get('p8_control_coverage',[])
    if {r.get('id') for r in coverage}!={f'P8-T{i:02d}' for i in range(1,12)}:raise CloseoutValidationError('P8 T01-T11 coverage is incomplete or duplicated')
    for row in coverage:
        if not row.get('test_node_ids') or not row.get('evidence_paths') or any(n not in test_nodes for n in row['test_node_ids']):raise CloseoutValidationError('P8 control lacks actual test node/evidence: '+str(row.get('id')))
        for evidence in row['evidence_paths']:
            if not (docs/evidence).is_file():raise CloseoutValidationError('P8 control evidence missing: '+evidence)
    register=json.loads((docs/'ARCHITECTURE_SOURCE_REGISTER.json').read_text());baseline=register['baseline_commit']
    for source in register['sources']:
        validate_source_identity({**source,'commit':baseline},root)
    claims=json.loads((docs/'FINAL_CLAIM_TRACEABILITY.json').read_text());known={r['id'] for r in claims.get('source_records',[])}
    validate_claim_sources(claims.get('claims',[]),known)
    for source in claims.get('source_records',[]):
        validate_source_identity({**source,'commit':claims['source_register_baseline']},root)
    manifest=json.loads((docs/'HANDOFF_MANIFEST.json').read_text())
    schema=json.loads((docs/'RELEASE_MANIFEST_SCHEMA.json').read_text())
    required_artifact_fields={'schema_version','release_id','release_version','repository','executable','contract_sha256','registry_sha256','artifacts','qualification_evidence'}
    if not required_artifact_fields.issubset(set(schema.get('required',[]))) or not isinstance(schema.get('properties',{}).get('release_version',{}).get('pattern'),str):raise CloseoutValidationError('artifact identity/version schema is incomplete')
    if manifest.get('repository')!={'name':'abdelrahmanmohamedhafez7-droid/Agrisence','repository_id':1465939392} or not all(len(manifest.get('entry_subject',{}).get(k,''))==40 for k in ('commit','tree','parent')):raise CloseoutValidationError('canonical manifest repository or subject identity is invalid')
    if not manifest.get('acceptance') or any(v is not False for v in manifest['acceptance'].values()):raise CloseoutValidationError('manifest must preserve explicit false acceptance flags')
    if len(inventory.get('test_exclusions',[]))!=15:raise CloseoutValidationError('the 15 explicit exclusions must remain')
    if len(inventory.get('test_inventory',[]))!=153 or len({r['node_id'] for r in inventory['test_inventory']})!=153:raise CloseoutValidationError('current test inventory must enumerate 153 unique nodes')
    return {'requirements':len(rows),'p8_controls':len(coverage),'source_pins_verified':len(register['sources'])+len(claims['source_records']),'test_inventory':153,'test_exclusions':15,'acceptance_flags_false':True}

def main():
    try:counts=validate_candidate()
    except (CloseoutValidationError,OSError,ValueError,KeyError) as exc:
        print(json.dumps({'status':'FAIL','error':str(exc)},indent=2,sort_keys=True));return 1
    print(json.dumps({'status':'PASS','checks':counts,'limits':'Static documentation/matrix/source identity validation only; no integrated gate acceptance.'},indent=2,sort_keys=True));return 0
if __name__=='__main__':raise SystemExit(main())
