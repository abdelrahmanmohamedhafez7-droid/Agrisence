"""Three-mode, fail-closed native runtime qualification; never starts target Python."""
from __future__ import annotations
import argparse, hashlib, json, os, re, shutil, stat, subprocess
from pathlib import Path

RECIPE_SHA256 = {
 "scripts/f02_b3_2_runtime/runtime.sh":"fa6aa4f7c9b0fe81641cf4300f765d3b71eedf307dab1a0a294bd52092ece2bd",
 "scripts/f02_b3_2_runtime/build-native.sh":"319ba07cea150feecd85129b1035649fd90eac4b16afd67f712f5ad12aa700b1",
 "scripts/f02_b3_2_runtime/build-python.sh":"5bbbff615e948bc33c2f0136c1c5000cc873cb49f60277faa1724aea9b5d0543",
 "scripts/f02_b3_2_runtime/build-gl.sh":"70e433da2cd1735835e385bb9afab96b2546c48494fb78101a62992a34aa799d"}
ARCHIVES = {
 "runtime/cpython-3.12.12.tar.gz":"75fb57ada69fbd9c95964508a0ebb37aa4086dde48debb22771cd8cc4338226c",
 "runtime/src/zlib.tar.gz":"17e88863f3600672ab49182f217281b6fc4d3c762bde361935e436a95214d05c",
 "runtime/src/openssl.tar.gz":"ae5ca65c744cc402e49dadd6c2bce599cb6601687898bef79cc783f1ef801ece",
 "runtime/src/sqlite.tar.gz":"33b67f7b24829f36517922892089d0038c05f2a673b527f02be64552a5f2a1e4",
 "runtime/src/sqlite-header.tar.gz":"6791cbe6a8232acd046dca71e70f44a287620e68066e2897c79f91932e926e9d",
 "runtime/src/bzip.tar.gz":"db106b740252669664fd8f3a1c69fe7f689d5cd4b132f82ba82b9afba27627df",
 "runtime/src/xz.tar.gz":"65909aecb4a82556b19cead60ea6b10ae93332162ad2406f9639c10ac62d2ad1",
 "runtime/src/ffi.tar.gz":"828639972716ed18833df7b659b32060591fe0eb625a8d34078920d33c2dc867",
 "runtime/src/glvnd.tar.gz":"e31dd71441604cf7467397e740af8070caa84133b5ed71241d3d5ca84c950baf",
 "runtime/src/xorgproto.tar.gz":"78217ba3acd517ed5b12933ee24e5c41fb7409ced8e9b4c0fa7bf08464e6d675",
 "runtime/src/chromium-net.tar.gz":"cb742411df4f6ad5ebcfc67ab7248a144bd1978bb389e166bbf2aefc604f6e01"}
HISTORICAL_BINARY_SHA256={"python":"a3f18ede5c06a53eaee9386a5a921bd2e49efefeb5b55a79f3ba2f6396030a75","libcrypto":"4731c326145bf6dec2a050e56c606f890c9648d0de4939db8aa16253c410bbc8","libGL":"14b3bcd0640a8a4f87f8380736244b968e5127430a58496ab71437bb49c36d54","libGLX":"365ab24470015167a3d5e94cc67d44171f8e8078b1ecbf837ac37f265aee935f"}
NATIVE_PATHS={"python":"runtime/python312/bin/python3.12","libssl":"runtime/deps/lib64/libssl.so.3","libcrypto":"runtime/deps/lib64/libcrypto.so.3","sqlite":"runtime/deps/lib/libsqlite3.so.0","zlib":"runtime/deps/lib/libz.so.1","libGL":"runtime/deps/lib/libGL.so.1","libGLX":"runtime/deps/lib/libGLX.so.0","pth":"runtime/venv/lib/python3.12/site-packages/distutils-precedence.pth"}
VERSIONS={"cpython":"3.12.12","sqlite":"3.50.4","openssl":"3.0.20","zlib":"1.3.1","glvnd":"1.6.0","sqlite_source_id":"2025-07-30 19:33:53 4d8adfb30e03f9cf27f800a2c1ba3c48fb4ca1b08b0f5ed59a4d5ecbf45e20a3"}
PACKAGE_FREEZE_ENTRIES=123
PACKAGE_FREEZE_SHA256="75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597"
BUILD_TOOLS_FREEZE_SHA256="60a5bf7f3d0c5bace4d07a23c08c9d21c39782512d821e07b113bc17d6ec8dd2"
BUILD_TOOLS_REQUIREMENTS={'meson':'1.9.2','ninja':'1.13.0','pip':'23.0.1','pkgconf':'3.0.7.post0','pkgconfig':'1.5.5','setuptools':'66.1.1'}
PTH_SHA256="2638ce9e2500e572a5e0de7faed6661eb569d1b696fcba07b0dd223da5f5d224"
HEX64=re.compile(r"^[0-9a-f]{64}$")

