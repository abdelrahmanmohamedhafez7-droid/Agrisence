"""Corrected native identity measurement and fail-closed candidate primitives.

Root contract: every native relative path is rooted at the private attempt root;
therefore the attempt's runtime tree is ``attempt_root / 'runtime'``.  Native
identity has one schema everywhere: ``logical artifact key -> SHA-256 of bytes``.
Relative paths are separate metadata and are never treated as expected digests.
"""
from __future__ import annotations
import hashlib, json, os, re, stat, subprocess
from dataclasses import dataclass
from pathlib import Path

NATIVE_IDENTITY_SCHEMA = 'cp01b-r1-native-logical-map-v1'
NATIVE_PATHS = {
 'python':'runtime/python312/bin/python3.12',
 'libssl':'runtime/deps/lib64/libssl.so.3',
 'libcrypto':'runtime/deps/lib64/libcrypto.so.3',
 'sqlite':'runtime/deps/lib/libsqlite3.so.0',
 'zlib':'runtime/deps/lib/libz.so.1',
 'libGL':'runtime/deps/lib/libGL.so.1',
 'libGLX':'runtime/deps/lib/libGLX.so.0',
}
SONAME_PREFIX = {'libssl':'libssl.so.3','libcrypto':'libcrypto.so.3','sqlite':'libsqlite3.so.0','zlib':'libz.so.1','libGL':'libGL.so.1','libGLX':'libGLX.so.0'}
HOST_LIBRARY_LINKS = {
 'runtime/deps/lib/liblzma.so':'/usr/lib/x86_64-linux-gnu/liblzma.so.5',
 'runtime/deps/lib/libffi.so':'/usr/lib/x86_64-linux-gnu/libffi.so.8',
 'runtime/deps/lib/libX11.so':'/usr/lib/x86_64-linux-gnu/libX11.so.6',
 'runtime/deps/lib/libXext.so':'/usr/lib/x86_64-linux-gnu/libXext.so.6',
}
HISTORICAL_BINARY_SHA256 = {
 'python':'a3f18ede5c06a53eaee9386a5a921bd2e49efefeb5b55a79f3ba2f6396030a75',
 'libcrypto':'4731c326145bf6dec2a050e56c606f890c9648d0de4939db8aa16253c410bbc8',
 'libGL':'14b3bcd0640a8a4f87f8380736244b968e5127430a58496ab71437bb49c36d54',
 'libGLX':'365ab24470015167a3d5e94cc67d44171f8e8078b1ecbf837ac37f265aee935f',
}
ARCHIVE_SHA256 = {
 'runtime/cpython-3.12.12.tar.gz':'75fb57ada69fbd9c95964508a0ebb37aa4086dde48debb22771cd8cc4338226c',
 'runtime/src/zlib.tar.gz':'17e88863f3600672ab49182f217281b6fc4d3c762bde361935e436a95214d05c',
 'runtime/src/openssl.tar.gz':'ae5ca65c744cc402e49dadd6c2bce599cb6601687898bef79cc783f1ef801ece',
 'runtime/src/sqlite.tar.gz':'33b67f7b24829f36517922892089d0038c05f2a673b527f02be64552a5f2a1e4',
 'runtime/src/sqlite-header.tar.gz':'6791cbe6a8232acd046dca71e70f44a287620e68066e2897c79f91932e926e9d',
 'runtime/src/bzip.tar.gz':'db106b740252669664fd8f3a1c69fe7f689d5cd4b132f82ba82b9afba27627df',
 'runtime/src/xz.tar.gz':'65909aecb4a82556b19cead60ea6b10ae93332162ad2406f9639c10ac62d2ad1',
 'runtime/src/ffi.tar.gz':'828639972716ed18833df7b659b32060591fe0eb625a8d34078920d33c2dc867',
 'runtime/src/glvnd.tar.gz':'e31dd71441604cf7467397e740af8070caa84133b5ed71241d3d5ca84c950baf',
 'runtime/src/xorgproto.tar.gz':'78217ba3acd517ed5b12933ee24e5c41fb7409ced8e9b4c0fa7bf08464e6d675',
 'runtime/src/chromium-net.tar.gz':'cb742411df4f6ad5ebcfc67ab7248a144bd1978bb389e166bbf2aefc604f6e01',
}
RECIPE_SHA256 = {
 'scripts/f02_b3_2_runtime/runtime.sh':'fa6aa4f7c9b0fe81641cf4300f765d3b71eedf307dab1a0a294bd52092ece2bd',
 'scripts/f02_b3_2_runtime/build-native.sh':'319ba07cea150feecd85129b1035649fd90eac4b16afd67f712f5ad12aa700b1',
 'scripts/f02_b3_2_runtime/build-python.sh':'5bbbff615e948bc33c2f0136c1c5000cc873cb49f60277faa1724aea9b5d0543',
 'scripts/f02_b3_2_runtime/build-gl.sh':'70e433da2cd1735835e385bb9afab96b2546c48494fb78101a62992a34aa799d',
}
BUILD_TOOLS_FREEZE_SHA256='60a5bf7f3d0c5bace4d07a23c08c9d21c39782512d821e07b113bc17d6ec8dd2'
BUILD_TOOLS_REQUIREMENTS={'meson':'1.9.2','ninja':'1.13.0','pip':'23.0.1','pkgconf':'3.0.7.post0','pkgconfig':'1.5.5','setuptools':'66.1.1'}
PACKAGE_FREEZE_ENTRIES=123
PACKAGE_FREEZE_SHA256='75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597'
PTH_SHA256='2638ce9e2500e572a5e0de7faed6661eb569d1b696fcba07b0dd223da5f5d224'
RUNTIME_PINNED_FILES={'runtime/venv/lib/python3.12/site-packages/distutils-precedence.pth':PTH_SHA256}
HEX64=re.compile(r'^[0-9a-f]{64}$')
HEX40=re.compile(r'^[0-9a-f]{40}$')

