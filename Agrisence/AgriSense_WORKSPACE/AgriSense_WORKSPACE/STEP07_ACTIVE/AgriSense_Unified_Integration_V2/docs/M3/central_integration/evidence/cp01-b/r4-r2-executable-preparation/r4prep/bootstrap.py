"""One-attempt source bootstrap. Default path validates only; build requires signed permit."""
from __future__ import annotations
import argparse, hashlib, hmac, json, os, re, shutil, stat, subprocess, tempfile, time
from pathlib import Path
from .qualification import ARCHIVES, RECIPE_SHA256, BUILD_TOOLS_FREEZE_SHA256, BUILD_TOOLS_REQUIREMENTS, strict_manifest, hash_tree, require_clean_candidate, runtime_build_command, verify_private_tree, sha

HEX64=re.compile(r'^[0-9a-f]{64}$')

def private_dir(p:Path, *, must_not_exist=False)->None:
 if p.is_symlink(): raise ValueError('attempt path must not be a symlink')
 if must_not_exist:
  if p.exists(): raise ValueError('attempt root exists; refusing reuse/overwrite')
  return
 s=p.stat()
 if not p.is_dir() or s.st_uid!=os.getuid() or stat.S_IMODE(s.st_mode)!=0o700: raise ValueError('root must be owned and mode 0700')
 if p.resolve(strict=True)!=p: raise ValueError('root must be canonical real path')

def validate_build_tools(tools_root:Path,freeze:Path)->dict:
 tools_root=tools_root.resolve(strict=True); private_dir(tools_root)
 if freeze.is_symlink() or not freeze.is_file() or freeze.stat().st_uid!=os.getuid() or hashlib.sha256(freeze.read_bytes()).hexdigest()!=BUILD_TOOLS_FREEZE_SHA256:raise ValueError('pinned build-tools freeze identity mismatch')
 rows={}
 for line in freeze.read_text().splitlines():
  if not line.strip():continue
  if '==' not in line:raise ValueError('malformed build-tools freeze line')
  name,version=line.strip().split('==',1);rows[name.lower()]=version
 if rows!=BUILD_TOOLS_REQUIREMENTS:raise ValueError('build-tools inventory differs from exact required package versions')
 for exe in ('python','meson','ninja','pkg-config','pkgconf'):
  p=tools_root/'bin'/exe
  if not p.is_file() or p.is_symlink():raise ValueError('required pinned build executable missing/unsafe: '+exe)
 return {'root':str(tools_root),'freeze_sha256':sha(freeze),'requirements':rows}
def validate_inputs(repo:Path, head:str, tree:str, archive_root:Path, manifest:Path, tools_root:Path, tools_freeze:Path)->dict:
 require_clean_candidate(repo,head,tree)
 branch=subprocess.check_output(['git','-C',str(repo),'branch','--show-current'],text=True).strip()
 if branch!='arena/b7904c38-agrisence':raise ValueError('build candidate is not on the authorized Central branch')
 recipe=hash_tree(repo,RECIPE_SHA256)
 if archive_root.is_symlink() or archive_root.stat().st_uid!=os.getuid() or stat.S_IMODE(archive_root.stat().st_mode)!=0o700:raise ValueError('archive root must be private, owned and mode 0700')
 verify_private_tree(archive_root,archive_root)
 if manifest.is_symlink() or not manifest.is_file(): raise ValueError('manifest must be a regular non-symlink file')
 rows=strict_manifest(manifest,ARCHIVES)
 for rel in ARCHIVES:verify_private_tree(archive_root/rel,archive_root)
 archives=hash_tree(archive_root,ARCHIVES)
 for rel in ARCHIVES:
  p=archive_root/rel;st=p.stat()
  if st.st_uid!=os.getuid() or stat.S_IMODE(st.st_mode)&0o077:raise ValueError('source archive must be owner-only: '+rel)
 tools=validate_build_tools(tools_root,tools_freeze)
 return {'candidate_head':head,'candidate_tree':tree,'recipe_sha256':recipe,'archives':archives,'manifest_sha256':hashlib.sha256(manifest.read_bytes()).hexdigest(),'build_tools':tools}

