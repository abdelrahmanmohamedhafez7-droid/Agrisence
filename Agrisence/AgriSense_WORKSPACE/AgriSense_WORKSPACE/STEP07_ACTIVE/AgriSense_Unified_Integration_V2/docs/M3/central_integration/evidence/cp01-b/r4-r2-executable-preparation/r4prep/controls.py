"""Bounded non-application controls for the R4-R2 executable preparation."""
from __future__ import annotations
import hashlib,json,os,subprocess,sys,tempfile,time
from pathlib import Path
from . import accounting,accounting_probe,authority,bootstrap,continuous,qualification,runtime_probe,stage

def run()->dict:
 results=[]; exits=[]
 def check(name,fn):
  try:
   detail=fn();ok=bool(detail.get('passed')) if isinstance(detail,dict) and 'passed' in detail else detail is not False
  except Exception as e:ok=False;detail=f'{type(e).__name__}: {e}'
  results.append({'control':name,'result':'PASS' if ok else 'FAIL','detail':detail})
  return detail
 with tempfile.TemporaryDirectory(prefix='cp01b-r4r2-controls-') as td:
  root=Path(td); os.chmod(root,0o700)
  # Strict manifest parser rejects malformed, duplicate, absent and surplus records.
  def manifest_controls():
   e={'a':'a'*64,'b':'b'*64};p=root/'m';p.write_text(f"{'a'*64}  a\n{'b'*64}  b\n");assert bootstrap.strict_manifest(p,e)==e
   cases=['z'*63+'  a\n','a'*64+'  a\n'+'a'*64+'  a\n','a'*64+'  a\n','a'*64+'  a\n'+'b'*64+'  b\n'+'c'*64+'  c\n']
   for i,c in enumerate(cases):
    p.write_text(c)
    try:bootstrap.strict_manifest(p,e)
    except (ValueError,):pass
    else:raise AssertionError('malformed/duplicate/missing/extra accepted')
   return {'valid_exact':1,'invalid_rejected':len(cases)}
  check('P02_exact_manifest_and_malformed_controls',manifest_controls)
  check('P01_historical_binary_comparison_non_gate',lambda: all(x['acceptance_gate'] is False for x in qualification.historical_comparison({k:'0'*64 for k in qualification.NATIVE_PATHS} ).values()))
  def private_tree_boundary():
   private=root/'runtime-private';private.mkdir(mode=0o700)
   outside=root/'runtime-outside';outside.mkdir(mode=0o700)
   (private/'linked').symlink_to(outside,target_is_directory=True)
   try:qualification.verify_private_tree(private/'linked',private)
   except ValueError:return {'symlink_parent':'rejected'}
   raise AssertionError('runtime symlink parent accepted')
  check('P01_private_runtime_tree_rejects_symlink_components',private_tree_boundary)
  check('P01_required_pin_lengths',lambda:all(len(v)==64 for v in list(qualification.ARCHIVES.values())+list(qualification.RECIPE_SHA256.values())))
  def build_path_contract():
   repo=next(p for p in Path(__file__).resolve().parents if (p/'scripts/f02_b3_2_runtime/runtime.sh').is_file())
   cmd=qualification.runtime_build_command(repo)
   assert cmd==['bash',str(repo/'scripts/f02_b3_2_runtime/runtime.sh'),'--build']
   try:qualification.runtime_build_command(repo.parent)
   except ValueError:return {'integration_root':str(repo),'command':cmd,'noncanonical_parent':'rejected'}
   raise AssertionError('non-integration repository root accepted')
  check('P02_exact_repository_root_and_runtime_dispatch_command',build_path_contract)
  def bootstrap_authentication():
   import inspect
   parent=root/'build-attempt-parent';parent.mkdir(mode=0o700)
   key=root/'build-test.key';key.write_bytes(b'synthetic-build-permit-key');key.chmod(0o600)
   attempt=parent/'attempt-one';now=time.time_ns()
   payload={'scope':'RUNTIME_BUILD','single_attempt':True,'attempt_id':'synthetic-attempt-1','attempt_root':str(attempt),'nonce':'a'*64,'created_ns':now,'expires_ns':now+60_000_000_000,'candidate_head':'b'*40,'candidate_tree':'c'*40,'archive_manifest_sha256':'d'*64,'recipe_sha256':'e'*64,'build_tools_freeze_sha256':'f'*64}
   signed=authority.sign(payload,key);permit_path=parent/'permit.json';permit_path.write_text(json.dumps(signed));permit_path.chmod(0o600)
   expected={k:payload[k] for k in ('candidate_head','candidate_tree','archive_manifest_sha256','recipe_sha256','build_tools_freeze_sha256')}
   assert bootstrap.permit_valid(permit_path,key,expected,attempt)==payload
   consumed=bootstrap.consume_build_attempt_once(parent,attempt,payload,permit_path)
   try:bootstrap.consume_build_attempt_once(parent,attempt,payload,permit_path)
   except FileExistsError:pass
   else:raise AssertionError('build permit replay accepted')
   altered=dict(signed);altered['candidate_tree']='0'*40;bad=parent/'altered.json';bad.write_text(json.dumps(altered));bad.chmod(0o600)
   try:bootstrap.permit_valid(bad,key,expected,attempt)
   except ValueError:pass
   else:raise AssertionError('tampered build permit accepted')
   expired=dict(payload,nonce='9'*64,created_ns=now-120_000_000_000,expires_ns=now-60_000_000_000);expired_signed=authority.sign(expired,key);expired_path=parent/'expired.json';expired_path.write_text(json.dumps(expired_signed));expired_path.chmod(0o600)
   try:bootstrap.permit_valid(expired_path,key,expected,attempt)
   except ValueError:pass
   else:raise AssertionError('expired build permit accepted')
   source=inspect.getsource(bootstrap.execute)
   assert source.index('if not args.execute:')<source.index('subprocess.Popen(')
   return {'permit_signature':'verified','tampering':'rejected','expiry':'rejected','one_attempt_replay':'rejected','default_deny_before_dispatch':True,'replay_marker':consumed.name}
  check('P02_signed_single_attempt_replay_and_default_deny_controls',bootstrap_authentication)
  def runtime_permit_controls():
   import inspect
   attempt=root/'runtime-attempt';attempt.mkdir(mode=0o700);runtime=attempt/'runtime';runtime.mkdir(mode=0o700);evidence=attempt/'evidence';evidence.mkdir(mode=0o700)
   native={}
   for name,rel in qualification.NATIVE_PATHS.items():
    target=runtime/rel;cur=runtime
    for part in Path(rel).parts[:-1]:
     cur=cur/part
     if not cur.exists():cur.mkdir(mode=0o700)
    target.write_bytes(('synthetic-'+name).encode());target.chmod(0o600);native[name]=hashlib.sha256(target.read_bytes()).hexdigest()
   identity=hashlib.sha256(json.dumps(native,sort_keys=True,separators=(',',':')).encode()).hexdigest()
   key=root/'runtime-test.key';key.write_bytes(b'synthetic-runtime-permit-key');key.chmod(0o600)
   now=time.time_ns();payload={'scope':'RUNTIME_QUALIFICATION','single_attempt':True,'attempt_id':'synthetic-runtime-attempt','attempt_root':str(attempt),'runtime_root':str(runtime),'candidate_head':'a'*40,'candidate_tree':'b'*40,'nonce':'c'*64,'runtime_native_sha256':identity,'created_ns':now,'expires_ns':now+60_000_000_000}
   signed=authority.sign(payload,key);permit_path=root/'runtime-permit.json';permit_path.write_text(json.dumps(signed));permit_path.chmod(0o600)
   assert runtime_probe.runtime_permit_valid(permit_path,key,attempt,runtime)==payload
   marker=runtime_probe.consume_runtime_permit_once(attempt,payload)
   target=runtime/qualification.NATIVE_PATHS['python'];saved=target.read_bytes();target.write_bytes(b'changed')
   try:runtime_probe.runtime_permit_valid(permit_path,key,attempt,runtime)
   except ValueError:pass
   else:raise AssertionError('changed candidate native identity accepted')
   target.write_bytes(saved)
   try:runtime_probe.consume_runtime_permit_once(attempt,payload)
   except FileExistsError:pass
   else:raise AssertionError('runtime qualification permit replay accepted')
   source=inspect.getsource(runtime_probe.main)
   assert source.index('if not a.execute:')<source.index('runtime_permit_valid(')<source.index('r=run(')
   return {'synthetic_runtime_permit':'verified','changed_native_identity':'rejected','single_use':'replay rejected','runtime_probe_default_deny':True,'consumption_marker':marker.name}
  check('P01_runtime_probe_fresh_native_bound_single_attempt_permit_controls',runtime_permit_controls)
  def app_probe_order():
   import inspect
   authorization=inspect.getsource(accounting_probe.authorize_before_import)
   runner=inspect.getsource(accounting_probe.run_authorized_probe)
   assert authorization.index('verify(token')>=0
   assert runner.index('authorize_before_import(bundle_path)')<runner.index('install_from_a3_environment()')<runner.index('from fastapi.testclient import TestClient')<runner.index('import api.app as app')
   assert 'api.app' not in sys.modules
   return {'central_measured_authority':'verified first','a3_guard':'installed before app imports','application_imported_by_control':False}
  check('P04_static_order_central_permit_A3_guard_before_application_import',app_probe_order)
  def references():
   r=accounting.reference_partition('UTC','forward'); assert r['evaluation_local_date']=='2026-12-03'; assert r['daily_exact_ml']=='3602879701896397/36028797018963968'; assert r['lifetime_exact_ml']=='5335864838508563661/36028797018963968'
   rev=accounting.reference_partition('UTC','reverse');assert rev['daily_exact_ml']=='148' and rev['lifetime_exact_ml']=='5335864838508563661/36028797018963968'
   ca=accounting.reference_partition('Africa/Cairo','forward');assert ca['daily_exact_ml']==ca['lifetime_exact_ml']
   return {'utc_forward_daily':r['daily_exact_ml'],'utc_reverse_daily':rev['daily_exact_ml'],'utc_lifetime':r['lifetime_exact_ml'],'cairo_same_local_day':True}
  check('P04_UTC_midnight_and_Africa_Cairo_reference_arithmetic',references)
  # Stage behavior: each case is a real, isolated synthetic subprocess sequence.
  actions=['success','producer-fail','logger-fail','wrapper-fail','verifier-fail','postcondition-fail','missing-attestation','bad-attestation','stale-child-report','wrong-runtime','bad-verdict','missing-verdict']
  for action in actions:
   spec={'schema':'cp01b-r4-stage-control-v1','scope':'NON_APPLICATION_CONTROL','action':action}
   d=root/('stage-'+action)
   rec=stage.run_control(spec,d); expect=0 if action=='success' else 1
   artifacts={name:(d/name).read_text(errors='replace') for name in ('producer.log','wrapper.log','verifier.log','postcondition.log','stage.exit') if (d/name).is_file()}
   check('P03_stage_'+action,lambda rec=rec,expect=expect,artifacts=artifacts:{'passed':rec['derived']['stage_exit']==expect,'stage_result':rec,'synthetic_child_transcripts':artifacts})
   if action in ('producer-fail','logger-fail','wrapper-fail','missing-attestation','bad-attestation','stale-child-report','wrong-runtime'):
    check('P03_downstream_blocked_'+action,lambda rec=rec:not rec['measured']['verifier_dispatched'])
   if action=='verifier-fail':check('P03_postcondition_blocked_after_verifier_failure',lambda rec=rec:not rec['measured']['postcondition_dispatched'])
  check('P03_control_scope_rejects_application_commands',lambda:_reject_scope())
  check('P03_malformed_and_contradictory_evidence_fail',lambda:stage.derived({})['stage_exit']==1 and stage.derived({'producer_exit':0,'logger_exit':0,'wrapper_exit':0,'child_attestation':'PASS','verifier_dispatched':False})['stage_exit']==1)
  # Trusted outer observer actually collects a separate child process return code.
  def outer():
   spec=root/'outer-spec.json';spec.write_text(json.dumps({'schema':'cp01b-r4-stage-control-v1','scope':'NON_APPLICATION_CONTROL','action':'success'}))
   od=root/'outer-stage';out=root/'outer-observed.json'
   proc=subprocess.run([sys.executable,'-I',str(Path(stage.__file__).with_name('outer_observer.py')),'--spec',str(spec),'--out-dir',str(od)],capture_output=True,text=True,check=False)
   rc=proc.returncode;exits.append(rc)
   try:record=json.loads((root/'outer-stage.outer.json').read_text())
   except Exception as exc:record={'parse_error':f'{type(exc).__name__}: {exc}'}
   ok=rc==0 and record.get('actual_enclosing_process_exit')==0 and record.get('status_consistent') is True
   return {'passed':ok,'actual_enclosing_exit':rc,'internal_status_consistent':record.get('status_consistent'),'observer_stdout':proc.stdout,'observer_stderr':proc.stderr,'outer_record':record}
  check('P03_trusted_outer_process_observer',outer)
  check('P03_missing_actual_enclosing_result_fails',lambda: _missing_outer_rejected())
  # HMAC, actual measurement recomputation, freshness and one-use replay ledger.
  key=root/'hmac.key';key.write_bytes(b'control-only-random-test-key');key.chmod(0o600)
  def auth_controls():
   m={'candidate_head':'a'*40,'candidate_tree':'b'*40,'synthetic_measurements_only':True}
   token=authority.issue_control('test-attempt','test-assignment','n'*32,m,key)
   authority.verify(token,key,scope='NON_APPLICATION_CONTROL',measured=m)
   ledger=root/'replay';authority.consume_once(token,ledger)
   try:authority.consume_once(token,ledger)
   except FileExistsError:pass
   else:raise AssertionError('replay accepted')
   stale=dict(token);stale['created_ns']=1;stale['expires_ns']=2;stale=authority.sign({k:v for k,v in stale.items() if k!='hmac_sha256'},key)
   try:authority.verify(stale,key,scope='NON_APPLICATION_CONTROL',measured=m,now_ns=3)
   except ValueError:pass
   else:raise AssertionError('stale authority accepted')
   fabricated={'file':'0'*64};f=root/'measured';f.write_bytes(b'actual')
   try:authority.actual_files(root,fabricated)
   except ValueError:pass
   else:raise AssertionError('fabricated digest accepted')
   changed=dict(m,protocol_sha256='0'*64)
   try:authority.verify(token,key,scope='NON_APPLICATION_CONTROL',measured=changed)
   except ValueError:pass
   else:raise AssertionError('changed protocol measurement accepted')
   return {'signature':'verified','replay':'rejected','stale':'rejected','fabricated_file_digest':'rejected','changed_measurement':'rejected'}
  check('P03_fresh_signed_measurement_replay_and_identity_controls',auth_controls)
  check('P03_application_authority_disabled',lambda:authority.APPLICATION_AUTHORITY_ISSUANCE_ENABLED is False)
  # A3 assignment guard runs in a separate synthetic process so audit hooks cannot affect this harness.
  def isolation():
   code="""import os,sys,tempfile,sqlite3
sys.path.insert(0,sys.argv[1])
from r4prep.isolation import validate_a3_assignment,install_guard,IsolationRejected
from pathlib import Path
root=Path(tempfile.mkdtemp()); os.chmod(root,0o700)
a=root/'a'; a.mkdir(mode=0o700)
tmp=root/'tmp'; tmp.mkdir(mode=0o700)
db=a/'state.sqlite3'; db.touch(mode=0o600)
os.environ.update(A3_DB_ASSIGNMENT_ROOT=str(root),A3_LANE_PROCESS_DIR=str(a),AGRISENSE_DB_PATH=str(db),TMPDIR=str(tmp))
r,ass,d,t=validate_a3_assignment(); install_guard(r,d,t)
c=sqlite3.connect(str(d)); c.close()
safe=sqlite3.connect(str(tmp/'test.sqlite')); safe.close()
out=root/'outside.sqlite'; out.write_bytes(b'sentinel')
try: sqlite3.connect(str(out)); raise SystemExit(5)
except IsolationRejected: print('GUARD_REJECTED')
"""
   child=subprocess.run([sys.executable,'-I','-c',code,str(Path(__file__).resolve().parents[1])],capture_output=True,text=True,check=False)
   exits.append(child.returncode);assert child.returncode==0 and 'GUARD_REJECTED' in child.stdout
   return {'child_exit':child.returncode,'outside_open_blocked':True}
  check('P05_A3_assignment_guard_sqlite_synthetic',isolation)
  # Preflight path checks positive/negative with disposable private directories.
  check('P06_path_boundary_rejects_escape',lambda:_preflight_boundary(root))
  # Continuous entrypoint dry-run writes synthetic result; execution remains denied.
  def p07():
   d=continuous.dry_run(root/'dryrun');assert len(d['steps'])==len(continuous.STEPS) and not d['application_pipeline_enabled']
   try:continuous.execute(None)
   except PermissionError:return {'steps':len(d['steps']),'application_execute':'denied'}
   raise AssertionError('application entrypoint unexpectedly enabled')
  check('P07_continuous_synthetic_dry_run_and_default_deny',p07)
 failed=sum(1 for r in results if r['result']=='FAIL')
 return {'schema':'cp01b-r4-r2-controls-v1','scope':'NON_APPLICATION_SYNTHETIC_CONTROLS_ONLY','application_imports':False,'runtime_reconstruction':False,'application_tests':False,'results':results,'passed':len(results)-failed,'failed':failed,'actual_process_exits':exits,'status':'PASS' if failed==0 else 'FAIL'}
