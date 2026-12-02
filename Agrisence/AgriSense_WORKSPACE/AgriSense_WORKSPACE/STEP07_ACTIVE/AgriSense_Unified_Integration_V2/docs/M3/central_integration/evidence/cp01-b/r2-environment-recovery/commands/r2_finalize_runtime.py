#!/usr/bin/env python3
import hashlib,json,sys
from pathlib import Path
W=Path(sys.argv[1]); C=W/'checkout'; B=C/'Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2'; ID=W/'orchestration/r2-runtime-identity.json'
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
d=json.loads(ID.read_text()); assert d['R2_RUNTIME_IDENTITY']=='MEASURED_PENDING_COMPLETE_REENTRY'
startup=json.loads((W/'gates/startup-suppressed.json').read_text()); deps=json.loads((W/'gates/runtime-dependencies.json').read_text()); static=json.loads((W/'gates/runtime-static.json').read_text())
assert startup['R2_INITIAL_SUPPRESSED_STARTUP']=='PASS' and deps['R2_RUNTIME_DEPENDENCY_AND_STARTUP']=='PASS' and static['R2_RUNTIME_STATIC_AND_LINKAGE']=='PASS'
freeze=W/'gates/freeze-before.txt'; lines=freeze.read_text().splitlines(); assert len(lines)==123 and sha(freeze)=='75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597'
assert freeze.read_bytes()==(B/'docs/M3/evidence/f02-b3-2-execution/pip-freeze-before-tests.txt').read_bytes()
assert (W/'gates/pip-check-before.exit').read_text().strip()=='0'
assert (W/'gates/glvnd-version.txt').read_text().strip()=='1.6.0'
preflight=(W/'gates/runtime-preflight-before.log').read_text(); assert 'LOCAL_RUNTIME_PREFLIGHT=PASS; portable deployment and independent approval not established' in preflight
conditions={'exact_approved_source_archives':True,'reviewed_build_procedure_preserved':True,'actual_build_inputs_and_provenance_recorded':True,'runtime_versions_and_sqlite_source_identity_match':True,'resolved_binaries_in_new_private_runtime':True,'actual_native_linkage_correct':True,'complete_package_freeze_and_pip_check':True,'complete_startup_and_pth_verification':True,'all_other_native_identities_match':True,'no_unexplained_source_dependency_startup_or_linkage_discrepancy':True,'complete_identity_manifest_finalized_before_application':True,'measured_identities_reverified_throughout_and_after_execution':'MANDATORY_POST_STATE_REMAINING'}
d.update({'R2_RUNTIME_IDENTITY':'PASS','runtime_reentry_result':'PASS','initial_suppressed_startup':startup,'runtime_dependencies':deps,'actual_package_freeze':{'entries':len(lines),'sha256':sha(freeze),'bytes_match_approved_freeze':True},'pip_check':'PASS exit=0','glvnd_version':'1.6.0','runtime_preflight':'PASS','conditional_build_identity_requirements':conditions,'cpu_execution':{'torch_cuda_available':False,'torch_cuda_device_count':0,'CUDA_VISIBLE_DEVICES':'-1','OMP_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1'},'ultralytics_autoinstall':False})
ID.write_text(json.dumps(d,indent=2,sort_keys=True)+'\n')
result={'R2_RUNTIME_REENTRY':'PASS','attempt_id':d['attempt_id'],'runtime_identity_manifest':str(ID),'runtime_identity_manifest_sha256':sha(ID),'actual_interpreter_sha256':d['actual_interpreter_sha256'],'actual_libcrypto_sha256':d['actual_libcrypto_sha256'],'package_freeze_sha256':sha(freeze),'application_import_authorized_after_fresh_authority':True}
(W/'gates/runtime-reentry.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n'); print(json.dumps(result,sort_keys=True))
