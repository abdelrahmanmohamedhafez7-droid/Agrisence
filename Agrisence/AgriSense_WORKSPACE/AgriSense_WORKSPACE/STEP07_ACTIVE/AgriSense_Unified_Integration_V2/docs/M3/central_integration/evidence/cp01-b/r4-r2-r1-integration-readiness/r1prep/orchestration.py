"""Connected host-only substitute stages with real child-side observations.

Only fixed interpreter programs are dispatchable. No caller argv, shell, app
module, pytest, build script, server, or application command is accepted.
"""
from __future__ import annotations
import hashlib,json,os,subprocess,sys,tempfile,time
from dataclasses import dataclass
from pathlib import Path
from .qualification import (AttemptContract,git_identity,native_measure,native_paths,
 validate_attempt_contract,verify_native_identity,sha256_file)

CANDIDATE_PROGRAM="""import json,subprocess,sys
repo,expected_head,expected_tree=sys.argv[1:]
head=subprocess.check_output(['git','-C',repo,'rev-parse','HEAD'],text=True).strip()
tree=subprocess.check_output(['git','-C',repo,'rev-parse','HEAD^{tree}'],text=True).strip()
if (head,tree)!=(expected_head,expected_tree): raise SystemExit(31)
print(json.dumps({'stage':'candidate','status':'PASS','head':head,'tree':tree},sort_keys=True))"""
MEASUREMENT_PROGRAM="""import hashlib,json,os,sys
root,expected_json,paths_json=sys.argv[1:]
expected=json.loads(expected_json);paths=json.loads(paths_json);runtime=os.path.realpath(os.path.join(root,'runtime'));measured={}
if set(expected)!=set(paths): raise SystemExit(32)
for key,path in sorted(paths.items()):
 real=os.path.realpath(path)
 if not os.path.commonpath([runtime,real])==runtime: raise SystemExit(33)
 with open(real,'rb') as stream: measured[key]=hashlib.sha256(stream.read()).hexdigest()
if measured!=expected: raise SystemExit(34)
print(json.dumps({'stage':'measurement','status':'PASS','identity':measured,'identity_sha256':hashlib.sha256(json.dumps({'schema':'cp01b-r1-native-logical-map-v1','artifacts':measured},sort_keys=True,separators=(',',':')).encode()).hexdigest()},sort_keys=True))"""
CONTROL_PROGRAM="""import hashlib,json,os,sys
path,want=sys.argv[1:]
if os.path.islink(path) or not os.path.isfile(path): raise SystemExit(35)
h=hashlib.sha256(open(path,'rb').read()).hexdigest()
if h!=want: raise SystemExit(36)
print(json.dumps({'stage':'control','status':'PASS','control_digest':h},sort_keys=True))"""
SUMMARY_PROGRAM="""import hashlib,json,sys
records=json.loads(sys.argv[1]);
if [x.get('stage') for x in records]!=['candidate','measurement','control'] or any(x.get('status')!='PASS' for x in records): raise SystemExit(37)
print(json.dumps({'stage':'summary','status':'PASS','prior_sha256':hashlib.sha256(json.dumps(records,sort_keys=True,separators=(',',':')).encode()).hexdigest()},sort_keys=True))"""
PROGRAMS={'candidate':CANDIDATE_PROGRAM,'measurement':MEASUREMENT_PROGRAM,'control':CONTROL_PROGRAM,'summary':SUMMARY_PROGRAM}
ORDER=('candidate','measurement','control','summary')

class StageFailure(RuntimeError):
 def __init__(self,stage:str,completed_stages:list[str],message:str):
  super().__init__(message);self.stage=stage;self.completed_stages=tuple(completed_stages)

@dataclass(frozen=True)
class Observed:
 stage:str;argv:tuple[str,...];returncode:int;stdout:str;stderr:str;duration_ns:int;stdout_sha256:str

def _parse(stage:str,obs:Observed)->dict:
 if obs.returncode!=0:raise RuntimeError(f'{stage}: trusted outer observation reports child exit {obs.returncode}')
 try:value=json.loads(obs.stdout)
 except Exception as exc:raise RuntimeError(f'{stage}: child stdout is not one JSON object') from exc
 if not isinstance(value,dict) or value.get('stage')!=stage or value.get('status')!='PASS':raise RuntimeError(f'{stage}: child stage attestation malformed')
 return value

