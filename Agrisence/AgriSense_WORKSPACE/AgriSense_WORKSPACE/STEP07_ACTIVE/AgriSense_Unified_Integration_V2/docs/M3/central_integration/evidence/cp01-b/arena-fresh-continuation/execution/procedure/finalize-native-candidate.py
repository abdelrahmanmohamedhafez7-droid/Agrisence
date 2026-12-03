#!/usr/bin/env python3
"""Finalize the single attributable CP01-B native candidate before app dispatch."""
import hashlib,json,os,subprocess,sys
from pathlib import Path
W=Path('$ATTEMPT_ROOT'); A3=W/'a3-runtime'; R=A3/'runtime'; G=W/'gates'; O=W/'orchestration'
ID=O/'r2-runtime-identity.json'; freeze=G/'freeze-before.txt'; B=W/'checkout-parent/checkout/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2'
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p): return json.loads(p.read_text())
def git(*args): return subprocess.check_output(['git','-C',str(W/'checkout-parent/checkout'),*args],text=True).strip()
identity=load(ID)
assert identity['R2_RUNTIME_IDENTITY']=='MEASURED_PENDING_COMPLETE_REENTRY'
assert identity['execution_head']=='9055dcc85cfc237aa731f6503ed47337d3965b81' and identity['execution_tree']=='0c1d851b5517dcd974e79872b1def0e6c497fcc6'
assert (W/'evidence/runtime-build.exit').read_text().strip()=='0'
assert (W/'gates/RUNTIME_REENTRY_PASS.txt').is_file()
assert (G/'startup-suppressed.exit').read_text().strip()=='0'
assert (G/'runtime-dependencies.exit').read_text().strip()=='0'
assert (G/'pip-check-before.exit').read_text().strip()=='0'
assert (G/'runtime-preflight-before.exit').read_text().strip()=='0'
assert (G/'runtime-preflight-verdict.txt').read_text().strip()=='LOCAL_RUNTIME_PREFLIGHT=PASS; portable deployment and independent approval not established'
assert load(G/'runtime-dependencies.json')['R2_RUNTIME_DEPENDENCY_AND_STARTUP']=='PASS'
assert load(G/'startup-suppressed.json')['R2_INITIAL_SUPPRESSED_STARTUP']=='PASS'
assert load(G/'runtime-static.json')['R2_RUNTIME_STATIC_AND_LINKAGE']=='PASS'
assert load(W/'evidence/source-archive-verification.json')['R2_SOURCE_ARCHIVES']=='PASS'
assert len(freeze.read_text().splitlines())==123 and sha(freeze)=='75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597'
assert freeze.read_bytes()==(B/'docs/M3/evidence/f02-b3-2-execution/pip-freeze-before-tests.txt').read_bytes()
assert (A3/'evidence/build-tools-freeze.txt').read_bytes()==(B/'docs/M3/central_integration/evidence/cp01-b/r2-environment-recovery/runtime/build-tools-freeze.txt').read_bytes()
assert len((A3/'evidence/build-tools-freeze.txt').read_text().splitlines())==6
assert load(G/'glvnd-project.json')['version']=='1.6.0'
assert (G/'glvnd-version-pkgconfig.txt').read_text().strip()=='Version: 1.6.0'
assert 'libGLX.so.0 => '+str(R/'deps/lib') in (G/'native-linkage.txt').read_text()
assert 'not found' not in (G/'native-linkage.txt').read_text()
assert (G/'native-hashes-before-reentry.txt').read_text()==(G/'native-hashes-after-reentry.txt').read_text()
assert len((G/'native-hashes-before-reentry.txt').read_text().splitlines())==9
for rel,digest in identity['hashes'].items():
 p=A3/rel; assert p.exists() and sha(p)==digest,(rel,sha(p),digest)