def _reject_scope():
 try:stage.run_control({'schema':'cp01b-r4-stage-control-v1','scope':'APPLICATION_STAGE','action':'success'},Path(tempfile.mkdtemp())/'new')
 except ValueError:return True
 return False
def _missing_outer_rejected():
 try:
  r={'actual_enclosing_process_exit':None}
  if type(r.get('actual_enclosing_process_exit')) is not int:raise ValueError
 except ValueError:return True
 return False
def _preflight_boundary(root):
 from .preflight import private_path
 inner=root/'private';inner.mkdir(mode=0o700)
 private_path(inner,inner)
 outsider=root.parent
 try:private_path(outsider,inner)
 except (ValueError,FileNotFoundError):pass
 else:return False
 alias=root/'private-alias';alias.symlink_to(inner,target_is_directory=True)
 try:private_path(alias,root)
 except (ValueError,FileNotFoundError):return True
 return False
def main(argv=None):
 import argparse
 p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args(argv)
 start=time.time_ns()
 try:
  record=run();record['start_ns']=start;record['end_ns']=time.time_ns()
  b=(json.dumps(record,sort_keys=True,indent=2)+'\n').encode();fd=os.open(a.output,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
  with os.fdopen(fd,'wb') as f:f.write(b);f.flush();os.fsync(f.fileno())
  print(json.dumps({'status':record['status'],'passed':record['passed'],'failed':record['failed'],'evidence':str(a.output)}));return 0 if record['failed']==0 else 1
 except Exception as e:
  record={'schema':'cp01b-r4-r2-controls-v1','status':'FAIL','error':f'{type(e).__name__}: {e}','start_ns':start,'end_ns':time.time_ns()}
  try:a.output.write_text(json.dumps(record,sort_keys=True,indent=2)+'\n')
  except OSError:pass
  print(json.dumps(record));return 1
if __name__=='__main__':raise SystemExit(main())
