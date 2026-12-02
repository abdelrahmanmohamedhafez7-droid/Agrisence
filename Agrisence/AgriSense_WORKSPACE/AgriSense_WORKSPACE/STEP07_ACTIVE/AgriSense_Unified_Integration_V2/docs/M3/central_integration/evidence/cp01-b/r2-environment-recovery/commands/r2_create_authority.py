#!/usr/bin/env python3
import hashlib,json,time,uuid,sys
from pathlib import Path
W=Path(sys.argv[1]); C=W/'checkout'
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
files=['r2_application_stages.sh','r2_composed_proof_verifier.py','r2_runtime_reverify.py','r2_measure_execution_issues.py','r2_inference_attestation.py','r2_assert_authority.py']
for name in files: assert (W/'orchestration'/name).is_file(),name
orchestration={'attempt_id':'CENTRAL-INTEGRATION-CP01-B-R2-ATTEMPT-001','files':{name:sha(W/'orchestration'/name) for name in files}}
(W/'orchestration/orchestration-identities.json').write_text(json.dumps(orchestration,indent=2,sort_keys=True)+'\n')
runtime=json.loads((W/'orchestration/r2-runtime-identity.json').read_text()); reentry=json.loads((W/'gates/runtime-reentry.json').read_text()); repo=json.loads((W/'gates/repository.json').read_text()); preflight=json.loads((W/'gates/verifier-preflight.json').read_text())
assert runtime['R2_RUNTIME_IDENTITY']=='PASS' and reentry['R2_RUNTIME_REENTRY']=='PASS' and reentry['runtime_identity_manifest_sha256']==sha(W/'orchestration/r2-runtime-identity.json')
assert repo['R2_REPOSITORY_PROTECTED_STATE']=='PASS' and preflight['R2_COMPOSED_VERIFIER_FUNCTIONAL_PREFLIGHT']=='PASS'
nonce=str(uuid.uuid4()); authority={'R2_REENTRY_AUTHORITY':'PASS','attempt_id':'CENTRAL-INTEGRATION-CP01-B-R2-ATTEMPT-001','attempt_nonce':nonce,'created_ns':time.time_ns(),'checkout':str(C),'head':'80e7a6c85685583ece050ed5701a2aa54cbda322','tree':'20a83d6b404374242953db439b82f231c8b619df','a3_root':str(W/'a3-runtime'),'runtime_root':str(W/'a3-runtime/runtime'),'interpreter':str(W/'a3-runtime/runtime/venv/bin/python'),'actual_interpreter_sha256':runtime['actual_interpreter_sha256'],'actual_libcrypto_sha256':runtime['actual_libcrypto_sha256'],'runtime_identity_manifest_sha256':sha(W/'orchestration/r2-runtime-identity.json'),'protected_before_sha256':sha(W/'gates/protected-before.json'),'repository_gate_sha256':sha(W/'gates/repository.json'),'verifier_preflight_sha256':sha(W/'gates/verifier-preflight.json'),'orchestration_identities_sha256':sha(W/'orchestration/orchestration-identities.json'),'reentry_verdict_sha256':sha(W/'gates/runtime-reentry.json'),'stale_reentry_reuse':'REJECTED_BY_ATTEMPT_ROOT_NONCE_AND_ALL_IDENTITY_HASHES'}
(W/'orchestration/fresh-reentry-authority.json').write_text(json.dumps(authority,indent=2,sort_keys=True)+'\n'); (W/'orchestration/attempt-nonce.txt').write_text(nonce+'\n'); print(json.dumps({'R2_REENTRY_AUTHORITY':'PASS','attempt_nonce':nonce,'authority_sha256':sha(W/'orchestration/fresh-reentry-authority.json')},sort_keys=True))