archive_actual=A3/'evidence/source-archives.sha256'; archive_original=B/'docs/M3/central_integration/evidence/cp01-b/r2-environment-recovery/runtime/source-archives-original.sha256'
assert sha(archive_original)=='bf14438adab2705a6cd81ede13f9aff92cb5507883aab400e5b028106d5a583f'
actual=[(x.split('  ',1)[0],Path(x.split('  ',1)[1]).relative_to(R).as_posix()) for x in archive_actual.read_text().splitlines()]
orig=[(x.split('  ',1)[0],x.split('  ',1)[1].split('/runtime/',1)[1]) for x in archive_original.read_text().splitlines()]
assert len(actual)==len(orig)==11 and actual==orig
# The only expected prospective binary differences versus the published R2 identity are recorded, not normalized.
old={'runtime/python312/bin/python3.12':'728d0b03603a713302233ebdad3de7fb7914a3ba3518ff1065e39136a164afa3','runtime/deps/lib64/libcrypto.so.3':'7bb1653ca1167fe856409ed85a8885761d5a96f71817c4a2ec99f29367125b09','runtime/deps/lib64/libssl.so.3':'d5ec6e5e8e8bf4f5c21145ed673af42e9c3873c288f2edbe50abd15ce99eef0e','runtime/deps/lib/libsqlite3.so.0':'6d6b691c138bd431f748fcfc76fc40a22ccd57c463aa24978d0dcb9833f56d86','runtime/deps/lib/libz.so.1':'bc19eb69a6c27e3c1f8cdbbaf5d006e407f5953f5520c81c09bff548a0781eb4','runtime/deps/lib/libGL.so.1':'2cf0a7dcb2b949ff37eeabff83317b0b3449fc0054b2b4821a95d733d807dea8','runtime/deps/lib/libGLX.so.0':'49d00b212aeebd8f461e0de3bade787e9f7645477d5c6767f11d62478a3f109d','runtime/venv/lib/python3.12/site-packages/distutils-precedence.pth':'2638ce9e2500e572a5e0de7faed6661eb569d1b696fcba07b0dd223da5f5d224'}
differences={k:{'historical_R2_sha256':v,'actual_sha256':identity['hashes'][k],'different':v!=identity['hashes'][k]} for k,v in old.items()}
assert {k for k,v in differences.items() if v['different']}=={'runtime/python312/bin/python3.12','runtime/deps/lib64/libcrypto.so.3','runtime/deps/lib/libGL.so.1','runtime/deps/lib/libGLX.so.0'}
assert all(not differences[k]['different'] for k in ('runtime/deps/lib64/libssl.so.3','runtime/deps/lib/libsqlite3.so.0','runtime/deps/lib/libz.so.1','runtime/venv/lib/python3.12/site-packages/distutils-precedence.pth'))
# Resolved system dependencies used by the approved build scripts.
system_paths={x:str(Path(x).resolve(strict=True)) for x in ('/usr/lib/x86_64-linux-gnu/libffi.so.8','/usr/lib/x86_64-linux-gnu/liblzma.so.5','/usr/lib/x86_64-linux-gnu/libX11.so.6','/usr/lib/x86_64-linux-gnu/libXext.so.6')}
system_ids={x:{'resolved':v,'sha256':sha(Path(v)),'soname':subprocess.check_output(['readelf','-d',v],text=True).split('SONAME',1)[1].split(']',1)[0].split('[',1)[-1]} for x,v in system_paths.items()}
identity.update({'R2_RUNTIME_IDENTITY':'PASS','runtime_reentry_result':'PASS','conditional_build_identity_requirements':{'exact_approved_source_archives':True,'reviewed_build_procedure_and_attempt_substitutions_recorded':True,'actual_build_inputs_and_compiler_configuration_recorded':True,'required_runtime_versions_and_exact_sqlite_source_id_match':True,'native_architecture_sonames_and_resolved_private_paths_verified':True,'actual_native_linkage_verified':True,'complete_123_entry_freeze_and_pip_check_pass':True,'suppressed_startup_venv_site_pth_and_cpu_only_gates_pass':True,'OpenCV_and_framework_compatibility_probes_pass':True,'source_attributable_candidate_digests_frozen_before_application':True,'historical_manifests_and_protected_inputs_unchanged':True,'post_execution_reverification':'MANDATORY_PENDING_APPLICATION'},'historical_R2_native_digest_comparison':differences,'system_library_identities':system_ids,'application_imported_before_authority':False,'application_executed_before_authority':False,'finalized_for_application_execution':True,'historical_binary_equivalence_claimed':False,'status':'QUALIFIED_CANDIDATE_FOR_FRESH_APPLICATION_EXECUTION_AUTHORITY'})
ID.write_text(json.dumps(identity,indent=2,sort_keys=True)+'\n')
res={'R2_RUNTIME_REENTRY':'PASS','attempt_id':identity['attempt_id'],'runtime_identity_manifest':str(ID),'runtime_identity_manifest_sha256':sha(ID),'actual_interpreter_sha256':identity['actual_interpreter_sha256'],'actual_libcrypto_sha256':identity['actual_libcrypto_sha256'],'native_hash_count':len(identity['hashes']),'package_freeze_sha256':sha(freeze),'source_archive_count':11,'application_code_imported':False,'application_execution':False,'all_runtime_gates_passed':True}
(G/'runtime-reentry.json').write_text(json.dumps(res,indent=2,sort_keys=True)+'\n'); print(json.dumps(res,sort_keys=True))