def write_new(path:Path,data:bytes)->None:
 if path.exists() or path.is_symlink() or not path.parent.is_dir():raise ValueError('output must be new under existing evidence directory')
 st=path.parent.stat()
 if st.st_uid!=os.getuid() or stat.S_IMODE(st.st_mode)&0o077:raise ValueError('evidence output directory is not private')
 fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
 with os.fdopen(fd,'wb') as f:f.write(data);f.flush();os.fsync(f.fileno())
def sha(path:Path)->str:
 h=hashlib.sha256()
 with path.open('rb') as f:
  for b in iter(lambda:f.read(1<<20),b''): h.update(b)
 return h.hexdigest()
def strict_manifest(path:Path, expected:dict[str,str])->dict[str,str]:
 """Manifest format is `<64 lowercase hex><two spaces><safe relative path>`, exact set."""
 rows={}
 for no,line in enumerate(path.read_text(encoding='utf-8').splitlines(),1):
  if not line or line.startswith('#'): continue
  m=re.fullmatch(r'([0-9a-f]{64})  ([A-Za-z0-9._/-]+)',line)
  if not m: raise ValueError(f'malformed manifest row {no}')
  digest,name=m.groups(); p=Path(name)
  if p.is_absolute() or '..' in p.parts or name in rows: raise ValueError(f'duplicate/unsafe manifest path row {no}')
  rows[name]=digest
 if rows != expected: raise ValueError('manifest must contain exactly the immutable expected paths and hashes')
 return rows
def hash_tree(root:Path, expected:dict[str,str])->dict[str,str]:
 result={}
 for rel,digest in expected.items():
  p=root/rel
  if p.is_symlink() or not p.is_file(): raise ValueError(f'missing or symlink artifact: {rel}')
  actual=sha(p)
  if actual!=digest: raise ValueError(f'artifact digest mismatch: {rel}')
  result[rel]=actual
 return result
def git_id(repo:Path)->tuple[str,str]:
 h=subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD'],text=True).strip()
 t=subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD^{tree}'],text=True).strip()
 return h,t
def require_clean_candidate(repo:Path,head:str,tree:str)->None:
 if git_id(repo)!=(head,tree): raise ValueError('candidate HEAD/tree mismatch')
 if subprocess.check_output(['git','-C',str(repo),'status','--porcelain'],text=True): raise ValueError('candidate checkout is not clean')
def recipe_check(repo:Path)->dict[str,str]: return hash_tree(repo,RECIPE_SHA256)
def native_measure(root:Path)->dict[str,str]: return hash_tree(root,NATIVE_PATHS)
def verify_private_tree(path:Path, root:Path)->None:
 path=path.resolve(strict=True); root=root.resolve(strict=True)
 if not path.is_relative_to(root): raise ValueError('runtime/cache path escapes private runtime root')
 cur=path
 while cur!=root.parent:
  st=cur.lstat()
  if stat.S_ISLNK(st.st_mode) or st.st_uid!=os.getuid(): raise ValueError(f'unsafe ownership/symlink: {cur}')
  if cur.is_dir() and stat.S_IMODE(st.st_mode)&0o077: raise ValueError(f'non-private directory: {cur}')
  if cur==root: break
  cur=cur.parent

