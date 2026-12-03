#!/usr/bin/env python3
"""Derive S3 execution-authority issues from measured stage evidence."""
import hashlib,json,os,subprocess,sys
from pathlib import Path
W=Path(sys.argv[1]); C=W/'checkout-parent/checkout'; B=C/'Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2'; OUT=W/'a3-runtime/evidence/cp01-b-r2'; ATTEMPT='CENTRAL-INTEGRATION-CP01-B-ARENA-ATTEMPT-002'
issues=[]; observations={}
def check(label,condition,detail=None):
 observations[label]={'pass':bool(condition),'detail':detail}
 if not condition: issues.append(label+(': '+str(detail) if detail is not None else ''))
def load(path):
 try: return json.loads(path.read_text())
 except (OSError,ValueError) as exc: issues.append(f'unreadable evidence {path.name}: {type(exc).__name__}'); return {}
def git(*a): return subprocess.check_output(['git','-C',str(C),*a],text=True).strip()
check('repository_subject',git('rev-parse','HEAD')=='9055dcc85cfc237aa731f6503ed47337d3965b81' and git('rev-parse','HEAD^{tree}')=='0c1d851b5517dcd974e79872b1def0e6c497fcc6')
check('repository_clean',not git('status','--porcelain=v1','--untracked-files=all'))
authority=load(W/'orchestration/fresh-reentry-authority.json'); check('fresh_authority',authority.get('R2_REENTRY_AUTHORITY')=='PASS' and authority.get('attempt_id')==ATTEMPT and authority.get('runtime_identity_manifest_sha256')==hashlib.sha256((W/'orchestration/r2-runtime-identity.json').read_bytes()).hexdigest())
control=load(OUT/'controls-verdict.json'); check('a3_controls',control.get('CP01B_A3_CONTROLS')=='PASS' and control.get('controls')==121 and control.get('passed')==121)
labels=['focused-s4','focused-workflows','focused-s1','focused-s2','s3-proof-cases','generator-check']; run_ids=[]; db_paths=[]
for label in labels:
 verdict=load(OUT/f'{label}-verdict.json'); check(label+'_wrapper',verdict.get('CP01_WRAPPED_RUN')=='PASS' and verdict.get('child_status')==0 and verdict.get('overall_status')==0 and verdict.get('post_state_status')=='PASS')
 for kind in ('producer','verifier','stage'):
  try: rc=int((OUT/f'{label}.{kind}-exit').read_text().strip())
  except (OSError,ValueError): rc=-1
  check(f'{label}_{kind}_exit',rc==0,rc)
 for suffix in ('log','command.txt'):
  check(f'{label}_{suffix}_persistence',(OUT/f'{label}.{suffix}').is_file() and (OUT/f'{label}.{suffix}').stat().st_size>0)
 protected=load(OUT/f'{label}.protected.json'); check(label+'_protected',protected.get('CP01_PROTECTED_INTEGRITY')=='PASS' and not protected.get('failures'))
 if verdict.get('run_id'): run_ids.append(verdict['run_id'])
 if verdict.get('db_path'): db_paths.append(verdict['db_path'])
check('unique_run_identities',len(run_ids)==len(labels) and len(set(run_ids))==len(labels),run_ids)
check('unique_private_database_assignments',len(db_paths)==len(labels) and len(set(db_paths))==len(labels) and all(str(W/'a3-runtime/db-assignments') in x for x in db_paths),db_paths)
for suffix in ('','-wal','-shm','-journal'):
 p=B/'data'/('agrisense_state.sqlite3'+suffix); check('default_db_absent'+suffix,not p.exists() and not p.is_symlink())
check('parent_database_environment','AGRISENSE_DB_PATH' not in os.environ and 'AGRISENCE_DB_PATH' not in os.environ)
result={'R2_MEASURED_EXECUTION_ISSUES':'PASS' if not issues else 'FAIL','attempt_id':ATTEMPT,'context':'authoritative','fresh_execution':True,'fixture_only':False,'issues':issues,'observations':observations,'run_ids':run_ids,'database_paths':db_paths,'derivation':'Computed from actual repository, authority, control, wrapper, exit, evidence, protected-state, assignment and DB observations; never prepopulated.'}
(OUT/'execution-issues.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n'); print(json.dumps({'verdict':result['R2_MEASURED_EXECUTION_ISSUES'],'issue_count':len(issues),'observations':len(observations)},sort_keys=True)); raise SystemExit(0 if not issues else 1)
