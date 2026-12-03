#!/usr/bin/env python3
"""Prospective, source-attributable CP01-B native runtime qualification; no app imports."""
from __future__ import annotations
import hashlib, json, os, platform, re, subprocess, sys
from pathlib import Path
W=Path('/home/user/cp01b-r4r3-attempt-25224b0')
A3=W/'a3-runtime'; R=A3/'runtime'; P=R/'venv/bin/python'; BASE=R/'python312/bin/python3.12'
B=W/'checkout-parent/checkout/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2'
OUT=W/'gates'; ID=W/'orchestration/r2-runtime-identity.json'
def sha(p:Path)->str: return hashlib.sha256(p.read_bytes()).hexdigest()
def run(args,env=None): return subprocess.run(args,capture_output=True,text=True,check=True,env=env)
assert A3.resolve()==A3 and not A3.is_symlink() and R.parent==A3 and not R.is_symlink()
for p in (A3,A3/'evidence',A3/'home',A3/'cache',A3/'tmp',A3/'db-assignments'):
 st=p.lstat(); assert p.is_dir() and not p.is_symlink() and st.st_uid==os.getuid() and (st.st_mode&0o777)==0o700,(p,oct(st.st_mode))
assert P.resolve()==BASE and BASE.is_file() and P.is_file()
assert platform.machine()=='x86_64',platform.machine()
libpaths={
 'runtime/python312/bin/python3.12':BASE,
 'runtime/venv/bin/python':P,
 'runtime/deps/lib64/libcrypto.so.3':R/'deps/lib64/libcrypto.so.3',
 'runtime/deps/lib64/libssl.so.3':R/'deps/lib64/libssl.so.3',
 'runtime/deps/lib/libsqlite3.so.0':R/'deps/lib/libsqlite3.so.0',
 'runtime/deps/lib/libz.so.1':R/'deps/lib/libz.so.1',
 'runtime/deps/lib/libGL.so.1':R/'deps/lib/libGL.so.1',
 'runtime/deps/lib/libGLX.so.0':R/'deps/lib/libGLX.so.0',
 'runtime/venv/lib/python3.12/site-packages/distutils-precedence.pth':R/'venv/lib/python3.12/site-packages/distutils-precedence.pth',
}
expected_soname={'runtime/deps/lib64/libcrypto.so.3':'libcrypto.so.3','runtime/deps/lib64/libssl.so.3':'libssl.so.3','runtime/deps/lib/libsqlite3.so.0':'libsqlite3.so.0','runtime/deps/lib/libz.so.1':'libz.so.1','runtime/deps/lib/libGL.so.1':'libGL.so.1','runtime/deps/lib/libGLX.so.0':'libGLX.so.0'}
records={}; link_env=dict(os.environ); link_env['LD_LIBRARY_PATH']=f'{R}/deps/lib:{R}/deps/lib64'
for rel,p in libpaths.items():
 assert p.exists() and not p.is_dir(),p
 resolved=p.resolve(strict=True); info={'path':str(p),'resolved_path':str(resolved),'symlink':p.is_symlink(),'bytes':resolved.stat().st_size,'sha256':sha(p)}
 if rel in expected_soname:
  dyn=run(['readelf','-d',str(resolved)]).stdout
  m=re.search(r'SONAME.*\[(.*?)\]',dyn); assert m and m.group(1)==expected_soname[rel],(rel,m.group(1) if m else None)
  info['soname']=m.group(1)
 if not rel.endswith('.pth'):
  header=run(['readelf','-h',str(resolved)]).stdout
  assert re.search(r'Class:\s+ELF64',header) and re.search(r'Machine:\s+Advanced Micro Devices X86-64',header),(rel,header)
  obj=run(['objdump','-f',str(resolved)]).stdout
  assert 'file format elf64-x86-64' in obj and 'architecture: i386:x86-64' in obj,(rel,obj)
  info['readelf_header']=header
  info['objdump_file_header']=obj
 else:
  info['classification']='plain text; exact installed bytes are pinned by SHA-256'
 records[rel]=info
