#!/usr/bin/env python3
import hashlib,json,os,subprocess,sys
from pathlib import Path
W=Path(sys.argv[1]); A=W/'orchestration/fresh-reentry-authority.json'; d=json.loads(A.read_text()); C=W/'checkout'
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
assert d['R2_REENTRY_AUTHORITY']=='PASS' and d['attempt_id']=='CENTRAL-INTEGRATION-CP01-B-R2-ATTEMPT-001'
assert d['attempt_nonce']==os.environ.get('R2_ATTEMPT_NONCE') and d['attempt_nonce']==(W/'orchestration/attempt-nonce.txt').read_text().strip()
assert d['checkout']==str(C) and d['a3_root']==str(W/'a3-runtime') and d['runtime_root']==str(W/'a3-runtime/runtime')
assert d['runtime_identity_manifest_sha256']==sha(W/'orchestration/r2-runtime-identity.json')
assert d['orchestration_identities_sha256']==sha(W/'orchestration/orchestration-identities.json')
orchestration=json.loads((W/'orchestration/orchestration-identities.json').read_text())
for name,digest in orchestration['files'].items(): assert sha(W/'orchestration'/name)==digest,name
assert d['protected_before_sha256']==sha(W/'gates/protected-before.json') and d['repository_gate_sha256']==sha(W/'gates/repository.json') and d['verifier_preflight_sha256']==sha(W/'gates/verifier-preflight.json')
def git(*a): return subprocess.check_output(['git','-C',str(C),*a],text=True).strip()
assert git('branch','--show-current')=='arena/d047b5b9-agrisence' and git('rev-parse','HEAD')==d['head'] and git('rev-parse','HEAD^{tree}')==d['tree'] and not git('status','--porcelain=v1','--untracked-files=all')
assert git('ls-remote','--heads','origin','refs/heads/arena/d047b5b9-agrisence')==d['head']+'\trefs/heads/arena/d047b5b9-agrisence'
assert 'AGRISENSE_DB_PATH' not in os.environ and 'AGRISENCE_DB_PATH' not in os.environ
B=C/'Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2'
for suffix in ('','-wal','-shm','-journal'):
 p=B/'data'/('agrisense_state.sqlite3'+suffix); assert not p.exists() and not p.is_symlink()
result={'R2_DISPATCH_AUTHORITY':'PASS','attempt_id':d['attempt_id'],'attempt_nonce':d['attempt_nonce'],'authority_sha256':sha(A),'head':d['head'],'tree':d['tree'],'runtime_identity_manifest_sha256':d['runtime_identity_manifest_sha256'],'orchestration_identities_sha256':d['orchestration_identities_sha256']}
(W/'gates/dispatch-authority.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n'); print(json.dumps(result,sort_keys=True))