@dataclass(frozen=True)
class AttemptContract:
 """Expected root identity delivered by the trusted outer execution boundary."""
 attempt_root:Path
 attempt_id:str
 candidate_head:str
 candidate_tree:str
 runtime_relative_path:str='runtime'


def validate_attempt_contract(attempt_root:Path,contract:AttemptContract)->Path:
 root=_attempt_root(attempt_root)
 if not isinstance(contract,AttemptContract):raise ValueError('trusted outer attempt contract required')
 if Path(contract.attempt_root)!=root:raise ValueError('attempt root does not match trusted outer contract')
 if contract.runtime_relative_path!='runtime':raise ValueError('runtime root contract is exactly attempt_root/runtime')
 if not isinstance(contract.attempt_id,str) or not contract.attempt_id:raise ValueError('trusted attempt id missing')
 if not HEX40.fullmatch(contract.candidate_head) or not HEX40.fullmatch(contract.candidate_tree):raise ValueError('candidate commit/tree identity malformed')
 marker=root/'.cp01b-attempt.json'
 try:st=marker.lstat()
 except OSError as exc:raise ValueError('attempt marker absent') from exc
 if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or stat.S_IMODE(st.st_mode)!=0o600:raise ValueError('attempt marker must be owner-only regular file')
 try:record=json.loads(marker.read_text(encoding='utf-8'))
 except Exception as exc:raise ValueError('attempt marker malformed') from exc
 expected={'schema':'cp01b-r1-attempt-v1','attempt_id':contract.attempt_id,'candidate_head':contract.candidate_head,'candidate_tree':contract.candidate_tree,'runtime_relative_path':'runtime'}
 if record!=expected:raise ValueError('attempt marker identity differs from trusted outer contract')
 runtime=root/'runtime'
 try:rst=runtime.lstat()
 except OSError as exc:raise ValueError('attempt runtime root absent') from exc
 if stat.S_ISLNK(rst.st_mode) or not stat.S_ISDIR(rst.st_mode) or rst.st_uid!=os.getuid() or stat.S_IMODE(rst.st_mode)!=0o700:raise ValueError('runtime root must be owner-only mode 0700 directory')
 return root

def _approved_soname_target(key:str,target:Path)->bool:
 prefix=SONAME_PREFIX.get(key)
 return bool(prefix and target.name.startswith(prefix+'.') and re.fullmatch(re.escape(prefix)+r'\.\d+(?:\.\d+)*',target.name))

def sha256_file(path:Path)->str:
 h=hashlib.sha256()
 with path.open('rb') as stream:
  for chunk in iter(lambda:stream.read(1024*1024),b''):h.update(chunk)
 return h.hexdigest()

def _attempt_root(root:Path)->Path:
 raw=Path(root)
 if not raw.is_absolute() or raw.is_symlink() or raw.resolve(strict=True)!=raw:raise ValueError('attempt root must be canonical absolute non-symlink')
 st=raw.stat()
 if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.getuid() or stat.S_IMODE(st.st_mode)!=0o700:raise ValueError('attempt root must be owner-only mode 0700')
 return raw

