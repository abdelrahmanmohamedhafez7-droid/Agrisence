"""Host-only destructive-free controls. Never imports or probes app modules."""
from __future__ import annotations
import hashlib, os, sys, tempfile, unittest
from pathlib import Path
from r1prep.qualification import (NATIVE_PATHS, ARCHIVE_SHA256, RECIPE_SHA256,
 AttemptContract, native_measure, native_identity_record, verify_native_identity,
 historical_comparison, verify_pinned_files, git_identity, RUNTIME_PINNED_FILES, PTH_SHA256, validate_venv_interpreter, BUILD_TOOLS_FREEZE_SHA256, PACKAGE_FREEZE_SHA256, PACKAGE_FREEZE_ENTRIES)
from r1prep.linkage import validate_native_identity
from r1prep.orchestration import run_host_only, StageFailure
from r1prep.diagnostics import production_signatures, trusted_farm_timezone, HISTORICAL_FAILED_NODE_IDS
from r1prep.authority import require_trusted_outer_approval


def disposable_runtime(parent:Path,head='a'*40,tree='b'*40):
 parent.mkdir(parents=True,exist_ok=True);root=parent/'attempt';root.mkdir(mode=0o700);os.chmod(root,0o700)
 (root/'runtime').mkdir(mode=0o700)
 for key,rel in NATIVE_PATHS.items():
  p=root/rel;p.parent.mkdir(parents=True,exist_ok=True)
  for part in [p.parent,*p.parent.parents]:
   if part==root.parent:break
   os.chmod(part,0o700)
  if key=='python':p.write_bytes(b'candidate-python-bytes');p.chmod(0o700)
  else:p.write_bytes((key+'-native-object').encode());p.chmod(0o600)
 marker={'schema':'cp01b-r1-attempt-v1','attempt_id':'test-attempt','candidate_head':head,'candidate_tree':tree,'runtime_relative_path':'runtime'}
 (root/'.cp01b-attempt.json').write_text(__import__('json').dumps(marker,sort_keys=True));(root/'.cp01b-attempt.json').chmod(0o600)
 return root,AttemptContract(root,'test-attempt',head,tree)