def historical_comparison(observed:dict[str,str])->dict[str,dict[str,str|bool]]:
 keys={'python':'runtime/python312/bin/python3.12','libcrypto':'runtime/deps/lib64/libcrypto.so.3','libGL':'runtime/deps/lib/libGL.so.1','libGLX':'runtime/deps/lib/libGLX.so.0'}
 return {k:{'historical_sha256':v,'observed_sha256':observed.get(p,''),'equal':observed.get(p)==v,'acceptance_gate':False} for k,(v,p) in ((k,(h,keys[k])) for k,h in HISTORICAL_BINARY_SHA256.items())}
def validate_record(record:object, *, mode:str, repo:Path, candidate_head:str, candidate_tree:str, runtime_root:Path, authority_key:Path|None=None)->dict:
 """Validate recorded evidence without executing the source-built interpreter."""
 if mode not in {'existing-integrity','source-built','historical-compare'}: raise ValueError('unknown mode')
 require_clean_candidate(repo,candidate_head,candidate_tree)
 recipes=recipe_check(repo)
 native=native_measure(runtime_root)
 if mode=='existing-integrity':
  if not isinstance(record,dict) or record.get('mode')!='existing-integrity' or record.get('native')!=native or record.get('qualification_status')!='CENTRAL_QUALIFIED': raise ValueError('existing-runtime baseline does not match a qualified remeasured identity')
  if authority_key is None:raise ValueError('Central verification key required for existing-runtime qualification record')
  signed=record.get('central_qualification_record')
  if not isinstance(signed,dict):raise ValueError('Central-qualified runtime record absent')
  signature=signed.get('hmac_sha256');payload={k:v for k,v in signed.items() if k!='hmac_sha256'}
  if not isinstance(signature,str) or not HEX64.fullmatch(signature):raise ValueError('qualified-runtime signature malformed')
  import hmac
  canonical=json.dumps(payload,sort_keys=True,separators=(',',':')).encode()
  if not hmac.compare_digest(signature,hmac.new(authority_key.read_bytes(),canonical,hashlib.sha256).hexdigest()):raise ValueError('existing-runtime qualification signature invalid')
  identity=hashlib.sha256(json.dumps(native,sort_keys=True,separators=(',',':')).encode()).hexdigest()
  if payload.get('schema')!='cp01b-qualified-runtime-baseline-v1' or payload.get('runtime_native_sha256')!=native or payload.get('runtime_identity_sha256')!=identity:raise ValueError('signed existing-runtime baseline does not bind actual native identities')
 elif mode=='source-built':
  if not isinstance(record,dict): raise ValueError('source-build evidence object required')
  required=('attempt_id','attempt_root','evidence_root','attempt_marker_path','build_permit_path','authority_key','archive_root','archive_manifest_path','build_log_path','build_exit_path','build_tools_freeze_path','runtime_freeze_path','startup_report_path','linkage_report_path','runtime_probe_path','compiler_report_path','source_head','source_tree','recipe_sha256','archive_manifest_sha256','build_log_sha256','build_exit','compiler_identity','build_tools_freeze_sha256','runtime_observations','linkage','startup','package_freeze_entries','package_freeze_sha256','pth_sha256')
  missing=[k for k in required if k not in record]
  if missing: raise ValueError('missing source-build evidence: '+','.join(missing))
  if (record['source_head'],record['source_tree'])!=(candidate_head,candidate_tree): raise ValueError('build source identity mismatch')
  if record['recipe_sha256']!=recipes: raise ValueError('actual candidate recipe identities mismatch')
  attempt=Path(record['attempt_root']).resolve(strict=True); ev=Path(record['evidence_root']).resolve(strict=True); archive_root=Path(record['archive_root']).resolve(strict=True)
  verify_private_tree(ev,attempt); verify_private_tree(archive_root,attempt)
  marker_path=Path(record['attempt_marker_path']).resolve(strict=True);verify_private_tree(marker_path,attempt)
  marker=json.loads(marker_path.read_text())
  if marker.get('attempt_id')!=record['attempt_id'] or marker.get('candidate_head')!=candidate_head or marker.get('candidate_tree')!=candidate_tree or marker.get('dispatch_count')!=1:raise ValueError('attempt marker/source identity/one-dispatch mismatch')
  permit_path=Path(record['build_permit_path']).resolve(strict=True);verify_private_tree(permit_path,attempt)
  permit=json.loads(permit_path.read_text());sig=permit.pop('hmac_sha256',None);key=Path(record['authority_key'])
  if key.is_symlink() or key.stat().st_uid!=os.getuid() or stat.S_IMODE(key.stat().st_mode)&0o077:raise ValueError('Central authority verification key unsafe')
  canonical=json.dumps(permit,sort_keys=True,separators=(',',':')).encode()
  import hmac
  if not isinstance(sig,str) or not hmac.compare_digest(sig,hmac.new(key.read_bytes(),canonical,hashlib.sha256).hexdigest()):raise ValueError('build permit signature invalid')
  if permit.get('scope')!='RUNTIME_BUILD' or permit.get('attempt_id')!=record['attempt_id'] or permit.get('candidate_head')!=candidate_head or permit.get('candidate_tree')!=candidate_tree or permit.get('attempt_root')!=str(attempt) or permit.get('single_attempt') is not True:raise ValueError('build permit binding invalid')
  manifest=Path(record['archive_manifest_path']).resolve(strict=True); strict_manifest(manifest,ARCHIVES); hash_tree(archive_root,ARCHIVES)
  if permit.get('archive_manifest_sha256')!=sha(manifest) or permit.get('recipe_sha256')!=recipes:raise ValueError('build permit does not bind exact archive/recipe pins')
  if sha(manifest)!=record['archive_manifest_sha256']: raise ValueError('archive manifest digest differs from measured manifest bytes')
  def evid_file(key):
   q=Path(record[key]).resolve(strict=True); verify_private_tree(q,attempt); return q
  log=evid_file('build_log_path'); exitp=evid_file('build_exit_path'); tools=evid_file('build_tools_freeze_path'); freeze=evid_file('runtime_freeze_path')
  startup_file=evid_file('startup_report_path'); linkage_file=evid_file('linkage_report_path'); probe_file=evid_file('runtime_probe_path'); compiler_file=evid_file('compiler_report_path')
  if exitp.read_text().strip()!='0' or record['build_exit']!=0: raise ValueError('actual build process exit missing/nonzero')
  if sha(log)!=record['build_log_sha256'] or not log.stat().st_size: raise ValueError('complete measured build transcript missing/hash mismatch')
  if sha(tools)!=BUILD_TOOLS_FREEZE_SHA256 or sha(tools)!=record['build_tools_freeze_sha256'] or permit.get('build_tools_freeze_sha256')!=sha(tools): raise ValueError('actual build-tools freeze differs from required identity or Central permit')
  if sha(freeze)!=PACKAGE_FREEZE_SHA256 or len(freeze.read_text().splitlines())!=PACKAGE_FREEZE_ENTRIES: raise ValueError('actual live package freeze differs from required count/hash')
  if record['package_freeze_entries']!=PACKAGE_FREEZE_ENTRIES or record['package_freeze_sha256']!=sha(freeze): raise ValueError('package freeze evidence fields mismatch actual file')
  if record['pth_sha256']!=PTH_SHA256 or native.get(NATIVE_PATHS['pth'])!=PTH_SHA256: raise ValueError('.pth bytes/hash differ from immutable approved identity')
  compiler=json.loads(compiler_file.read_text())
  if not isinstance(compiler,dict) or compiler.get('schema')!='cp01b-r4-build-tool-identities-v1' or not compiler.get('tools',{}).get('gcc',{}).get('output','').strip() or not compiler.get('tools',{}).get('make',{}).get('output','').strip(): raise ValueError('actual compiler/build-tool identity transcript incomplete')
  if record['compiler_identity']!=sha(compiler_file): raise ValueError('compiler identity digest not recomputed from transcript')
  obs=json.loads(probe_file.read_text())
  if not isinstance(obs,dict) or obs.get('scope')!='QUALIFIED_RUNTIME_PROBE' or obs.get('status')!='PASS' or any(obs.get(k)!=v for k,v in VERSIONS.items()) or obs.get('glvnd_source_archive_sha256')!=ARCHIVES['runtime/src/glvnd.tar.gz']: raise ValueError('live runtime/source-attributed version/source-ID observations mismatch')
  if any(type(obs.get(k)) is not int or obs[k]!=0 for k in ('base_python_exit','venv_python_exit','pip_check_exit','pip_freeze_exit','dependency_import_exit')): raise ValueError('runtime probe process exits missing/nonzero')
  if record['runtime_observations']!= {k:obs.get(k) for k in VERSIONS}: raise ValueError('summary differs from actual runtime probe')
  startup=json.loads(startup_file.read_text()); linkage=json.loads(linkage_file.read_text())
  if startup.get('status')!='PASS' or startup.get('suppressed_probe_exit')!=0 or startup.get('controlled_site_activation')!='PASS' or startup.get('pth_sha256')!=PTH_SHA256: raise ValueError('controlled startup report invalid')
  if record['startup']!={'suppressed_probe':'PASS','controlled_site_activation':'PASS','loader_path_prelaunch':'PASS'}: raise ValueError('startup summary mismatch')
  if linkage.get('status')!='PASS' or linkage.get('architecture')!='ELF64 x86-64' or linkage.get('sonames_pass') is not True or linkage.get('private_dependencies_pass') is not True: raise ValueError('ELF/SONAME/private linkage report invalid')
  from .linkage import inspect as inspect_linkage
  actual_linkage=inspect_linkage(attempt)
  if linkage!=actual_linkage: raise ValueError('linkage report differs from independently recomputed ELF/SONAME/NEEDED/RUNPATH identities')
  if record['linkage']!=linkage: raise ValueError('linkage summary differs from measured report')
  # Candidate native bytes are measured and frozen only after every source/build/runtime gate above passes.
 elif mode=='historical-compare':
  pass
 native_after=native_measure(runtime_root)
 if native_after!=native:raise ValueError('pre/post qualified artifact identity changed during qualification')
 identity=hashlib.sha256(json.dumps(native,sort_keys=True,separators=(',',':')).encode()).hexdigest()
 status={'existing-integrity':'EXISTING_RUNTIME_INTEGRITY_PASS','source-built':'SOURCE_BUILT_RUNTIME_QUALIFICATION_PASS','historical-compare':'COMPARISON_ONLY_NOT_QUALIFICATION'}[mode]
 return {'mode':mode,'candidate_head':candidate_head,'candidate_tree':candidate_tree,'recipes':recipes,'native_before':native,'native_after':native_after,'runtime_identity_sha256':identity,'historical_comparison':historical_comparison(native),'historical_binary_equivalence':'NOT_ESTABLISHED','status':status}