def permit_valid(path:Path,key_path:Path,expected:dict,root:Path)->dict:
 if key_path.is_symlink() or path.is_symlink() or path.resolve(strict=True)!=path: raise ValueError('permit/key symlink or noncanonical permit path forbidden')
 ks=key_path.stat();ps=path.stat()
 if ks.st_uid!=os.getuid() or stat.S_IMODE(ks.st_mode)&0o077: raise ValueError('permit key must be private')
 if ps.st_uid!=os.getuid() or stat.S_IMODE(ps.st_mode)&0o077 or not stat.S_ISREG(ps.st_mode):raise ValueError('Central build permit must be a private regular owner file')
 if root.resolve(strict=False)!=root:raise ValueError('attempt root must be canonical absolute path')
 payload=json.loads(path.read_text()); signature=payload.pop('hmac_sha256',None)
 key=key_path.read_bytes()
 canonical=json.dumps(payload,sort_keys=True,separators=(',',':')).encode()
 if not isinstance(signature,str) or not hmac.compare_digest(signature,hmac.new(key,canonical,hashlib.sha256).hexdigest()): raise ValueError('Central permit signature invalid')
 for k,v in expected.items():
  if payload.get(k)!=v: raise ValueError(f'permit binding mismatch: {k}')
 if payload.get('scope')!='RUNTIME_BUILD' or payload.get('single_attempt') is not True: raise ValueError('permit scope/attempt count invalid')
 if payload.get('attempt_root')!=str(root): raise ValueError('permit attempt root mismatch')
 if not HEX64.fullmatch(str(payload.get('nonce',''))): raise ValueError('permit nonce malformed')
 now=time.time_ns()
 if type(payload.get('created_ns')) is not int or type(payload.get('expires_ns')) is not int or payload['created_ns']>now or payload['expires_ns']<=now:raise ValueError('permit stale or future dated')
 if not isinstance(payload.get('attempt_id'),str) or not payload['attempt_id'].strip():raise ValueError('permit attempt identity absent')
 return payload

def append_event(path:Path, obj:dict)->None:
 data=(json.dumps(obj,sort_keys=True)+'\n').encode()
 fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_APPEND,0o600)
 with os.fdopen(fd,'ab') as f: f.write(data); f.flush(); os.fsync(f.fileno())

