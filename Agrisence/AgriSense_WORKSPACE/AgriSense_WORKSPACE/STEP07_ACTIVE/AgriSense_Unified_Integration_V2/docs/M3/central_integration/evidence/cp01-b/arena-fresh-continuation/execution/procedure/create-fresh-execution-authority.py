#!/usr/bin/env python3
"""Measured pre-dispatch authority for CP01-B application stages, not S4 acceptance."""
import hashlib,json,os,shutil,subprocess,time,uuid
from pathlib import Path
W=Path('$ATTEMPT_ROOT'); C=W/'checkout-parent/checkout'; B=C/'Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2'; A3=W/'a3-runtime'; R=A3/'runtime'; O=W/'orchestration'; G=W/'gates'; OUT=A3/'evidence/cp01-b-r2'
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p): return json.loads(p.read_text())
def git(*args): return subprocess.check_output(['git','-C',str(C),*args],text=True).strip()
assert not os.environ.get('AGRISENSE_DB_PATH') and not os.environ.get('AGRISENCE_DB_PATH')
repo=load(G/'repository.json'); protected=load(G/'protected-before.json'); runtime=load(O/'r2-runtime-identity.json'); reentry=load(G/'runtime-reentry.json'); verifier=load(G/'verifier-preflight.json'); frozen=load(G/'frozen-refs-actual.json'); remote=load(G/'current-remote-descendant.json'); reentry_authority=load(O/'fresh-reentry-authority.json')
assert reentry_authority['R2_REENTRY_AUTHORITY']=='PASS' and reentry_authority['attempt_id']==runtime['attempt_id'] and reentry_authority['runtime_identity_manifest_sha256']==sha(O/'r2-runtime-identity.json')
assert repo['R2_REPOSITORY_PROTECTED_STATE']=='PASS' and repo['head']=='9055dcc85cfc237aa731f6503ed47337d3965b81' and repo['tree']=='0c1d851b5517dcd974e79872b1def0e6c497fcc6'
assert (repo['source_payload'],repo['protected_paths'],repo['scientific_artifacts'])==(24,126,26)
assert repo['checksum_entries']=={'CP00':147,'CP01A':55,'CP01B_BLOCKED':44,'CP01B_R1':23,'CP01B_R2':76}
assert protected['CP01_PROTECTED_INTEGRITY']=='PASS' and protected['protected_expected_path_count']==protected['protected_observed_path_count']==126 and protected['failures']==[]
assert runtime['R2_RUNTIME_IDENTITY']=='PASS' and runtime['finalized_for_application_execution'] and runtime['conditional_build_identity_requirements']['actual_native_linkage_verified']
assert runtime['conditional_build_identity_requirements']['post_execution_reverification']=='MANDATORY_PENDING_APPLICATION'
assert reentry['R2_RUNTIME_REENTRY']=='PASS' and reentry['all_runtime_gates_passed'] and reentry['application_code_imported'] is False and reentry['application_execution'] is False
assert verifier['R2_COMPOSED_VERIFIER_FUNCTIONAL_PREFLIGHT']=='PASS' and verifier['context']=='HISTORICAL_EVIDENCE_PARSER_FIXTURE_ONLY' and verifier['fresh_integrated_execution_established'] is False and len(verifier['causal_controls'])==5
assert frozen['FROZEN_A1_A6_AND_CANONICAL_REFS']=='PASS' and frozen['moving_A7_ref_queried_or_consumed'] is False
assert remote['remote_is_descendant'] and remote['all_post_subject_changes_are_R3_evidence_only'] and remote['no_deletions'] and remote['published_remote_head']=='bca1ad5a580492f15c9b2f5df672aeb0fb3bbe0d'
assert all('OK' in line for name in ('cp00-r1','cp01-a','cp01-b','r1-runtime-reentry','r2-environment-recovery','r3-existing-runtime-reuse') for line in (G/f'manifest-{name}.log').read_text().splitlines())
assert (G/'native-hashes-before-reentry.txt').read_text()==(G/'native-hashes-after-reentry.txt').read_text()
assert sha(G/'freeze-before.txt')=='75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597' and len((G/'freeze-before.txt').read_text().splitlines())==123
assert (G/'pip-check-before.exit').read_text().strip()=='0' and (G/'runtime-preflight-before.exit').read_text().strip()=='0'
assert sha(R/'venv/lib/python3.12/site-packages/distutils-precedence.pth')=='2638ce9e2500e572a5e0de7faed6661eb569d1b696fcba07b0dd223da5f5d224'
assert (G/'runtime-preflight-verdict.txt').read_text().strip()=='LOCAL_RUNTIME_PREFLIGHT=PASS; portable deployment and independent approval not established'
assert git('branch','--show-current')=='arena/d047b5b9-agrisence' and git('rev-parse','HEAD')==repo['head'] and git('rev-parse','HEAD^{tree}')==repo['tree'] and not git('status','--porcelain=v1','--untracked-files=all')
remote_line=git('ls-remote','--heads','origin','refs/heads/arena/d047b5b9-agrisence'); assert remote_line==remote['published_remote_head']+'\trefs/heads/arena/d047b5b9-agrisence'
assert subprocess.run(['git','-C',str(C),'merge-base','--is-ancestor',repo['head'],remote['published_remote_head']]).returncode==0
for suffix in ('','-wal','-shm','-journal'):
 p=B/'data'/('agrisense_state.sqlite3'+suffix); assert not p.exists() and not p.is_symlink()