def _walk_private(root:Path, relative:str)->tuple[Path,list[str]]:
 root=_attempt_root(root)
 rel=Path(relative)
 if rel.is_absolute() or not rel.parts or '..' in rel.parts:raise ValueError('artifact path must be safe relative path')
 pending=list(rel.parts);current=root;links=[];seen=set();count=0
 while pending:
  part=pending.pop(0);candidate=current/part
  try:st=candidate.lstat()
  except OSError as exc:raise ValueError(f'artifact component missing: {candidate}') from exc
  if stat.S_ISLNK(st.st_mode):
   count+=1
   if count>32 or str(candidate) in seen:raise ValueError('symlink loop or excessive chain')
   seen.add(str(candidate));target=os.readlink(candidate)
   target_path=Path(target) if Path(target).is_absolute() else candidate.parent/target
   target_path=Path(os.path.normpath(str(target_path)))
   if not target_path.is_relative_to(root):raise ValueError(f'symlink escapes private attempt: {candidate} -> {target}')
   links.append(f'{candidate.relative_to(root)} -> {target_path.relative_to(root)}')
   pending=list(target_path.relative_to(root).parts)+pending;current=root
   continue
  if st.st_uid!=os.getuid():raise ValueError(f'artifact ownership mismatch: {candidate}')
  if pending:
   if not stat.S_ISDIR(st.st_mode) or stat.S_IMODE(st.st_mode)&0o077:raise ValueError(f'non-private/non-directory component: {candidate}')
  elif not stat.S_ISREG(st.st_mode):raise ValueError(f'artifact is not a regular file: {candidate}')
  current=candidate
 return current,links

def native_paths(root:Path,contract:AttemptContract)->dict[str,str]:
 """Return logical artifact keys to measured resolved paths (attempt-root based)."""
 root=validate_attempt_contract(root,contract);paths={};runtime=(root/'runtime')
 for key,rel in NATIVE_PATHS.items():
  resolved,links=_walk_private(Path(root),rel)
  if links and key in SONAME_PREFIX:
   source=Path(rel)
   if len(links)!=1 or source.parent!=Path(links[0].split(' -> ',1)[0]).parent:
    raise ValueError(f'{key}: native link must be a direct sibling SONAME link')
   target=Path(links[0].split(' -> ',1)[1])
   if target.parent!=source.parent or not _approved_soname_target(key,target):
    raise ValueError(f'{key}: unapproved versioned SONAME link target {target}')
  elif links:
   raise ValueError(f'{key}: symlink not approved for this native artifact')
  if not resolved.is_relative_to(runtime):raise ValueError(f'{key}: artifact resolved outside runtime child')
  paths[key]=str(resolved.relative_to(Path(root)))
 return paths

def native_measure(attempt_root:Path,contract:AttemptContract)->dict[str,str]:
 """Measure actual bytes; result keys are logical identifiers, never paths/pins."""
 root=validate_attempt_contract(attempt_root,contract);identity={}
 for key,relative in NATIVE_PATHS.items():
  resolved,links=_walk_private(root,relative)
  if links:
   if key not in SONAME_PREFIX or len(links)!=1:raise ValueError(f'{key}: native symlink chain not source-policy compatible')
   target=Path(links[0].split(' -> ',1)[1])
   if target.parent!=Path(relative).parent or not _approved_soname_target(key,target):raise ValueError(f'{key}: unapproved versioned SONAME link target')
  if not resolved.is_relative_to(root/'runtime'):raise ValueError(f'{key}: resolved file escapes attempt runtime')
  identity[key]=sha256_file(resolved)
 return verify_native_identity(identity)

def verify_native_identity(identity:object, expected:dict[str,str]|None=None)->dict[str,str]:
 if not isinstance(identity,dict) or set(identity)!=set(NATIVE_PATHS):raise ValueError('native identity must contain exactly the logical artifact keys')
 result={}
 for key in NATIVE_PATHS:
  value=identity[key]
  if not isinstance(value,str) or not HEX64.fullmatch(value):raise ValueError(f'malformed native digest for {key}')
  result[key]=value
 if expected is not None:
  exp=verify_native_identity(expected)
  if result!=exp:raise ValueError('native artifact identity differs from required measured candidate')
 return result

def native_identity_record(attempt_root:Path,contract:AttemptContract)->dict:
 ident=native_measure(attempt_root,contract)
 return {'schema':NATIVE_IDENTITY_SCHEMA,'attempt_root':str(validate_attempt_contract(attempt_root,contract)),'attempt_id':contract.attempt_id,'candidate_head':contract.candidate_head,'candidate_tree':contract.candidate_tree,'runtime_relative_path':contract.runtime_relative_path,'artifacts':ident,'identity_sha256':native_identity_sha256(ident),'resolved_paths':native_paths(attempt_root,contract)}

