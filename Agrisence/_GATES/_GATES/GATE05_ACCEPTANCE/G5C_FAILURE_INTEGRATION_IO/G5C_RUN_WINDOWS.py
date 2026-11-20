"""G5C one-shot read-only source-pinned acceptance and evidence capture on Windows.
No installation, no permanent DB, no model modification, no live weather, no hardware.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime,timezone
from pathlib import Path

HERE=Path(__file__).resolve().parent
EXPECTED={'G5C_RUN_WINDOWS.py','G5C_EXECUTE_HTTP.py','RUN_G5C_WINDOWS.ps1',
 'README_START_HERE_AR.md','G5C_SCOPE_AND_LIMITS.md','P2B_ACCEPTED_SOURCE_SHA256.json',
 'G5C_REFERENCE_EVIDENCE_SHA256.json'}

def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for part in iter(lambda:f.read(1024*1024),b''):h.update(part)
 return h.hexdigest()

def load(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def write(p,value):p.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')

def kit_check():
 records={}
 for line in (HERE/'KIT_SHA256SUMS.txt').read_text(encoding='utf-8').splitlines():
  m=re.fullmatch(r'([0-9a-f]{64})  ([^\\/\r\n]+)',line)
  if not m:raise ValueError('Bad kit sha file entry')
  h,n=m.groups()
  if n in records:raise ValueError('Duplicate file entry')
  records[n]=h
 if set(records)!=EXPECTED:raise ValueError('Unexpected kit inventory')
 for name,h in records.items():
  p=HERE/name
  if not p.is_file() or p.is_symlink() or sha(p)!=h:raise ValueError('G5C kit SHA mismatch '+name)
 return len(records)

def check_source(root):
 manifest=load(HERE/'P2B_ACCEPTED_SOURCE_SHA256.json')
 if len(manifest)!=292:raise ValueError('Expected 292 P2B accepted source hashes')
 for name,h in manifest.items():
  p=root/name
  if Path(name).is_absolute() or '..' in Path(name).parts or not p.is_file() or p.is_symlink() or sha(p)!=h:
   raise ValueError('Accepted source mismatch '+name)
 if 'iot_adapter = DisabledESP32Adapter()' not in (root/'api/app.py').read_text(encoding='utf-8'):
  raise ValueError('Physical IoT adapter not explicitly disabled')
 if not (root/'artifacts/metadata.json').is_file():raise ValueError('Real Windows model metadata missing')
 return len(manifest)

def db_snapshot(root):
 result={}
 for dirname in ('data','artifacts'):
  folder=root/dirname
  if not folder.exists():continue
  for p in folder.rglob('*'):
   if p.is_file() and p.name.lower().endswith(('.sqlite3','.sqlite','.db','.sqlite3-wal','.sqlite3-shm','.db-wal','.db-shm')):
    result[str(p.relative_to(root))]=sha(p)
 return result

def evidence_check(root,p6,g5a,g5b,g5b_zip):
 ref=load(HERE/'G5C_REFERENCE_EVIDENCE_SHA256.json')
 for label,p in [('P6',p6),('G5A',g5a),('G5B',g5b)]:
  if not p.is_file() or sha(p)!=ref[label]:raise ValueError('Accepted '+label+' evidence SHA mismatch')
 d=load(p6)
 if d.get('result')!='PASS_WITH_DECLARED_LIMITATIONS' or d.get('unconditional_gate04_complete') is not False or d.get('source_sha_verified_files')!=292 or d.get('project_root')!=str(root):
  raise ValueError('P6 scope/limitations mismatch')
 d=load(g5a)
 if d.get('status')!='PASS' or d.get('ten_cases_passed')!=10 or d.get('project_root')!=str(root):
  raise ValueError('G5A not accepted')
 d=load(g5b)
 if d.get('status')!='PASS' or d.get('project_source_unchanged') is not True or d.get('result_counts',{}).get('case_count')!=6:
  raise ValueError('G5B real inference evidence not accepted')
 if not g5b_zip.is_file() or sha(g5b_zip)!=d['output_zip_sha256']:
  raise ValueError('G5B ZIP does not match accepted model evidence')
 with zipfile.ZipFile(g5b_zip) as z:
  if z.testzip():raise ValueError('G5B ZIP corrupt')
  for name in ('CASES/tomato_02_leaf_closeup_OUTPUT.json','CASES/cucumber_04_leaf_necrotic_OUTPUT.json'):
   if name not in z.namelist():raise ValueError('Missing G5B combined branch case '+name)
 return 3


def main():
 p=argparse.ArgumentParser()
 for arg in ('project','p6-evidence','g5a-evidence','g5b-evidence','g5b-archive','out'):
  p.add_argument('--'+arg,type=Path,required=True)
 a=p.parse_args();root=a.project.resolve();out=a.out.resolve()
 if root.name!='AgriSense_Unified_Integration_V2' or root.parent.name!='STEP07_ACTIVE' or root.is_symlink():raise ValueError('Unexpected Step07 project')
 if out!=(HERE/'OUTPUT').resolve() or out.exists():raise ValueError('Output exists or unexpected path; never rerun or overwrite')
 print('[1/4] Verifying kit, P6/G5A/G5B evidence, G5B output archive and all 292 source hashes',flush=True)
 kit=kit_check();sources=check_source(root);ev=evidence_check(root,a.p6_evidence,a.g5a_evidence,a.g5b_evidence,a.g5b_archive)
 db_before=db_snapshot(root)
 out.mkdir(parents=True,exist_ok=False)
 evidence={'gate':'GATE05_ACCEPTANCE','slice':'G5C_FAILURE_INTEGRATION_SAFETY_INPUT_OUTPUT',
   'created_at_utc':datetime.now(timezone.utc).isoformat(),'status':'NEEDS_REVIEW',
   'prior_p6_g5a_g5b_evidence_accepted':True,'accepted_g5b_real_model_weights_reused_from_snapshot':True,
   'g5c_live_model_inference_performed':False,'weather_live_network_called':False,
   'weather_injected_for_failure_tests':True,'source_files_pinned':sources,
   'kit_files_verified':kit,'evidence_files_verified':ev,
   'external_simulator_executed':False,'hardware_used':False,'field_approval':False,
   'gate05_complete':False,'gate06_authorized':False,'gate07_authorized':False,
   'project_source_unchanged':False,'project_database_unchanged':False,
   'full_regression':{'exit_code':None,'passed':None,'skipped':None},
   'g5c_cases':None,'output_zip_sha256':None,'capture_exit_code':None,'error':None}
 try:
  with tempfile.TemporaryDirectory(prefix='agrisense_g5c_') as temporary:
   t=Path(temporary)
   hist=t/'STEP07_ACTIVE/_GATES/GATE04_IMPLEMENTATION/M11C_DECISION_HISTORY';hist.mkdir(parents=True)
   e=os.environ.copy()
   for name in list(e):
    if name.startswith('AGRISENSE_ENABLE_') or name in ('AGRISENSE_DB_PATH','AGRISENSE_M11C_DB_PATH'):
     e.pop(name,None)
   e.update({key:'1' for key in (
    'AGRISENSE_ENABLE_DEV_SCOPED_V2','AGRISENSE_ENABLE_M11A_JOURNEY_BUNDLE',
    'AGRISENSE_ENABLE_M11B_DISEASE_BUNDLE','AGRISENSE_ENABLE_M11C_DECISION_HISTORY',
    'AGRISENSE_ENABLE_P2B_SENSOR_SCREEN','AGRISENSE_ENABLE_M10B_SIM_ACK',
    'AGRISENSE_ENABLE_M10C_VIRTUAL_FIXTURE')})
   e['AGRISENSE_DB_PATH']=str(t/'isolated_api.sqlite3')
   e['AGRISENSE_M11C_DB_PATH']=str(hist/'decision_history_m11c.sqlite3')
   e['PYTHONDONTWRITEBYTECODE']='1'
   e['PYTHONPATH']=str(root)+os.pathsep+e.get('PYTHONPATH','')
   # Full regression must retain the production default-OFF feature-flag state.
   # Only the independent capture process opts into guarded local endpoints.
   reg_env=e.copy()
   for key in list(reg_env):
    if key.startswith('AGRISENSE_ENABLE_'):reg_env.pop(key,None)
   print('[2/4] Full existing Windows regression with temporary DB isolation',flush=True)
   reg=subprocess.run([sys.executable,'-m','pytest','tests','-q','-p','no:cacheprovider'],
        cwd=root,env=reg_env,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=240)
   print(reg.stdout[-9500:],flush=True)
   reglog=out/'G5C_REGRESSION_LOG.txt';reglog.write_text(reg.stdout,encoding='utf-8')
   import re as _re
   m=_re.search(r'(\d+) passed,\s*(\d+) skipped',reg.stdout)
   evidence['full_regression']={'exit_code':reg.returncode,'passed':int(m.group(1)) if m else None,
    'skipped':int(m.group(2)) if m else None}
   print('[3/4] Capturing full HTTP requests/responses for 17 failure/safety/integration cases',flush=True)
   capture=t/'capture'
   process=subprocess.run([sys.executable,str(HERE/'G5C_EXECUTE_HTTP.py'),
      '--project',str(root),'--out',str(capture),'--g5b-archive',str(a.g5b_archive)],
      cwd=root,env=e,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=240)
   evidence['capture_exit_code']=process.returncode
   print(process.stdout[-11500:],flush=True)
   if capture.exists():
    (capture/'G5C_EXECUTION_LOG.txt').write_text(process.stdout,encoding='utf-8')
    count=capture/'G5C_CASE_COUNTS.json'
    if count.exists():evidence['g5c_cases']=load(count)
    archive=out/'AgriSense_Gate05_G5C_FULL_INPUT_OUTPUT.zip'
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=7) as z:
     for file in sorted(capture.rglob('*')):
      if file.is_file():z.write(file,file.relative_to(capture).as_posix())
    with zipfile.ZipFile(archive) as z:
     if z.testzip():raise RuntimeError('Output archive verification failed')
    evidence['output_zip_sha256']=sha(archive)
 except Exception as exc:
  evidence['error']=type(exc).__name__+': '+str(exc)[:500]
 finally:
  print('[4/4] Verifying all source hashes and project database remain unchanged',flush=True)
  try:check_source(root);evidence['project_source_unchanged']=True
  except Exception as exc:evidence['error']='POST_SOURCE_INTEGRITY '+str(exc)[:250]
  evidence['project_database_unchanged']=db_snapshot(root)==db_before
  count=evidence['g5c_cases'] or {};reg=evidence['full_regression']
  evidence['status']='PASS' if (
   reg['exit_code']==0 and reg['passed'] is not None and reg['passed']>=897 and
   reg['skipped'] == 2 and evidence['capture_exit_code']==0 and count.get('case_count')==17 and
   count.get('passed')==17 and count.get('needs_review')==0 and evidence['project_source_unchanged']
   and evidence['project_database_unchanged'] and evidence['output_zip_sha256'] is not None
  ) else 'NEEDS_REVIEW'
  write(out/'GATE05_G5C_WINDOWS_EVIDENCE.json',evidence)
  print('GATE05 G5C FULL INPUT/OUTPUT CAPTURE: '+evidence['status'],flush=True)
  print('EVIDENCE:',out/'GATE05_G5C_WINDOWS_EVIDENCE.json',flush=True)
  print('OUTPUT ZIP:',out/'AgriSense_Gate05_G5C_FULL_INPUT_OUTPUT.zip',flush=True)
 return 0 if evidence['status']=='PASS' else 1

if __name__=='__main__':raise SystemExit(main())