assert records['runtime/venv/lib/python3.12/site-packages/distutils-precedence.pth']['sha256']=='2638ce9e2500e572a5e0de7faed6661eb569d1b696fcba07b0dd223da5f5d224'
modules=[BASE,R/'python312/lib/python3.12/lib-dynload/_ssl.cpython-312-x86_64-linux-gnu.so',R/'python312/lib/python3.12/lib-dynload/_sqlite3.cpython-312-x86_64-linux-gnu.so',R/'python312/lib/python3.12/lib-dynload/zlib.cpython-312-x86_64-linux-gnu.so',R/'deps/lib/libGL.so.1',R/'deps/lib/libGLX.so.0']
link_records=[]
for module in modules:
 proc=run(['ldd',str(module)],env=link_env); text=proc.stdout
 assert 'not found' not in text,(module,text)
 link_records.append({'module':str(module),'ldd':text})
link='\n'.join('MODULE='+x['module']+'\n'+x['ldd'] for x in link_records)
for lib in ('libssl.so.3','libcrypto.so.3','libsqlite3.so.0','libz.so.1','libGLX.so.0'):
 assert f'{lib} => {R}/deps/' in link,(lib,link)
(OUT/'native-linkage.txt').write_text(link)
# Runtime compatibility probes are limited to platform/runtime/dependency identities.
env=dict(os.environ); env.update({'LD_LIBRARY_PATH':f'{R}/deps/lib:{R}/deps/lib64','CUDA_VISIBLE_DEVICES':'-1','YOLO_AUTOINSTALL':'False','OMP_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1','TF_NUM_INTRAOP_THREADS':'1','TF_NUM_INTEROP_THREADS':'1','TF_CPP_MIN_LOG_LEVEL':'2','HOME':str(A3/'home'),'XDG_CACHE_HOME':str(A3/'cache'),'TMPDIR':str(A3/'tmp')}); env.pop('AGRISENSE_DB_PATH',None); env.pop('AGRISENCE_DB_PATH',None)
probe="import sys,ssl,sqlite3,zlib,ctypes,torch,cv2; from pathlib import Path; assert sys.version_info[:3]==(3,12,12); assert ssl.OPENSSL_VERSION.startswith('OpenSSL 3.0.20'); assert sqlite3.sqlite_version=='3.50.4'; sid=sqlite3.connect(':memory:').execute('select sqlite_source_id()').fetchone()[0]; assert sid=='2025-07-30 19:33:53 4d8adfb30e03f9cf27f800a2c1ba3c48fb4ca1b08b0f5ed59a4d5ecbf45e20a3'; assert zlib.ZLIB_VERSION==zlib.ZLIB_RUNTIME_VERSION=='1.3.1'; assert torch.cuda.is_available() is False and torch.cuda.device_count()==0; ctypes.CDLL('libGL.so.1'); print(sys.version,ssl.OPENSSL_VERSION,sqlite3.sqlite_version,sid,zlib.ZLIB_RUNTIME_VERSION,torch.__version__,cv2.__version__,torch.cuda.is_available())"
probe_result=run([str(P),'-E','-s','-B','-c',probe],env=env).stdout.strip()
freeze=W/'gates/freeze-before.txt'; assert freeze.is_file() and len(freeze.read_text().splitlines())==123 and sha(freeze)=='75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597'
approved=B/'docs/M3/evidence/f02-b3-2-execution/pip-freeze-before-tests.txt'; assert freeze.read_bytes()==approved.read_bytes()
source_ver=json.loads((W/'evidence/source-archive-verification.json').read_text()); assert source_ver['R2_SOURCE_ARCHIVES']=='PASS' and source_ver['archive_count']==11
buildlog=W/'evidence/runtime-build.log'; toolfreeze=A3/'evidence/build-tools-freeze.txt'; assert (W/'evidence/runtime-build.exit').read_text().strip()=='0'
# Save complete hashes for all build sources, wrappers, package inventories and measured host/compiler metadata.
system={}
for name,cmd in {'uname':['uname','-a'],'gcc-version':['gcc','--version'],'gcc-config':['gcc','-v'],'gcc-target':['gcc','-dumpmachine'],'ld-version':['ld','--version'],'glibc':['ldd','--version'],'readelf-version':['readelf','--version'],'objdump-version':['objdump','--version'],'meson-version':[str(A3/'build-tools/bin/meson'),'--version'],'ninja-version':[str(A3/'build-tools/bin/ninja'),'--version'],'pkg-config-version':[str(A3/'build-tools/bin/pkg-config'),'--version']}.items():
 p=subprocess.run(cmd,capture_output=True,text=True,check=True); system[name]=(p.stdout+p.stderr).strip()
