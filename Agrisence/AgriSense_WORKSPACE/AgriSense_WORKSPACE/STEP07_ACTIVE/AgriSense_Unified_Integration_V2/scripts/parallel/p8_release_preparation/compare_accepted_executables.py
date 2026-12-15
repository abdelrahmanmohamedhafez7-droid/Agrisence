#!/usr/bin/env python3
"""Prove accepted CP01/CP02/CP03 P8 Python tools/tests remain byte-identical."""
from __future__ import annotations
import hashlib,json,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[8]
PROJECT=Path(__file__).resolve().parents[3]
BASES={'CP01':'1e7880fb94c1114c6f06cf39a3ba97c8210e618c','CP02':'3940e1e678c112503a020900d9057a44a0edf4ef','CP03':'629ea02f6af32b5ebeeaf288c84c258a7fed4a95'}
PREFIXES=('scripts/parallel/p8_release_preparation/','tests/parallel/p8_release_preparation/')
def git(*args):return subprocess.check_output(['git','-C',str(ROOT),*args])
def main():
 result={'status':'PASS','comparison_subject':'working tree relative to exact immutable accepted Git subjects','milestones':{},'post_CP03_python_additions':[]}
 for label,commit in BASES.items():
  files={}
  for prefix in PREFIXES:
   raw=git('ls-tree','-r','-z',commit,'--',PROJECT.relative_to(ROOT).as_posix()+'/'+prefix)
   for row in raw.split(b'\0'):
    if not row:continue
    meta,path=row.split(b'\t',1);mode,kind,oid=meta.decode().split()
    if kind=='blob' and path.decode().endswith('.py'):files[path.decode()]=(mode,oid)
  changed=[]
  for path,(mode,oid) in files.items():
   current=ROOT/path
   try:raw=current.read_bytes()
   except OSError:changed.append({'path':path,'reason':'missing'});continue
   blob=hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
   current_mode='100755' if current.stat().st_mode&0o111 else '100644'
   if blob!=oid or current_mode!=mode:changed.append({'path':path,'accepted_blob':oid,'current_blob':blob,'accepted_mode':mode,'current_mode':current_mode})
  result['milestones'][label]={'accepted_subject':commit,'python_paths':len(files),'unchanged':len(files)-len(changed),'changed':changed}
  if changed:result['status']='FAIL'
 accepted_paths=set()
 for prefix in PREFIXES:
  for p in (PROJECT/prefix).rglob('*.py'):
   accepted_paths.add(p.relative_to(ROOT).as_posix())
 # Report additions relative to CP03; all earlier accepted Python blobs must still match.
 baseline=set()
 for prefix in PREFIXES:
  raw=git('ls-tree','-r','--name-only',BASES['CP03'],'--',PROJECT.relative_to(ROOT).as_posix()+'/'+prefix)
  baseline.update(x.decode() for x in raw.splitlines() if x.decode().endswith('.py'))
 result['post_CP03_python_additions']=sorted(accepted_paths-baseline)
 print(json.dumps(result,indent=2,sort_keys=True));return 0 if result['status']=='PASS' else 1
if __name__=='__main__':raise SystemExit(main())