for p in (A3,A3/'evidence',A3/'home',A3/'cache',A3/'tmp',A3/'db-assignments'):
 st=p.lstat(); assert p.is_dir() and not p.is_symlink() and st.st_uid==os.getuid() and (st.st_mode&0o777)==0o700
assert not Path('$A3_TMP').exists() and not Path('$A3_TMP').is_symlink()
assert not Path('$TMP/agrisence-a3-control-protected').exists() and not Path('$TMP/agrisence-a3-control-protected').is_symlink()
assert subprocess.run(['sudo','-n','true']).returncode==0
# Reverify full frozen candidate identity immediately before application authorization.
for rel,digest in runtime['hashes'].items(): assert sha(A3/rel)==digest,(rel,sha(A3/rel),digest)
assert len(load(B/'docs/M3/central_integration/evidence/cp01-a/s3-proof-handoff.json')['proof_files'])==49
assert load(B/'docs/M3/central_integration/evidence/cp01-a/s3-proof-handoff.json')['proof_case_count_sum']==3795
assert OUT.is_dir() is False and not OUT.is_symlink()
nonce=str(uuid.uuid4()); data={'APPLICATION_CAPABLE_EXECUTION_AUTHORITY':'PASS','attempt_id':runtime['attempt_id'],'nonce':nonce,'created_ns':time.time_ns(),'repository':'abdelrahmanmohamedhafez7-droid/Agrisence','execution_branch':'arena/d047b5b9-agrisence','execution_head':repo['head'],'execution_tree':repo['tree'],'current_authorized_remote_head':remote['published_remote_head'],'remote_head_relation':'execution subject is an ancestor; all 12 post-subject paths are additive R3 evidence only','runtime_identity_sha256':sha(O/'r2-runtime-identity.json'),'runtime_reentry_sha256':sha(G/'runtime-reentry.json'),'repository_gate_sha256':sha(G/'repository.json'),'protected_before_sha256':sha(G/'protected-before.json'),'verifier_preflight_sha256':sha(G/'verifier-preflight.json'),'frozen_refs_sha256':sha(G/'frozen-refs-actual.json'),'remote_descendant_gate_sha256':sha(G/'current-remote-descendant.json'),'native_hash_manifest_sha256':sha(G/'native-hashes.sha256'),'package_freeze_sha256':sha(G/'freeze-before.txt'),'orchestration_source_sha256':sha(O/'r2-command-hashes-pre-adaptation.txt'),'runtime_native_digests_reverified_before_authority':True,'required_runtime_gates':'PASS: suppressed startup, exact sole .pth, 123-entry freeze, pip check, dependency-import/no-app-import, CPU-only, OpenCV, runtime preflight, private path/SONAME/linkage','fresh_s3_status':'NOT_RUN','application_stages_authorized_by_owner_task':True,'INTEGRATED_S4_ACCEPTANCE':'NOT_SELF_AUTHORIZED','S5':'NOT_STARTED','merge':'NOT_AUTHORIZED','deployment':'NOT_AUTHORIZED','protected_database_migration':'NOT_AUTHORIZED','scientific_artifact_modification':'NOT_AUTHORIZED','physical_actuation':'NOT_AUTHORIZED'}
path=O/'fresh-execution-authority.json'; path.write_text(json.dumps(data,indent=2,sort_keys=True)+'\n'); (O/'fresh-execution-authority.nonce').write_text(nonce+'\n')
print(json.dumps({'APPLICATION_CAPABLE_EXECUTION_AUTHORITY':'PASS','attempt_id':data['attempt_id'],'execution_head':data['execution_head'],'execution_tree':data['execution_tree'],'runtime_identity_sha256':data['runtime_identity_sha256'],'authority_sha256':sha(path),'nonce':nonce,'fresh_application_tests_run':False,'INTEGRATED_S4_ACCEPTANCE':'NOT_SELF_AUTHORIZED'},sort_keys=True))
