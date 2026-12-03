"""R4-C candidate preflight: safety invariants are path-agnostic, A1 layout is not."""
from __future__ import annotations
import hashlib,json,os,re,stat,subprocess
from pathlib import Path
from .qualification import git_id,sha,RECIPE_SHA256,recipe_check,NATIVE_PATHS,HEX64,validate_repo_root

def private_path(path:Path,root:Path,*,directory=True)->dict:
 raw=str(path)
 if not path.is_absolute() or str(path.resolve(strict=True))!=raw:raise ValueError(f'noncanonical path {path}')
 root=root.resolve(strict=True)
 if not path.is_relative_to(root):raise ValueError(f'path escapes candidate root {path}')
 cur=path
 while True:
  s=cur.lstat()
  if stat.S_ISLNK(s.st_mode) or s.st_uid!=os.getuid():raise ValueError(f'unsafe ownership/symlink {cur}')
  if cur.is_dir() and stat.S_IMODE(s.st_mode)&0o077:raise ValueError(f'nonprivate directory {cur}')
  if cur==root:break
  if cur.parent==cur or not cur.parent.is_relative_to(root):raise ValueError('invalid root ancestry')
  cur=cur.parent
 if directory and not path.is_dir():raise ValueError(f'not a directory {path}')
 return {'path':raw,'uid':s.st_uid,'mode':stat.S_IMODE(s.st_mode)}
def regular_owned_file(path:Path,*,private=False)->Path:
 if not path.is_absolute() or path.is_symlink() or path.resolve(strict=True)!=path or not path.is_file():raise ValueError(f'unsafe/noncanonical evidence file {path}')
 st=path.stat()
 if st.st_uid!=os.getuid() or (private and stat.S_IMODE(st.st_mode)&0o077):raise ValueError(f'unsafe evidence file ownership/mode {path}')
 return path
def validate(measurement:dict)->dict:
 required=('candidate_head','candidate_tree','repo','private_root','runtime_root','native_baseline','protected_before','frozen_refs','home','cache_roots','build_tools_freeze','build_tools_freeze_path','source_head','source_tree','authority_scope','authority_file','authority_key','driver_path','protocol_path','command_spec','assignment_id','private_assignment_path')
 missing=[k for k in required if k not in measurement]
 if missing:raise ValueError('missing measured preflight inputs: '+','.join(missing))
 repo=validate_repo_root(Path(measurement['repo']));head,tree=git_id(repo)
 if (head,tree)!=(measurement['candidate_head'],measurement['candidate_tree']):raise ValueError('candidate identity drift')
 if subprocess.check_output(['git','-C',str(repo),'status','--porcelain'],text=True):raise ValueError('candidate dirty')
 if (head,tree)!=(measurement['source_head'],measurement['source_tree']):raise ValueError('source identity not the candidate')
 private_root=Path(measurement['private_root']);runtime=Path(measurement['runtime_root'])
 if not private_root.is_absolute() or private_root.is_symlink() or private_root.resolve(strict=True)!=private_root:raise ValueError('private root must be canonical and non-symlink')
 if not runtime.is_absolute() or runtime.is_symlink() or runtime.resolve(strict=True)!=runtime:raise ValueError('runtime root must be canonical and non-symlink')
 if not runtime.is_relative_to(private_root):raise ValueError('runtime escapes private attempt runtime root')
 paths={'runtime_root':runtime,'home':Path(measurement['home']),'assignment':Path(measurement['private_assignment_path'])}
 for i,p in enumerate(measurement['cache_roots']):paths[f'cache_{i}']=Path(p)
 path_results={k:private_path(v,private_root) for k,v in paths.items()}
 native={k:sha(runtime/v) for k,v in NATIVE_PATHS.items()}
 baseline=measurement['native_baseline']
 if not isinstance(baseline,dict) or baseline!=native:raise ValueError('native identity not equal to independently remeasured frozen qualified identity')
 if measurement['authority_scope']!='APPLICATION_STAGE':raise ValueError('application authority scope missing')
 prot=measurement['protected_before']; frozen=measurement['frozen_refs']
 if not isinstance(prot,dict) or not isinstance(prot.get('root'),str) or not isinstance(prot.get('files'),dict):raise ValueError('protected-state file set incomplete')
 if not isinstance(frozen,dict) or not isinstance(frozen.get('expected'),dict):raise ValueError('frozen-ref pin set incomplete')
 from .authority import actual_files,actual_refs,measure as measure_authority,verify
 actual_protected=actual_files(Path(prot['root']),prot['files'])
 actual_frozen=actual_refs(repo,frozen['expected'],frozen.get('remote','origin'))
 bt=Path(measurement['build_tools_freeze_path']);private_path(bt,private_root,directory=False)
 if sha(bt)!=measurement['build_tools_freeze'] or sha(bt)!='60a5bf7f3d0c5bace4d07a23c08c9d21c39782512d821e07b113bc17d6ec8dd2':raise ValueError('actual build-tool freeze digest mismatch')
 driver=regular_owned_file(Path(measurement['driver_path']));protocol=regular_owned_file(Path(measurement['protocol_path']))
 authority_file=regular_owned_file(Path(measurement['authority_file']),private=True)
 authority_key=regular_owned_file(Path(measurement['authority_key']),private=True)
 measured=measure_authority(repo,runtime,prot,frozen,driver,protocol,measurement['command_spec'])
 if measured['protected_files']!=actual_protected or measured['frozen_refs']!=actual_frozen:raise ValueError('authority measurement inconsistent')
 token=json.loads(authority_file.read_text())
 verify(token,authority_key,scope='APPLICATION_STAGE',measured=measured)
 if token.get('assignment_id')!=measurement['assignment_id']:raise ValueError('authority assignment identity mismatch')
 recipes=recipe_check(repo)
 return {'status':'PREFLIGHT_PASS','candidate_head':head,'candidate_tree':tree,'runtime_native_sha256':native,'path_measurements':path_results,'recipe_sha256':recipes,'protected_observations':actual_protected,'frozen_observations':actual_frozen,'authority_sha256':sha(Path(measurement['authority_file'])),'authority_measurements':measured}
def main(argv=None):
 import argparse
 p=argparse.ArgumentParser();p.add_argument('measurement',type=Path);p.add_argument('--out',type=Path,required=True);a=p.parse_args(argv)
 try:r=validate(json.loads(a.measurement.read_text()));a.out.write_text(json.dumps(r,sort_keys=True,indent=2)+'\n');print(r['status']);return 0
 except Exception as e:print(json.dumps({'status':'BLOCKED','error':str(e)}));return 1
if __name__=='__main__':raise SystemExit(main())
