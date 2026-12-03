"""Candidate-bound R4-D control protocol; this revision cannot dispatch app commands."""
from __future__ import annotations
import argparse, hashlib, json, os, subprocess, sys, tempfile, time
from pathlib import Path

APPLICATION_DISPATCH_ENABLED=False
STAGES=('producer','wrapper','verifier','postcondition')
def digest(b:bytes)->str:return hashlib.sha256(b).hexdigest()
def atomic(p:Path,b:bytes):
 p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
 fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
 with os.fdopen(fd,'wb') as f:f.write(b);f.flush();os.fsync(f.fileno())
def valid_hex(x,n=64):return isinstance(x,str) and len(x)==n and all(c in '0123456789abcdef' for c in x)
def validate_child_report(path:Path,*,expected_parent_pid:int,expected_runtime_identity:str,expected_assignment_id:str)->dict:
 """Recompute report bytes and correlate PID, runtime, A3 assignment and SQLite identities."""
 if path.is_symlink() or not path.is_file():raise ValueError('actual child report missing/symlink')
 raw=path.read_bytes();report=json.loads(raw)
 if report.get('status')!='PASS':raise ValueError('child report semantic status is not PASS')
 if type(report.get('child_pid')) is not int or report['child_pid']<=0 or report.get('parent_pid')!=expected_parent_pid or report['child_pid']==expected_parent_pid:raise ValueError('child/parent process correlation mismatch')
 if report.get('runtime_identity_sha256')!=expected_runtime_identity or not valid_hex(expected_runtime_identity):raise ValueError('child runtime identity mismatch')
 if report.get('assignment_id')!=expected_assignment_id or not isinstance(expected_assignment_id,str):raise ValueError('child assignment identity mismatch')
 dbs=[report.get(k) for k in ('assigned_database','environment_database','app_database','store_database','pragma_main_database')]
 if any(not isinstance(v,str) or not v.startswith('/') for v in dbs) or len(set(dbs))!=1:raise ValueError('child SQLite assignment identities disagree')
 return {'report_sha256':digest(raw),'child_pid':report['child_pid'],'parent_pid':report['parent_pid'],'runtime_identity_sha256':expected_runtime_identity,'assignment_id':expected_assignment_id,'database_identity':dbs[0],'semantic_result':'PASS'}
def derived(e:dict)->dict:
 fails=[]
 for k in ('producer_exit','logger_exit','wrapper_exit'):
  if type(e.get(k)) is not int or e[k]!=0:fails.append(k+'_not_zero')
 if e.get('wrapper_verdict')!='PASS':fails.append('wrapper_verdict_not_pass')
 if e.get('child_attestation')!='PASS':fails.append('child_attestation_not_pass')
 if e.get('verifier_dispatched'):
  if e.get('verifier_exit')!=0 or e.get('verifier_verdict')!='PASS':fails.append('verifier_not_pass')
 elif e.get('producer_exit')==0 and e.get('logger_exit')==0 and e.get('wrapper_exit')==0 and e.get('child_attestation')=='PASS': fails.append('required_verifier_not_dispatched')
 if e.get('postcondition_dispatched'):
  if e.get('postcondition_exit')!=0 or e.get('postcondition_verdict')!='PASS':fails.append('postcondition_not_pass')
 elif e.get('verifier_dispatched') and e.get('verifier_exit')==0 and e.get('verifier_verdict')=='PASS':fails.append('required_postcondition_not_dispatched')
 if e.get('verifier_exit') not in (None,0) and e.get('postcondition_dispatched'):fails.append('downstream_after_verifier_failure')
 return {'stage_exit':0 if not fails else 1,'failures':fails}