def consume_build_attempt_once(parent:Path,root:Path,permit:dict,permit_path:Path)->Path:
 private_dir(parent)
 if root.parent!=parent or root.exists() or root.is_symlink() or root.resolve(strict=False)!=root:raise ValueError('attempt root must be new/canonical under the private parent')
 if not HEX64.fullmatch(str(permit.get('nonce',''))):raise ValueError('build attempt nonce malformed')
 nonce_id=hashlib.sha256(permit['nonce'].encode()).hexdigest();consumed=parent/('.consumed-r4-build-'+nonce_id)
 fd=os.open(consumed,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
 with os.fdopen(fd,'wb') as f:
  f.write((json.dumps({'attempt_id':permit['attempt_id'],'attempt_root':str(root),'permit_sha256':sha(permit_path),'consumed_ns':time.time_ns()},sort_keys=True)+'\n').encode());f.flush();os.fsync(f.fileno())
 return consumed

def execute(args)->int:
 for label,path in (('repo',args.repo),('archives',args.archive_root),('manifest',args.manifest),('build-tools',args.build_tools_root),('build-tools-freeze',args.build_tools_freeze)):
  if path.is_symlink() or path.resolve(strict=True)!=path:raise ValueError(label+' path must be canonical and non-symlink')
 repo=args.repo.resolve(strict=True); root=args.attempt_root
 if root.is_symlink() or root.exists(): raise ValueError('attempt root already exists or is symlink; no overwrite/retry')
 if root.resolve(strict=False)!=root: raise ValueError('attempt root must be canonical absolute path')
 if not root.parent.is_dir(): raise ValueError('attempt parent must already exist as private directory')
 private_dir(root.parent)
 measured=validate_inputs(repo,args.head,args.tree,args.archive_root.resolve(strict=True),args.manifest.resolve(strict=True),args.build_tools_root,args.build_tools_freeze.resolve(strict=True))
 if not args.execute:
  print(json.dumps({'status':'VALIDATION_ONLY_BUILD_DEFAULT_DENY','measured':measured},sort_keys=True)); return 0
 if not args.permit or not args.key: raise ValueError('--execute requires Central-signed one-attempt permit and private key file')
 permit=permit_valid(args.permit,args.key,{'candidate_head':args.head,'candidate_tree':args.tree,'archive_manifest_sha256':measured['manifest_sha256'],'recipe_sha256':measured['recipe_sha256'],'build_tools_freeze_sha256':measured['build_tools']['freeze_sha256']},root)
 consume_build_attempt_once(root.parent,root,permit,args.permit)
 # Create exclusive root only after every static gate and authenticated permit passes.
 root.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
 root.mkdir(mode=0o700)
 if root.stat().st_uid!=os.getuid() or stat.S_IMODE(root.stat().st_mode)!=0o700: raise ValueError('new attempt root failed private-mode check')
 evidence=root/'evidence'; evidence.mkdir(mode=0o700)
 marker={'attempt_id':permit.get('attempt_id'),'attempt_root':str(root),'nonce_sha256':hashlib.sha256(permit['nonce'].encode()).hexdigest(),'candidate_head':args.head,'candidate_tree':args.tree,'archive_manifest_sha256':measured['manifest_sha256'],'recipe_sha256':measured['recipe_sha256'],'started_ns':time.time_ns(),'dispatch_count':1}
 # Durable intent and source identities are written before dispatch.
 marker_path=evidence/'attempt-marker.json'
 with marker_path.open('xb') as f:f.write((json.dumps(marker,sort_keys=True,indent=2)+'\n').encode());f.flush();os.fsync(f.fileno())
 os.chmod(marker_path,0o600)
 shutil.copyfile(args.permit,evidence/'build-permit.json');os.chmod(evidence/'build-permit.json',0o600)
 shutil.copyfile(args.manifest,evidence/'source-archives.sha256');os.chmod(evidence/'source-archives.sha256',0o600)
 recipe_record={'candidate_head':args.head,'candidate_tree':args.tree,'recipe_sha256':measured['recipe_sha256'],'archive_manifest_sha256':measured['manifest_sha256'],'archive_sha256':measured['archives'],'build_tools':measured['build_tools']}
 with (evidence/'build-input-identities.json').open('xb') as f:f.write((json.dumps(recipe_record,sort_keys=True,indent=2)+'\n').encode());f.flush();os.fsync(f.fileno())
 # Refuse network fallback: missing archives must fail rather than download.
 block= root/'bin'; block.mkdir(mode=0o700)
 curl=block/'curl'; curl.write_text('#!/bin/sh\necho network-disabled-by-r4-r2-bootstrap >&2\nexit 97\n'); curl.chmod(0o700)
 env={'PATH':f'{block}:{args.build_tools_root.resolve(strict=True)}/bin:/usr/bin:/bin','HOME':str(root/'home'),'XDG_CACHE_HOME':str(root/'cache'),'AGRISENCE_RUNTIME_ROOT':str(root/'runtime'),'AGRISENCE_BUILD_TOOLS':str(args.build_tools_root.resolve(strict=True)/'bin'),'LANG':'C.UTF-8','LC_ALL':'C.UTF-8'}
 (root/'home').mkdir(mode=0o700); (root/'cache').mkdir(mode=0o700)
 shutil.copyfile(args.build_tools_freeze,evidence/'build-tools-freeze.txt');os.chmod(evidence/'build-tools-freeze.txt',0o600)
 versions={}
 for name,argv in {'gcc':['gcc','--version'],'make':['make','--version'],'bash':['bash','--version'],'tar':['tar','--version'],'meson':['meson','--version'],'ninja':['ninja','--version'],'pkgconf':['pkgconf','--version'],'pkg-config':['pkg-config','--version']}.items():
  result=subprocess.run(argv,cwd=repo,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,check=False)
  if result.returncode!=0 or not result.stdout.strip():raise ValueError('build tool identity collection failed: '+name)
  versions[name]={'argv':argv,'exit':result.returncode,'output':result.stdout}
 compiler_report=evidence/'compiler-report.json'
 with compiler_report.open('xb') as f:f.write((json.dumps({'schema':'cp01b-r4-build-tool-identities-v1','tools':versions},sort_keys=True,indent=2)+'\n').encode());f.flush();os.fsync(f.fileno())
 # Copy the eleven exact archives to recipe-required names without modifying originals.
 dest=root/'runtime';dest.mkdir(mode=0o700);(dest/'src').mkdir(mode=0o700)
 for rel in ARCHIVES:
  src=args.archive_root/rel
  target=dest/('cpython-3.12.12.tar.gz' if rel=='runtime/cpython-3.12.12.tar.gz' else 'src/'+Path(rel).name)
  shutil.copyfile(src,target); os.chmod(target,0o600)
 log=evidence/'build-transcript.log'; exit_file=evidence/'build.exit'
 cmd=runtime_build_command(repo)
 with log.open('xb') as stream:
  stream.write((json.dumps({'argv':cmd,'cwd':str(repo),'start_ns':time.time_ns()})+'\n').encode()); stream.flush(); os.fsync(stream.fileno())
  proc=subprocess.Popen(cmd,cwd=repo,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,umask=0o077)
  append_event(evidence/'events.jsonl',{'event':'authorized-build-dispatch','time_ns':time.time_ns(),'command':cmd,'candidate_head':args.head,'attempt_id':permit['attempt_id'],'pid':proc.pid})
  assert proc.stdout is not None
  while True:
   chunk=proc.stdout.read(65536)
   if not chunk:break
   stream.write(chunk);stream.flush();os.fsync(stream.fileno())
  rc=proc.wait()
 with exit_file.open('xb') as f:f.write(f'{rc}\n'.encode());f.flush();os.fsync(f.fileno())
 append_event(evidence/'events.jsonl',{'event':'build-exit-collected','exit':rc,'time_ns':time.time_ns(),'log_sha256':hashlib.sha256(log.read_bytes()).hexdigest()})
 print(json.dumps({'status':'BUILD_FINISHED_REQUIRES_QUALIFICATION','exit':proc.returncode,'attempt_root':str(root)},sort_keys=True))
 return proc.returncode

def main(argv=None):
 p=argparse.ArgumentParser(); p.add_argument('--repo',required=True,type=Path); p.add_argument('--head',required=True); p.add_argument('--tree',required=True); p.add_argument('--archive-root',required=True,type=Path); p.add_argument('--manifest',required=True,type=Path); p.add_argument('--build-tools-root',required=True,type=Path); p.add_argument('--build-tools-freeze',required=True,type=Path); p.add_argument('--attempt-root',required=True,type=Path); p.add_argument('--execute',action='store_true'); p.add_argument('--permit',type=Path); p.add_argument('--key',type=Path); a=p.parse_args(argv)
 try:return execute(a)
 except Exception as e: print(json.dumps({'status':'BLOCKED','error':f'{type(e).__name__}: {e}'})); return 1
if __name__=='__main__': raise SystemExit(main())
