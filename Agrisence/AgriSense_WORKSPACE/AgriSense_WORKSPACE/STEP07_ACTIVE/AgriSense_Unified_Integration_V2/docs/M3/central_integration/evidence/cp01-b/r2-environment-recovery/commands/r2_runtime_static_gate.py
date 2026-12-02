#!/usr/bin/env python3
"""Measure the sole authorized R2 build and verify unchanged native identities."""
import hashlib,json,os,stat,subprocess,sys
from pathlib import Path
W=Path(sys.argv[1]); A3=W/'a3-runtime'; R=A3/'runtime'; P=R/'venv/bin/python'; OUT=W/'gates/runtime-static.json'; ID=W/'orchestration/r2-runtime-identity.json'
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
assert A3.resolve()==A3 and not A3.is_symlink() and R.parent==A3 and not R.is_symlink()
for p in (A3,A3/'evidence',A3/'home',A3/'cache',A3/'tmp',A3/'db-assignments'):
 st=p.lstat(); assert stat.S_ISDIR(st.st_mode) and not p.is_symlink() and st.st_uid==os.getuid() and stat.S_IMODE(st.st_mode)==0o700,(p,oct(st.st_mode))
base=R/'python312/bin/python3.12'; assert base.is_file() and P.resolve()==base and sha(P)==sha(base)
paths={'runtime/python312/bin/python3.12':base,'runtime/venv/bin/python':P,'runtime/deps/lib64/libcrypto.so.3':R/'deps/lib64/libcrypto.so.3','runtime/deps/lib64/libssl.so.3':R/'deps/lib64/libssl.so.3','runtime/deps/lib/libsqlite3.so.0':R/'deps/lib/libsqlite3.so.0','runtime/deps/lib/libz.so.1':R/'deps/lib/libz.so.1','runtime/deps/lib/libGL.so.1':R/'deps/lib/libGL.so.1','runtime/deps/lib/libGLX.so.0':R/'deps/lib/libGLX.so.0','runtime/venv/lib/python3.12/site-packages/distutils-precedence.pth':R/'venv/lib/python3.12/site-packages/distutils-precedence.pth'}
hashes={rel:sha(p) for rel,p in paths.items()}
expected={'runtime/deps/lib64/libssl.so.3':'d5ec6e5e8e8bf4f5c21145ed673af42e9c3873c288f2edbe50abd15ce99eef0e','runtime/deps/lib/libsqlite3.so.0':'6d6b691c138bd431f748fcfc76fc40a22ccd57c463aa24978d0dcb9833f56d86','runtime/deps/lib/libz.so.1':'bc19eb69a6c27e3c1f8cdbbaf5d006e407f5953f5520c81c09bff548a0781eb4','runtime/deps/lib/libGL.so.1':'14b3bcd0640a8a4f87f8380736244b968e5127430a58496ab71437bb49c36d54','runtime/deps/lib/libGLX.so.0':'365ab24470015167a3d5e94cc67d44171f8e8078b1ecbf837ac37f265aee935f','runtime/venv/lib/python3.12/site-packages/distutils-precedence.pth':'2638ce9e2500e572a5e0de7faed6661eb569d1b696fcba07b0dd223da5f5d224'}
for rel,digest in expected.items(): assert hashes[rel]==digest,(rel,hashes[rel],digest)
# Actual native linkage with the private library path established first.
env=dict(os.environ); env['LD_LIBRARY_PATH']=str(R/'deps/lib')+':'+str(R/'deps/lib64')
modules=[base,R/'python312/lib/python3.12/lib-dynload/_ssl.cpython-312-x86_64-linux-gnu.so',R/'python312/lib/python3.12/lib-dynload/_sqlite3.cpython-312-x86_64-linux-gnu.so',R/'python312/lib/python3.12/lib-dynload/zlib.cpython-312-x86_64-linux-gnu.so',R/'deps/lib/libGL.so.1',R/'deps/lib/libGLX.so.0']
records=[]
for module in modules:
 proc=subprocess.run(['ldd',str(module)],env=env,capture_output=True,text=True,check=True); text=proc.stdout; records.append('MODULE='+str(module)+'\n'+text)
 assert 'not found' not in text,module
link='\n'.join(records); (W/'gates/native-linkage.txt').write_text(link)
assert f'libssl.so.3 => {R}/deps/lib64/libssl.so.3' in link
assert f'libcrypto.so.3 => {R}/deps/lib64/libcrypto.so.3' in link
assert f'libsqlite3.so.0 => {R}/deps/lib/libsqlite3.so.0' in link
assert f'libz.so.1 => {R}/deps/lib/libz.so.1' in link
assert f'libGLX.so.0 => {R}/deps/lib/libGLX.so.0' in link
archive=json.loads((W/'gates/source-archive-verification.json').read_text()); assert archive['R2_SOURCE_ARCHIVES']=='PASS' and archive['archive_count']==11
identity={'R2_RUNTIME_IDENTITY':'MEASURED_PENDING_COMPLETE_REENTRY','attempt_id':'CENTRAL-INTEGRATION-CP01-B-R2-ATTEMPT-001','execution_head':'80e7a6c85685583ece050ed5701a2aa54cbda322','execution_tree':'20a83d6b404374242953db439b82f231c8b619df','a3_root':str(A3),'runtime_root':str(R),'interpreter':str(P),'resolved_interpreter':str(base),'hashes':hashes,'actual_interpreter_sha256':hashes['runtime/venv/bin/python'],'actual_libcrypto_sha256':hashes['runtime/deps/lib64/libcrypto.so.3'],'unchanged_native_expectations':expected,'historical_differences':{'CP01A_interpreter':'a3f18ede5c06a53eaee9386a5a921bd2e49efefeb5b55a79f3ba2f6396030a75','CP01B_interpreter':'6ff6ba36ba29535e67d083e50302b97a986470c5bc12a9563494306caba55eb7','CP01A_libcrypto':'4731c326145bf6dec2a050e56c606f890c9648d0de4939db8aa16253c410bbc8','CP01B_libcrypto':'6d4d8f97c6d2785d356106599c978b88aa1770ac65e978f9f158ada261568595'},'historical_binary_equivalence_claimed':False,'source_archive_verification':archive,'build_provenance':{'command_script_hashes_file':str(W/'orchestration/runtime-command-hashes.sha256'),'build_exit':(W/'evidence/runtime-build.exit').read_text().strip(),'build_tools_freeze':(A3/'evidence/build-tools-freeze.txt').read_text().splitlines(),'reviewed_procedure':'CP01-A published commands with only attempt-specific REPO/CROOT substitutions'},'native_linkage_file':str(W/'gates/native-linkage.txt'),'native_linkage':'PASS'}
assert identity['build_provenance']['build_exit']=='0'
ID.write_text(json.dumps(identity,indent=2,sort_keys=True)+'\n')
result={'R2_RUNTIME_STATIC_AND_LINKAGE':'PASS','actual_interpreter_sha256':identity['actual_interpreter_sha256'],'actual_libcrypto_sha256':identity['actual_libcrypto_sha256'],'unchanged_native_identities':'6/6 PASS','resolved_interpreter':str(base),'runtime_identity_manifest':str(ID),'runtime_identity_manifest_sha256':sha(ID)}
OUT.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n'); print(json.dumps(result,sort_keys=True))