def run_host_only(*,repo:Path,attempt_root:Path,contract:AttemptContract,expected_identity:dict[str,str],control_file:Path,control_sha256:str,failure:str|None=None,timeout:float=10.0)->dict:
 """Validate and run four fixed, connected child stages; no arbitrary dispatch."""
 if failure not in {None,'candidate','measurement','control','summary','malformed','timeout','missing-observation'}:raise ValueError('unknown deterministic failure injection')
 root=validate_attempt_contract(attempt_root,contract);head,tree=git_identity(repo)
 if (head,tree)!=(contract.candidate_head,contract.candidate_tree):raise ValueError('observed candidate differs from trusted attempt contract')
 expected=verify_native_identity(native_measure(root,contract),expected_identity)
 paths=native_paths(root,contract)
 cp=Path(control_file)
 if not cp.is_absolute() or cp.is_symlink() or cp.resolve(strict=True)!=cp or not cp.is_file():raise ValueError('host control evidence must be canonical regular file')
 measured_control=sha256_file(cp)
 if measured_control!=control_sha256 or len(control_sha256)!=64:raise ValueError('host control evidence digest differs from expected identity')
 inputs={'candidate':[str(Path(repo).resolve(strict=True)),head,tree],
  'measurement':[str(root),json.dumps(expected,sort_keys=True,separators=(',',':')),json.dumps({k:str(root/v) for k,v in paths.items()},sort_keys=True,separators=(',',':'))],
  'control':[str(cp),measured_control]}
 reports=[];validated=[]
 for stage in ORDER:
  argv=[sys.executable,'-I','-c',PROGRAMS[stage]]
  if stage!='summary':argv.extend(inputs[stage])
  else:argv.append(json.dumps(validated,sort_keys=True,separators=(',',':')))
  if failure==stage:argv=[sys.executable,'-I','-c','raise SystemExit(19)']
  if failure=='malformed' and stage=='control':argv=[sys.executable,'-I','-c',"print('{broken')"]
  start=time.monotonic_ns()
  try:
   cp_result=subprocess.run(argv,capture_output=True,text=True,timeout=0.001 if failure=='timeout' and stage=='candidate' else timeout,check=False,env={'PATH':os.environ.get('PATH',''),'LANG':'C','LC_ALL':'C'},cwd=tempfile.gettempdir(),shell=False)
   obs=Observed(stage,tuple(argv),cp_result.returncode,cp_result.stdout,cp_result.stderr,time.monotonic_ns()-start,hashlib.sha256(cp_result.stdout.encode()).hexdigest())
  except subprocess.TimeoutExpired as exc:raise StageFailure(stage,[x['stage'] for x in validated],f'{stage}: trusted outer process timeout; downstream stages not dispatched') from exc
  if failure=='missing-observation' and stage=='measurement':raise StageFailure(stage,[x['stage'] for x in validated],'measurement: trusted outer observation missing; downstream stages not dispatched')
  report={'stage':stage,'argv':list(obs.argv),'returncode':obs.returncode,'stdout':obs.stdout,'stderr':obs.stderr,'duration_ns':obs.duration_ns,'stdout_sha256':obs.stdout_sha256}
  reports.append(report)
  try:value=_parse(stage,obs)
  except RuntimeError as exc:raise StageFailure(stage,[x['stage'] for x in validated],str(exc)) from exc
  if stage=='candidate' and (value.get('head'),value.get('tree'))!=(head,tree):raise RuntimeError('candidate child did not observe exact repository identity')
  if stage=='measurement' and value.get('identity')!=expected:raise RuntimeError('measurement child byte identity differs from parent observation')
  if stage=='control' and value.get('control_digest')!=measured_control:raise RuntimeError('control child digest differs from measured evidence file')
  validated.append(value)
 return {'schema':'cp01b-r1-host-only-orchestration-v1','status':'HOST_ONLY_SUBSTITUTES_PASS','application_dispatch':'DISABLED','application_imports':0,'attempt_root':str(root),'runtime_root':str(root/'runtime'),'attempt_id':contract.attempt_id,'candidate_head':head,'candidate_tree':tree,'native_identity':expected,'native_identity_sha256':hashlib.sha256(json.dumps({'schema':'cp01b-r1-native-logical-map-v1','artifacts':expected},sort_keys=True,separators=(',',':')).encode()).hexdigest(),'control_file_sha256':measured_control,'stages':reports,'validated_outputs':validated,'outer_observation':'parent measured subprocess returncode/stdout/stderr/duration; child independently rechecked repository HEAD/tree, runtime file bytes and control file digest'}
