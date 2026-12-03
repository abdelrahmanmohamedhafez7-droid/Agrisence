"""Trusted outer observer: returns the process exit it actually collected."""
from __future__ import annotations
import argparse,hashlib,json,os,subprocess,sys,time
from pathlib import Path

def observe(spec:Path,directory:Path,out:Path)->int:
 if directory.exists() or directory.is_symlink() or out.exists() or out.is_symlink():raise ValueError('fresh output paths required')
 if not directory.parent.is_dir() or directory.parent.resolve(strict=True)!=directory.parent:raise ValueError('output parent must be a canonical existing directory')
 ps=directory.parent.stat()
 if ps.st_uid!=os.getuid() or ps.st_mode&0o077:raise ValueError('output parent must be private')
 # The child driver exclusively creates its own fresh stage directory.
 cmd=[sys.executable,'-I',str(Path(__file__).resolve().parent/'stage.py'),'--spec',str(spec.resolve(strict=True)),'--stage-dir',str(directory.resolve())]
 start=time.time_ns();p=subprocess.run(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,check=False);end=time.time_ns()
 record={'schema':'cp01b-r4-outer-observation-v1','argv':cmd,'start_ns':start,'end_ns':end,'actual_enclosing_process_exit':p.returncode,'stdout_sha256':hashlib.sha256(p.stdout).hexdigest(),'stdout':p.stdout.decode(errors='replace')}
 # Child-written status files are secondary consistency checks; outer returncode is primary.
 result=json.loads((directory/'stage-result.json').read_text()) if (directory/'stage-result.json').is_file() else None
 marker=(directory/'stage.exit').read_text().strip() if (directory/'stage.exit').is_file() else None
 record['internal_stage_exit']=marker
 record['internal_derived_exit']=result.get('derived',{}).get('stage_exit') if isinstance(result,dict) else None
 record['status_consistent']=(p.returncode==int(marker)==record['internal_derived_exit']) if marker in ('0','1') and record['internal_derived_exit'] in (0,1) else False
 fd=os.open(out,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
 with os.fdopen(fd,'w') as f:json.dump(record,f,sort_keys=True,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
 return p.returncode

def main(argv=None):
 p=argparse.ArgumentParser();p.add_argument('--spec',required=True,type=Path);p.add_argument('--out-dir',required=True,type=Path);a=p.parse_args(argv)
 try:return observe(a.spec,a.out_dir,a.out_dir.parent/(a.out_dir.name+'.outer.json'))
 except Exception as e:print(json.dumps({'status':'OUTER_OBSERVER_FAIL','error':str(e)}));return 125
if __name__=='__main__':raise SystemExit(main())