def run_control(spec:dict,stage_dir:Path)->dict:
 if spec.get('scope')!='NON_APPLICATION_CONTROL':raise ValueError('scope denied; application dispatch disabled in this revision')
 if APPLICATION_DISPATCH_ENABLED:raise AssertionError('control runner cannot enable application mode')
 if spec.get('schema')!='cp01b-r4-stage-control-v1':raise ValueError('unknown stage spec')
 if spec.get('action') not in ('success','producer-fail','logger-fail','wrapper-fail','verifier-fail','postcondition-fail','missing-attestation','bad-attestation','stale-child-report','wrong-runtime','bad-verdict','missing-verdict'):raise ValueError('unknown synthetic action')
 if stage_dir.exists():raise ValueError('stage directory already exists')
 stage_dir.mkdir(mode=0o700,parents=True)
 evidence={'producer_exit':None,'logger_exit':None,'wrapper_exit':None,'wrapper_verdict':None,'verifier_exit':None,'postcondition_exit':None,'verifier_dispatched':False,'postcondition_dispatched':False,'verifier_verdict':None,'postcondition_verdict':None,'child_attestation':None}
 def child(part):
  rc=0
  if spec['action']=='producer-fail' and part=='producer':rc=17
  if spec['action']=='wrapper-fail' and part=='wrapper':rc=18
  if spec['action']=='verifier-fail' and part=='verifier':rc=19
  if spec['action']=='postcondition-fail' and part=='postcondition':rc=20
  verdict='FAIL' if spec['action']=='bad-verdict' and part=='verifier' else 'PASS'
  emit='MALFORMED' if spec['action']=='missing-verdict' and part=='verifier' else 'JSON'
  argv=[sys.executable,'-I','-c',"import json,os,sys; d={'part':sys.argv[1],'status':sys.argv[3],'pid':os.getpid(),'ppid':os.getppid()}; print('not-json' if sys.argv[4]=='MALFORMED' else json.dumps(d)); raise SystemExit(int(sys.argv[2]))",part,str(rc),verdict,emit]
  return subprocess.run(argv,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,check=False)
 p=child('producer'); evidence['producer_exit']=p.returncode
 logger_script="import os,sys; p=sys.argv[1]; data=sys.stdin.buffer.read(); fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600); f=os.fdopen(fd,'wb'); f.write(data); f.flush(); os.fsync(f.fileno()); f.close(); raise SystemExit(21 if sys.argv[2]=='fail' else 0)"
 lp=subprocess.run([sys.executable,'-I','-c',logger_script,str(stage_dir/'producer.log'),'fail' if spec['action']=='logger-fail' else 'pass'],input=p.stdout,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,check=False)
 evidence['logger_exit']=lp.returncode if (stage_dir/'producer.log').read_bytes()==p.stdout else 22
 if evidence['producer_exit']==0 and evidence['logger_exit']==0:
  w=child('wrapper'); atomic(stage_dir/'wrapper.log',w.stdout); evidence['wrapper_exit']=w.returncode
  try:evidence['wrapper_verdict']=json.loads(w.stdout.decode().splitlines()[-1]).get('status')
  except Exception:evidence['wrapper_verdict']='MISSING_OR_MALFORMED'
 else: evidence['wrapper_exit']=None
 if spec['action']=='missing-attestation': att=None
 elif spec['action']=='bad-attestation': att={'status':'PASS','pid':-1,'assigned_database':'/elsewhere'}
 else:
  try: child_record=json.loads(p.stdout.decode().splitlines()[-1])
  except Exception: child_record={}
  att={'status':'PASS','pid':child_record.get('pid'),'parent_pid':child_record.get('ppid'),'runtime_sha256':'synthetic-control-only','assignment_id':'synthetic-'+str(child_record.get('pid')),'report_sha256':digest(p.stdout),'measured_child_output':True}
  if spec['action']=='stale-child-report':att['pid']=att['pid']+100000
  if spec['action']=='wrong-runtime':att['runtime_sha256']='0'*64
 expected_pid=child_record.get('pid') if isinstance(att,dict) and att is not None else None
 evidence['child_attestation']='PASS' if isinstance(att,dict) and att.get('status')=='PASS' and type(expected_pid) is int and att.get('pid')==expected_pid and type(att.get('pid')) is int and att['pid']>0 and att.get('parent_pid')==child_record.get('ppid')==os.getpid() and att['pid']!=os.getpid() and att.get('runtime_sha256')=='synthetic-control-only' and att.get('assignment_id')=='synthetic-'+str(expected_pid) and att.get('report_sha256')==digest(p.stdout) and att.get('measured_child_output') is True else 'FAIL'
 gate=evidence['producer_exit']==0 and evidence['logger_exit']==0 and evidence['wrapper_exit']==0 and evidence['wrapper_verdict']=='PASS' and evidence['child_attestation']=='PASS' and spec['action'] not in ('wrapper-fail','missing-attestation','bad-attestation')
 if gate:
  evidence['verifier_dispatched']=True; v=child('verifier'); atomic(stage_dir/'verifier.log',v.stdout); evidence['verifier_exit']=v.returncode
  try:evidence['verifier_verdict']=json.loads(v.stdout.decode().splitlines()[-1]).get('status')
  except Exception:evidence['verifier_verdict']='MISSING_OR_MALFORMED'
 if evidence['verifier_dispatched'] and evidence['verifier_exit']==0 and evidence['verifier_verdict']=='PASS':
  evidence['postcondition_dispatched']=True; q=child('postcondition'); atomic(stage_dir/'postcondition.log',q.stdout); evidence['postcondition_exit']=q.returncode
  try:evidence['postcondition_verdict']=json.loads(q.stdout.decode().splitlines()[-1]).get('status')
  except Exception:evidence['postcondition_verdict']='MISSING_OR_MALFORMED'
 decision=derived(evidence)
 result={'schema':'cp01b-r4-stage-control-result-v1','scope':'NON_APPLICATION_CONTROL','action':spec['action'],'measured':evidence,'derived':decision,'created_ns':time.time_ns()}
 atomic(stage_dir/'stage-result.json',(json.dumps(result,sort_keys=True,indent=2)+'\n').encode())
 # Internal marker is advisory; outer observer separately captures child process return.
 atomic(stage_dir/'stage.exit',(str(decision['stage_exit'])+'\n').encode())
 return result
def _cli():
 p=argparse.ArgumentParser();p.add_argument('--spec',required=True,type=Path);p.add_argument('--stage-dir',required=True,type=Path);a=p.parse_args()
 try:
  s=json.loads(a.spec.read_text());r=run_control(s,a.stage_dir);print(json.dumps({'observed_stage_result':r['derived']['stage_exit'],'result_sha256':digest((a.stage_dir/'stage-result.json').read_bytes())}));return r['derived']['stage_exit']
 except Exception as e:print(json.dumps({'status':'BLOCKED','error':str(e)}));return 1
if __name__=='__main__':raise SystemExit(_cli())
