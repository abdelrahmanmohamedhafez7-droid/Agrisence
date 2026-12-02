#!/usr/bin/env python3
"""CP01-A exact source materializer; no application imports or test execution."""
import hashlib,json,os,stat,subprocess,sys
from pathlib import Path
REPO=Path('/home/user/Agrisence')
CP00=Path('/home/user/central-integration-cp00-r1-arena-d047b5b9')
OUT=Path('/home/user/central-integration-cp01-a-arena-d047b5b9')
PRESERVATION='93d6b52101409f22db39448eee9b2ef835fac833'
FOUNDATION='41db190a46bd7427c0077035df8d13c0ceb34a22'
EXPECTED_COUNTS={'A2':12,'A3':12}
EXPECTED_SOURCE={'A2':'71a9df1fabd70e75d938c0ddedcd270b30f7605c','A3':'697f140e8cdc3cb4715f5704aedce6ba84b636c0'}
def git(*args,check=True):
 r=subprocess.run(['git','-C',str(REPO),*args],capture_output=True,check=False)
 if check and r.returncode: raise RuntimeError((args,r.returncode,r.stderr.decode('utf-8','replace')))
 return r.stdout
def nul(data): return {os.fsdecode(x) for x in data.split(b'\0') if x}
def sha(data): return hashlib.sha256(data).hexdigest()
def main():
 assert sys.version_info[:2]==(3,11)
 assert os.fsdecode(git('branch','--show-current').strip())=='arena/d047b5b9-agrisence'
 assert git('rev-parse','HEAD').decode().strip()==PRESERVATION
 assert not nul(git('status','--porcelain=v1','-z','--untracked-files=all'))
 doc=json.loads((CP00/'cp01_proposed_file_manifest.json').read_text())
 records=doc['records']; assert len(records)==24
 assert len({x['repository_path'] for x in records})==24
 assert doc['selected_counts']==EXPECTED_COUNTS
 assert doc['foundation']['commit']==FOUNDATION
 counts={}
 for x in records:
  lane=x['lane']; counts[lane]=counts.get(lane,0)+1
  assert x['source_commit']==EXPECTED_SOURCE[lane]
  assert x['source_mode']=='100644'
  rp=x['repository_path']; bp=doc['backend_prefix']+x['path']; assert rp==bp
  tree=git('ls-tree',x['source_commit'],'--',rp).decode().strip().split()
  assert tree[:3]==['100644','blob',x['source_blob']],(rp,tree)
  assert sha(git('cat-file','blob',x['source_blob']))==x['sha256']
  current=nul(git('ls-tree','-z',FOUNDATION,'--',rp))
  if x['action']=='add':
   assert x['foundation_blob'] is None and not current,(rp,current)
  else:
   assert x['action']=='modify' and rp.endswith('/agrisense/adapters.py')
   row=next(iter(current)).split()
   assert row[:3]==['100644','blob',x['foundation_blob']],(rp,row)
   assert x['foundation_blob']=='66309a0ba1f74cbad55613edbf997a70388f494b'
 assert counts==EXPECTED_COUNTS
 for lane in ('A2','A3'):
  paths=[x['repository_path'] for x in records if x['lane']==lane]
  assert len(paths)==12
  git('restore','--source='+EXPECTED_SOURCE[lane],'--staged','--worktree','--',*paths)
 staged=nul(git('diff','--cached','--name-only','-z'))
 expected={x['repository_path'] for x in records}
 assert staged==expected,{'missing':sorted(expected-staged),'unexpected':sorted(staged-expected)}
 assert not nul(git('diff','--name-only','-z'))
 assert not nul(git('ls-files','--others','--exclude-standard','-z'))
 observed=[]
 for x in records:
  p=REPO/x['repository_path']; st=p.lstat(); data=p.read_bytes()
  assert stat.S_ISREG(st.st_mode) and not p.is_symlink()
  assert not st.st_mode&0o111
  assert len(data)==x['bytes'] and sha(data)==x['sha256']
  index=git('ls-files','--stage','--',x['repository_path']).decode().strip().split()
  assert index[:3]==[x['source_mode'],x['source_blob'],'0'],(x['path'],index)
  if p.suffix=='.py':
   compile(data,str(p),'exec',dont_inherit=True)
  observed.append({'path':x['path'],'sha256':sha(data),'bytes':len(data),'mode':'100644','index_blob':index[1]})
 adapter=REPO/(doc['backend_prefix']+'agrisense/adapters.py')
 num=git('diff','--cached','--numstat','--',str(adapter.relative_to(REPO))).decode().strip().split()
 assert num[:2]==['20','0'],num
 result={'CP01A_PAYLOAD_STAGED':'PASS','parent':PRESERVATION,'selected_path_count':24,'lane_counts':counts,'staged_count':len(staged),'unstaged_count':0,'untracked_count':0,'deleted_count':0,'static_syntax':'PASS','adapter_numstat':'20 0','records':observed}
 (OUT/'payload-staged.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
 print(json.dumps({k:v for k,v in result.items() if k!='records'},sort_keys=True))
if __name__=='__main__': main()