def main(argv=None)->int:
 p=argparse.ArgumentParser(); p.add_argument('mode',choices=['existing-integrity','source-built','historical-compare']); p.add_argument('--repo',required=True,type=Path); p.add_argument('--head',required=True); p.add_argument('--tree',required=True); p.add_argument('--runtime-root',required=True,type=Path); p.add_argument('--evidence',type=Path); p.add_argument('--authority-key',type=Path); p.add_argument('--out',type=Path,required=True)
 a=p.parse_args(argv)
 try:
  record=json.loads(a.evidence.read_text()) if a.evidence else None
  result=validate_record(record,mode=a.mode,repo=a.repo.resolve(strict=True),candidate_head=a.head,candidate_tree=a.tree,runtime_root=a.runtime_root.resolve(strict=True),authority_key=a.authority_key)
  if a.mode=='historical-compare': result['status']='COMPARISON_ONLY_NOT_QUALIFICATION'
  elif a.mode=='source-built': result['status']='SOURCE_BUILT_RUNTIME_QUALIFICATION_PASS'
  else: result['status']='EXISTING_RUNTIME_IDENTITY_REMEASURED'
  write_new(a.out,(json.dumps(result,sort_keys=True,indent=2)+'\n').encode())
  print(result['status']); return 0
 except Exception as e:
  print(json.dumps({'status':'BLOCKED','error':f'{type(e).__name__}: {e}'})); return 1
if __name__=='__main__': raise SystemExit(main())
