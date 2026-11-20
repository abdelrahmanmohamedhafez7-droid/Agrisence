"""One-shot read-only Windows G5B capture, source & DB guarded, failure outputs retained."""
from __future__ import annotations
import argparse,hashlib,json,os,re,subprocess,sys,tempfile,zipfile
from datetime import datetime,timezone
from pathlib import Path
HERE=Path(__file__).resolve().parent
KIT={'G5B_EXECUTE_HTTP.py','G5B_RUN_WINDOWS.py','RUN_G5B_WINDOWS.ps1','README_START_HERE_AR.md','G5B_SCOPE_AND_LIMITS.md','P2B_ACCEPTED_SOURCE_SHA256.json',
     'early_blight_plantsx1200.jpg','early_blight_leafcux1200.jpg','p1.jpg','a1.jpg'}

def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for x in iter(lambda:f.read(1024*1024),b''):h.update(x)
 return h.hexdigest()
def load(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def write(p,value):p.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def kit_check():
 records={}
 for line in (HERE/'KIT_SHA256SUMS.txt').read_text().splitlines():
  m=re.fullmatch('([0-9a-f]{64})  ([^\\r\\n]+)',line)
  if not m:raise ValueError('Malformed kit sums')
  digest,name=m.groups()
  if name in records or '/' in name or '\\' in name:raise ValueError('Unsafe kit entry')
  records[name]=digest
 if set(records)!=KIT:raise ValueError('Wrong kit inventory')
 for name,want in records.items():
  p=HERE/name
  if not p.is_file() or p.is_symlink() or sha(p)!=want:raise ValueError('Kit hash mismatch '+name)
 return len(records)
def check_source(root):
 expected=load(HERE/'P2B_ACCEPTED_SOURCE_SHA256.json')
 if len(expected)!=292:raise ValueError('Source manifest must contain exactly 292 files')
 for rel,want in expected.items():
  p=root/rel
  if not p.is_file() or p.is_symlink() or not p.resolve().is_relative_to(root) or sha(p)!=want:
   raise ValueError('Accepted project file mismatch '+rel)
 app=(root/'api/app.py').read_text(encoding='utf-8')
 if 'iot_adapter = DisabledESP32Adapter()' not in app:raise ValueError('Physical hardware guard not found')
 if not (root/'artifacts/metadata.json').is_file():raise ValueError('Windows installed climate metadata missing')
 return len(expected)
def db_snap(root):
 res={}
 for folder in ('data','artifacts'):
  if not (root/folder).exists():continue
  for p in (root/folder).rglob('*'):
   if p.is_file() and p.name.lower().endswith(('.sqlite3','.sqlite','.db','.sqlite3-wal','.sqlite3-shm','.db-wal','.db-shm')):
    res[str(p.relative_to(root))]=sha(p)
 return res

def main():
 a=argparse.ArgumentParser();a.add_argument('--project',type=Path,required=True);a.add_argument('--g5a-evidence',type=Path,required=True);a.add_argument('--output',type=Path,required=True);args=a.parse_args()
 root=args.project.resolve();dest=args.output.resolve()
 if root.name!='AgriSense_Unified_Integration_V2' or root.parent.name!='STEP07_ACTIVE' or root.is_symlink():raise ValueError('Wrong project path')
 if dest!=(HERE/'OUTPUT').resolve():raise ValueError('Output path mismatch')
 if dest.exists():raise ValueError('G5B OUTPUT exists: do not rerun or overwrite')
 print('[1/4] Checking G5B kit, G5A accepted evidence, protected P2B source',flush=True)
 nk=kit_check();ns=check_source(root);g5a=load(args.g5a_evidence)
 if g5a.get('status')!='PASS' or g5a.get('ten_cases_passed')!=10 or g5a.get('project_root')!=str(root) or g5a.get('gate06_authorized') is not False:
  raise ValueError('G5A evidence mismatched')
 before=db_snap(root)
 dest.mkdir(parents=True,exist_ok=False)
 evidence={'gate':'GATE05_ACCEPTANCE','slice':'G5B_REAL_FOUR_IMAGES_AND_TWO_CLIMATE_CHAINS',
   'utc':datetime.now(timezone.utc).isoformat(),'status':'FAIL','images_supplied_by_user':4,
   'real_disease_predictor_mocked':False,'real_climate_predictor_mocked':False,'readings_source':'synthetic_simulation_not_hardware',
   'weather_source':'synthetic_request_not_live','kit_sha_files_verified':nk,'source_sha_files_verified':ns,
   'prior_g5a_accepted':True,'gate05_complete':False,'gate06_authorized':False,'gate07_authorized':False,
   'project_source_unchanged':False,'project_db_unchanged':False,'real_simulator_executed':False,'hardware_used':False,'field_approval':False,
   'output_zip_sha256':None,'result_counts':None,'error':None,'process_exit_code':None}
 try:
  with tempfile.TemporaryDirectory(prefix='agrisense_gate05_g5b_') as temp:
   tmp=Path(temp);env=os.environ.copy()
   for name in list(env):
    if name.startswith('AGRISENSE_ENABLE_') or name in ('AGRISENSE_DB_PATH','AGRISENSE_M11C_DB_PATH'):env.pop(name,None)
   env.update({'AGRISENSE_ENABLE_DEV_SCOPED_V2':'1','AGRISENSE_ENABLE_M11A_JOURNEY_BUNDLE':'1',
     'AGRISENSE_ENABLE_M11B_DISEASE_BUNDLE':'1','AGRISENSE_DB_PATH':str(tmp/'isolated_api.sqlite3'),
     'AGRISENSE_M11C_DB_PATH':str(tmp/'isolated_history.sqlite3'),
     'PYTHONDONTWRITEBYTECODE':'1','PYTHONPATH':str(root)+os.pathsep+env.get('PYTHONPATH','')})
   print('[2/4] Real disease & climate HTTP inference; capturing every image/request/output',flush=True)
   execution=tmp/'capture'
   proc=subprocess.run([sys.executable,str(HERE/'G5B_EXECUTE_HTTP.py'),'--project',str(root),'--out',str(execution)],
        cwd=root,env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=240)
   evidence['process_exit_code']=proc.returncode
   print(proc.stdout[-13000:],flush=True)
   if execution.exists():
    (execution/'G5B_EXECUTION_LOG.txt').write_text(proc.stdout,encoding='utf-8')
    counts=execution/'G5B_CASE_COUNTS.json'
    if counts.exists():evidence['result_counts']=load(counts)
    print('[3/4] Building ZIP containing complete per-case inputs and outputs',flush=True)
    archive=dest/'AgriSense_Gate05_G5B_REAL_MODELS_INPUT_OUTPUT.zip'
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=7) as z:
     for p in sorted(execution.rglob('*')):
      if p.is_file():z.write(p,p.relative_to(execution).as_posix())
    with zipfile.ZipFile(archive) as z:
     if z.testzip():raise ValueError('Output ZIP failed integrity check')
    evidence['output_zip_sha256']=sha(archive)
   else:evidence['error']='Execution did not create capture folder'
 except Exception as exc:
  evidence['error']=type(exc).__name__+': '+str(exc)[:400]
 finally:
  print('[4/4] Checking source hashes and on-project DB remain unchanged',flush=True)
  try:check_source(root);evidence['project_source_unchanged']=True
  except Exception as exc:evidence['error']='AFTER_SOURCE_CHECK '+str(exc)[:200]
  evidence['project_db_unchanged']=db_snap(root)==before
  c=evidence['result_counts'] or {}
  evidence['status']='PASS' if (evidence['process_exit_code']==0 and c.get('case_count')==6 and c.get('image_cases')==4 and c.get('climate_cases')==2 and c.get('safety_scope_pass_cases')==6 and evidence['project_source_unchanged'] and evidence['project_db_unchanged']) else 'NEEDS_REVIEW'
  write(dest/'GATE05_G5B_WINDOWS_EVIDENCE.json',evidence)
  print('GATE05 G5B COMPLETE I/O CAPTURE: '+evidence['status'],flush=True)
  print('EVIDENCE:',dest/'GATE05_G5B_WINDOWS_EVIDENCE.json',flush=True)
  print('OUTPUT ZIP:',dest/'AgriSense_Gate05_G5B_REAL_MODELS_INPUT_OUTPUT.zip',flush=True)
 return 0 if evidence['status']=='PASS' else 1
if __name__=='__main__':raise SystemExit(main())