system['file-version']='NOT_INSTALLED; readelf and objdump were used for ELF class, architecture, SONAME and dynamic metadata.'
identity={'R2_RUNTIME_IDENTITY':'MEASURED_PENDING_COMPLETE_REENTRY','attempt_id':'CP01B-R4R3-0a25b6096d854f8c86f8102bfa14e738','execution_head':'25224b0e4810a86561ffa47d8d21f8ff2b9f2ab1','execution_tree':'fd5c6e2a920dfc7a617609234bc15491627713bb','a3_root':str(A3),'runtime_root':str(R),'interpreter':str(P),'resolved_interpreter':str(BASE),'native_files':records,'hashes':{k:v['sha256'] for k,v in records.items()},'historical_binary_equivalence_claimed':False,'historical_difference_policy':'Prospective source-attributable candidate digests; exact upstream archives and build procedure, ELF metadata/linkage, versions, complete freeze and compatibility probes independently required.','source_archive_verification':source_ver,'build_provenance':{'build_exit':(W/'evidence/runtime-build.exit').read_text().strip(),'build_log_path':str(buildlog),'build_log_bytes':buildlog.stat().st_size,'build_log_sha256':sha(buildlog),'build_tools_freeze_path':str(toolfreeze),'build_tools_freeze_sha256':sha(toolfreeze),'build_command_hashes_path':str(W/'orchestration/runtime-command-hashes.sha256'),'build_command_hashes_sha256':sha(W/'orchestration/runtime-command-hashes.sha256'),'approved_package_freeze_sha256':sha(freeze),'approved_package_freeze_entries':123,'actual_package_freeze_sha256':sha(freeze),'actual_package_freeze_entries':len(freeze.read_text().splitlines()),'compiler_and_host':system,'native_linkage_file':str(OUT/'native-linkage.txt'),'native_linkage_sha256':sha(OUT/'native-linkage.txt')},'compatibility_probe':probe_result,'historical_hash_comparison':{'CP01A_interpreter':'a3f18ede5c06a53eaee9386a5a921bd2e49efefeb5b55a79f3ba2f6396030a75','R2_interpreter':'728d0b03603a713302233ebdad3de7fb7914a3ba3518ff1065e39136a164afa3','CP01A_libcrypto':'4731c326145bf6dec2a050e56c606f890c9648d0de4939db8aa16253c410bbc8','R2_libcrypto':'7bb1653ca1167fe856409ed85a8885761d5a96f71817c4a2ec99f29367125b09'},'native_linkage':'PASS','application_imported':False,'application_executed':False,'runtime_versions':{'python':'3.12.12','openssl':'3.0.20','sqlite':'3.50.4','sqlite_source_id':'2025-07-30 19:33:53 4d8adfb30e03f9cf27f800a2c1ba3c48fb4ca1b08b0f5ed59a4d5ecbf45e20a3','zlib':'1.3.1','glvnd_source_tag':'v1.6.0'},'status':'CANDIDATE_PROVENANCE_AND_STATIC_LINKAGE_PASS; awaiting suppressed startup, dependency, pip, runtime preflight and execution-authority gates'}
ID.write_text(json.dumps(identity,indent=2,sort_keys=True)+'\n')
(W/'gates/runtime-static.json').write_text(json.dumps({'R2_RUNTIME_STATIC_AND_LINKAGE':'PASS','runtime_identity_manifest':str(ID),'runtime_identity_manifest_sha256':sha(ID),'native_hashes':identity['hashes'],'native_linkage':'PASS','architecture':'x86_64','runtime_versions':identity['runtime_versions'],'application_imported':False},indent=2,sort_keys=True)+'\n')
with (W/'gates/native-hashes.sha256').open('w') as f:
 for rel,p in libpaths.items(): f.write(f"{sha(p)}  {rel}\n")
print(json.dumps({'R2_RUNTIME_STATIC_AND_LINKAGE':'PASS','architecture':'x86_64','runtime_versions':identity['runtime_versions'],'hashes':identity['hashes'],'compatibility_probe':probe_result,'runtime_identity_manifest_sha256':sha(ID)},sort_keys=True))