class NativeIdentityTests(unittest.TestCase):
 def test_real_files_measure_and_consumers_share_logical_digest_schema(self):
  with tempfile.TemporaryDirectory() as td:
   root,contract=disposable_runtime(Path(td));identity=native_measure(root,contract)
   self.assertEqual(set(identity),set(NATIVE_PATHS))
   expected={k:hashlib.sha256((k+'-native-object').encode()).hexdigest() for k in NATIVE_PATHS if k!='python'}
   expected['python']=hashlib.sha256(b'candidate-python-bytes').hexdigest()
   self.assertEqual(identity,expected)
   self.assertEqual(validate_native_identity(identity),identity)
   record=native_identity_record(root,contract)
   self.assertEqual(record['artifacts'],identity)
   self.assertEqual(record['schema'],'cp01b-r1-native-logical-map-v1')
   self.assertTrue(all(len(v)==64 for v in historical_comparison(identity).values() if isinstance(v,str)))
 def test_missing_and_altered_files_fail_through_measurer_and_consumer(self):
  with tempfile.TemporaryDirectory() as td:
   root,contract=disposable_runtime(Path(td));p=root/NATIVE_PATHS['libcrypto'];p.unlink()
   with self.assertRaisesRegex(ValueError,'missing'):native_measure(root,contract)
   identity={k:'a'*64 for k in NATIVE_PATHS};identity['unknown']='b'*64
   with self.assertRaisesRegex(ValueError,'exactly'):validate_native_identity(identity)
   root,contract=disposable_runtime(Path(td)/'second');p=root/NATIVE_PATHS['libcrypto'];p.write_bytes(b'changed')
   got=native_measure(root,contract);want=dict(got);want['libcrypto']='0'*64
   with self.assertRaisesRegex(ValueError,'differs'):validate_native_identity(got,want)
 def test_root_contract_rejects_wrong_attempt_and_marker_substitution(self):
  with tempfile.TemporaryDirectory() as td:
   root,contract=disposable_runtime(Path(td)/'first');other,other_contract=disposable_runtime(Path(td)/'other')
   with self.assertRaisesRegex(ValueError,'does not match trusted outer contract'):native_measure(other,contract)
   marker=root/'.cp01b-attempt.json';marker.write_text('{"schema":"cp01b-r1-attempt-v1","attempt_id":"substituted","candidate_head":"'+('a'*40)+'","candidate_tree":"'+('b'*40)+'","runtime_relative_path":"runtime"}');marker.chmod(0o600)
   with self.assertRaisesRegex(ValueError,'differs from trusted outer contract'):native_measure(root,contract)
 def test_malformed_and_out_of_root_links_fail_closed(self):
  with tempfile.TemporaryDirectory() as td:
   root,contract=disposable_runtime(Path(td));bad={k:'z'*64 for k in NATIVE_PATHS}
   with self.assertRaisesRegex(ValueError,'malformed'):validate_native_identity(bad)
   p=root/NATIVE_PATHS['python'];p.unlink();outside=Path(td)/'outside';outside.write_bytes(b'escape');p.symlink_to(outside)
   with self.assertRaisesRegex(ValueError,'escapes'):native_measure(root,contract)
 def test_symlink_loop_and_unapproved_soname_target_fail(self):
  with tempfile.TemporaryDirectory() as td:
   root,contract=disposable_runtime(Path(td)/'loop');p=root/NATIVE_PATHS['python'];p.unlink();p.symlink_to(p.name)
   with self.assertRaisesRegex(ValueError,'loop'):native_measure(root,contract)
   root,contract=disposable_runtime(Path(td)/'soname');p=root/NATIVE_PATHS['libssl'];p.unlink();target=p.with_name('libssl.so.3.pwn');target.write_bytes(b'not-approved');target.chmod(0o600);p.symlink_to(target.name)
   with self.assertRaisesRegex(ValueError,'unapproved versioned SONAME'):native_measure(root,contract)
 def test_approved_versioned_soname_link_is_measured_not_treated_as_digest(self):
  with tempfile.TemporaryDirectory() as td:
   root,contract=disposable_runtime(Path(td));p=root/NATIVE_PATHS['libssl'];p.unlink()
   target=p.with_name('libssl.so.3.0.0');target.write_bytes(b'openssl-native');target.chmod(0o600);p.symlink_to(target.name)
   identity=native_measure(root,contract)
   self.assertEqual(identity['libssl'],hashlib.sha256(b'openssl-native').hexdigest())
   self.assertEqual(native_identity_record(root,contract)['resolved_paths']['libssl'],str(target.relative_to(root)))
 def test_venv_interpreter_must_be_exact_copy_or_symlink_to_candidate(self):
  with tempfile.TemporaryDirectory() as td:
   root,contract=disposable_runtime(Path(td));base=root/NATIVE_PATHS['python'];venv=root/'runtime/venv/bin/python';venv.parent.mkdir(parents=True,mode=0o700);venv.parent.parent.chmod(0o700);venv.parent.chmod(0o700)
   venv.symlink_to('../../python312/bin/python3.12')
   self.assertEqual(validate_venv_interpreter(root,contract)['kind'],'symlink-to-base')
   venv.unlink();venv.write_bytes(base.read_bytes());venv.chmod(0o700)
   self.assertEqual(validate_venv_interpreter(root,contract)['kind'],'exact-byte-copy')
   venv.write_bytes(b'changed interpreter')
   with self.assertRaisesRegex(ValueError,'differ'):validate_venv_interpreter(root,contract)
 def test_pinned_file_verification_is_separate_and_causal(self):
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);(root/'recipe').write_bytes(b'one');pin=hashlib.sha256(b'one').hexdigest()
   self.assertEqual(verify_pinned_files(root,{'recipe':pin}),{'recipe':pin})
   with self.assertRaisesRegex(ValueError,'mismatch'):verify_pinned_files(root,{'recipe':'0'*64})
   with self.assertRaisesRegex(ValueError,'malformed'):verify_pinned_files(root,{'recipe':'nope'})
 def test_all_archive_recipe_pins_remain_explicit(self):
  self.assertEqual(len(ARCHIVE_SHA256),11);self.assertEqual(len(RECIPE_SHA256),4)
  self.assertNotIn('pth',NATIVE_PATHS)
  self.assertEqual(RUNTIME_PINNED_FILES['runtime/venv/lib/python3.12/site-packages/distutils-precedence.pth'],PTH_SHA256)
  doc=(Path(__file__).resolve().parents[1]/'F03_Future_Acquisition_and_Build_Dispatch.md').read_text()
  self.assertTrue(all(value in doc for value in (*ARCHIVE_SHA256.values(),*RECIPE_SHA256.values(),BUILD_TOOLS_FREEZE_SHA256,PACKAGE_FREEZE_SHA256)))
  self.assertEqual(PACKAGE_FREEZE_ENTRIES,123)
 def test_diagnostic_source_contract_and_missing_trusted_timezone_fail_closed(self):
  backend=Path(__file__).resolve().parents[7]
  signatures=production_signatures(backend/'services/pump_simulation.py',backend/'services/weather_provider.py',backend/'services/persistence.py')
  pump_names={f['name'] for f in signatures['pump']['functions']}
  weather_names={f['name'] for f in signatures['weather']['functions']}
  self.assertTrue({'_trusted_farm_timezone','_local_day','_usage_today_and_lifetime'}<=pump_names)
  self.assertIn('trusted_farm_timezone',weather_names)
  self.assertEqual({x['table'] for x in signatures['persistence']['pump_tables']},{'pump_simulation_operations','pump_simulation_events','pump_simulation_policies','pump_simulation_cycles'})
  self.assertTrue(all(x['sql_sha256'] for x in signatures['persistence']['pump_tables']))
  self.assertEqual(len(HISTORICAL_FAILED_NODE_IDS),9)
  with self.assertRaisesRegex(ValueError,'map is empty'):
   trusted_farm_timezone(backend/'config/farm_locations.json','al_zahra')