def native_identity_sha256(identity:dict[str,str])->str:
 checked=verify_native_identity(identity)
 payload={'schema':NATIVE_IDENTITY_SCHEMA,'artifacts':checked}
 return hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def validate_venv_interpreter(attempt_root:Path,contract:AttemptContract)->dict:
 root=validate_attempt_contract(attempt_root,contract);runtime=root/'runtime';base,_=_walk_private(root,NATIVE_PATHS['python'])
 venv=runtime/'venv/bin/python'
 try:st=venv.lstat()
 except OSError as exc:raise ValueError('venv interpreter absent') from exc
 if stat.S_ISLNK(st.st_mode):
  resolved,chain=_walk_private(root,'runtime/venv/bin/python')
  if resolved!=base:raise ValueError('venv interpreter symlink does not resolve exactly to candidate base interpreter')
  return {'kind':'symlink-to-base','resolved_relative_path':str(resolved.relative_to(root)),'chain':chain,'sha256':sha256_file(resolved)}
 if not stat.S_ISREG(st.st_mode) or not (st.st_mode & 0o111):raise ValueError('venv interpreter must be executable regular copy or approved symlink')
 got=sha256_file(venv);want=sha256_file(base)
 if got!=want:raise ValueError('venv interpreter executable bytes differ from candidate base interpreter')
 return {'kind':'exact-byte-copy','resolved_relative_path':str(venv.relative_to(root)),'chain':[],'sha256':got}

def verify_pinned_files(root:Path,pins:dict[str,str])->dict[str,str]:
 """Verify immutable relative-path pins separately from native measurement."""
 root=Path(root).resolve(strict=True);out={}
 for relative,digest in pins.items():
  if not isinstance(digest,str) or not HEX64.fullmatch(digest):raise ValueError('malformed immutable pin: '+relative)
  p=root/relative
  if p.is_symlink() or not p.is_file():raise ValueError('missing/symlink pinned file: '+relative)
  actual=sha256_file(p)
  if actual!=digest:raise ValueError('pinned file digest mismatch: '+relative)
  out[relative]=actual
 return out

def verify_attempt_runtime_pins(attempt_root:Path,contract:AttemptContract)->dict[str,str]:
 root=validate_attempt_contract(attempt_root,contract)
 return verify_pinned_files(root,RUNTIME_PINNED_FILES)

def recipe_check(integration_root:Path)->dict[str,str]:return verify_pinned_files(integration_root,RECIPE_SHA256)
def archive_check(archive_root:Path)->dict[str,str]:return verify_pinned_files(archive_root,ARCHIVE_SHA256)

def historical_comparison(identity:dict[str,str])->dict[str,dict[str,str|bool]]:
 observed=verify_native_identity(identity);mapping={'python':'python','libcrypto':'libcrypto','libGL':'libGL','libGLX':'libGLX'}
 return {key:{'historical_sha256':expected,'observed_sha256':observed[mapping[key]],'equal':observed[mapping[key]]==expected,'acceptance_gate':False} for key,expected in HISTORICAL_BINARY_SHA256.items()}

def git_identity(repo:Path)->tuple[str,str]:
 head=subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD'],text=True).strip();tree=subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD^{tree}'],text=True).strip();return head,tree

def require_clean_candidate(repo:Path,head:str,tree:str)->None:
 actual=git_identity(repo)
 if actual!=(head,tree):raise ValueError('candidate HEAD/tree mismatch')
 if subprocess.check_output(['git','-C',str(repo),'status','--porcelain'],text=True):raise ValueError('candidate checkout not clean')

def verify_host_link(attempt_root:Path,relative:str)->dict:
 """Allow only the four exact host links specified by the reviewed build shell recipes."""
 expected=HOST_LIBRARY_LINKS.get(relative)
 if expected is None:raise ValueError('host library link is not on the reviewed build recipe allowlist')
 root=_attempt_root(attempt_root);link=root/relative
 if not link.is_symlink():raise ValueError('reviewed host link is absent or not a symlink')
 raw=os.readlink(link);target=Path(raw) if Path(raw).is_absolute() else link.parent/raw
 resolved=target.resolve(strict=True)
 if str(resolved)!=expected:raise ValueError('host library link target differs from reviewed recipe')
 st=resolved.stat()
 if not stat.S_ISREG(st.st_mode):raise ValueError('host library target is not regular file')
 return {'link':relative,'target':str(resolved),'sha256':sha256_file(resolved),'scope':'REVIEWED_HOST_LINK_EXCEPTION'}
