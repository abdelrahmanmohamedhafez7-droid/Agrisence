#!/usr/bin/env python3
"""Fail-closed, just-in-time recheck before the guarded CP01-B stage runner."""
import hashlib,json,os,subprocess,sys
from pathlib import Path
W=Path('$ATTEMPT_ROOT'); C=W/'checkout-parent/checkout'; B=C/'Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2'; A3=W/'a3-runtime'; R=A3/'runtime'; G=W/'gates'; O=W/'orchestration'; A=O/'fresh-execution-authority.json'
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p): return json.loads(p.read_text())
def git(*args): return subprocess.check_output(['git','-C',str(C),*args],text=True).strip()
d=load(A); runtime=load(O/'r2-runtime-identity.json'); reentry=load(G/'runtime-reentry.json'); repo=load(G/'repository.json'); protected=load(G/'protected-before.json'); remote=load(G/'current-remote-descendant.json')
assert d['APPLICATION_CAPABLE_EXECUTION_AUTHORITY']=='PASS' and d['attempt_id']==runtime['attempt_id']
assert d['nonce']==os.environ.get('CP01B_APPLICATION_AUTHORITY_NONCE') and d['nonce']==(O/'fresh-execution-authority.nonce').read_text().strip()
assert d['execution_head']=='9055dcc85cfc237aa731f6503ed47337d3965b81' and d['execution_tree']=='0c1d851b5517dcd974e79872b1def0e6c497fcc6'
assert d['runtime_identity_sha256']==sha(O/'r2-runtime-identity.json') and d['runtime_reentry_sha256']==sha(G/'runtime-reentry.json')
assert runtime['R2_RUNTIME_IDENTITY']=='PASS' and reentry['R2_RUNTIME_REENTRY']=='PASS'
assert d['repository_gate_sha256']==sha(G/'repository.json') and repo['R2_REPOSITORY_PROTECTED_STATE']=='PASS'
assert d['protected_before_sha256']==sha(G/'protected-before.json') and protected['CP01_PROTECTED_INTEGRITY']=='PASS' and protected['protected_expected_path_count']==126
assert d['verifier_preflight_sha256']==sha(G/'verifier-preflight.json') and load(G/'verifier-preflight.json')['R2_COMPOSED_VERIFIER_FUNCTIONAL_PREFLIGHT']=='PASS'
assert d['frozen_refs_sha256']==sha(G/'frozen-refs-actual.json') and load(G/'frozen-refs-actual.json')['FROZEN_A1_A6_AND_CANONICAL_REFS']=='PASS'
assert d['remote_descendant_gate_sha256']==sha(G/'current-remote-descendant.json') and remote['all_post_subject_changes_are_R3_evidence_only']
assert d['native_hash_manifest_sha256']==sha(G/'native-hashes.sha256')
assert d['package_freeze_sha256']==sha(G/'freeze-before.txt') and d['package_freeze_sha256']=='75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597'
assert d['INTEGRATED_S4_ACCEPTANCE']=='NOT_SELF_AUTHORIZED'
assert git('branch','--show-current')=='arena/d047b5b9-agrisence' and git('rev-parse','HEAD')==d['execution_head'] and git('rev-parse','HEAD^{tree}')==d['execution_tree'] and not git('status','--porcelain=v1','--untracked-files=all')
remote_line=git('ls-remote','--heads','origin','refs/heads/arena/d047b5b9-agrisence'); assert remote_line==d['current_authorized_remote_head']+'\trefs/heads/arena/d047b5b9-agrisence'
assert subprocess.run(['git','-C',str(C),'merge-base','--is-ancestor',d['execution_head'],d['current_authorized_remote_head']]).returncode==0
assert 'AGRISENSE_DB_PATH' not in os.environ and 'AGRISENCE_DB_PATH' not in os.environ
for suffix in ('','-wal','-shm','-journal'):
 p=B/'data'/('agrisense_state.sqlite3'+suffix); assert not p.exists() and not p.is_symlink()
for rel,digest in runtime['hashes'].items(): assert sha(A3/rel)==digest,(rel,sha(A3/rel),digest)
assert (R/'venv/lib/python3.12/site-packages/distutils-precedence.pth').is_file()
assert sha(R/'venv/lib/python3.12/site-packages/distutils-precedence.pth')=='2638ce9e2500e572a5e0de7faed6661eb569d1b696fcba07b0dd223da5f5d224'
assert not Path('$A3_TMP').exists() and not Path('$A3_TMP').is_symlink() and not Path('$TMP/agrisence-a3-control-protected').exists() and not Path('$TMP/agrisence-a3-control-protected').is_symlink()
assert not (A3/'evidence/cp01-b-r2').exists() and not (A3/'evidence/control-suite.json').exists()
for name,digest in load(O/'orchestration-identities.json')['files'].items(): assert sha(O/name)==digest,name
result={'FRESH_MEASURED_EXECUTION_AUTHORITY':'PASS','authority_sha256':sha(A),'attempt_id':d['attempt_id'],'execution_head':d['execution_head'],'execution_tree':d['execution_tree'],'runtime_identity_sha256':d['runtime_identity_sha256'],'native_digests_reverified_just_before_dispatch':True,'protected_state_before_dispatch':'PASS 126/126','default_database_state':'ABSENT_METADATA_ONLY','application_code_imported_before_dispatch':False,'application_tests_executed_before_dispatch':False,'INTEGRATED_S4_ACCEPTANCE':'NOT_SELF_AUTHORIZED'}
(G/'just-in-time-authority-pass.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n'); print(json.dumps(result,sort_keys=True))