class OrchestrationTests(unittest.TestCase):
 def test_application_authority_and_dispatch_remain_disabled(self):
  class Boundary:
   called=False
   def authorize(self,*args):self.called=True
  boundary=Boundary()
  with self.assertRaisesRegex(PermissionError,'compile-time disabled'):
   require_trusted_outer_approval(boundary,{}, {'scope':'CORRELATION_NOT_AUTHORIZATION'})
  self.assertFalse(boundary.called)
 def test_connected_real_subprocess_host_only_path_and_all_causal_failures(self):
  repo=Path(__file__).resolve().parents[12]
  head,tree=git_identity(repo)
  with tempfile.TemporaryDirectory() as td:
   root,contract=disposable_runtime(Path(td)/'attempt',head,tree)
   identity=native_measure(root,contract)
   control=Path(td)/'host-controls.txt';control.write_text('host-only controls completed; no application imports\\n')
   digest=hashlib.sha256(control.read_bytes()).hexdigest()
   args=dict(repo=repo,attempt_root=root,contract=contract,expected_identity=identity,control_file=control,control_sha256=digest)
   with self.assertRaises(TypeError):run_host_only(**args,command=['python','-m','pytest'])
   result=run_host_only(**args)
   self.assertEqual(result['status'],'HOST_ONLY_SUBSTITUTES_PASS')
   self.assertEqual((result['candidate_head'],result['candidate_tree']),(head,tree))
   self.assertEqual([x['stage'] for x in result['stages']],['candidate','measurement','control','summary'])
   self.assertTrue(all(x['returncode']==0 and x['stdout_sha256'] for x in result['stages']))
   for failure in ('candidate','measurement','control','summary','malformed','timeout','missing-observation'):
    with self.subTest(failure=failure),self.assertRaises(StageFailure) as caught:run_host_only(**args,failure=failure)
    failed_stage='control' if failure=='malformed' else ('candidate' if failure=='timeout' else ('measurement' if failure=='missing-observation' else failure))
    self.assertEqual(caught.exception.stage,failed_stage)
    self.assertEqual(caught.exception.completed_stages,tuple(('candidate','measurement','control','summary')[:('candidate','measurement','control','summary').index(failed_stage)]))

if __name__=='__main__':unittest.main(verbosity=2)
