"""Directive 10 exact negative and causal enforcement controls.

Inputs are temporary disposable fixtures only. No services, owner database,
network, production runtime, real model, or hardware is accessed.
"""
from __future__ import annotations
import copy,hashlib,json,sys,tempfile,unittest
from pathlib import Path
PROJECT=Path(__file__).resolve().parents[3];REPO_ROOT=PROJECT.parents[4]
DOCS=PROJECT/'docs/M3/parallel/P8-release-preparation';SCRIPTS=PROJECT/'scripts/parallel/p8_release_preparation'
sys.path.insert(0,str(SCRIPTS));sys.path.insert(0,str(PROJECT))
from closeout_guard import (CloseoutValidationError,require_documents,validate_links,validate_source_identity,
    validate_requirement_ids,validate_dependency_rows,validate_future_states,validate_claim_sources,
    validate_exact_manifest_membership,validate_manifest_entry,validate_artifact_identity)
from release_artifact_verifier import ArtifactVerificationError,verify_release_candidate

REPO_NAME='abdelrahmanmohamedhafez7-droid/Agrisence';REPO_ID=1465939392

def load_inventory():return json.loads((DOCS/'SOURCE_INVENTORY.json').read_text(encoding='utf-8'))
def load_matrix():return json.loads((DOCS/'FINAL_QUALIFICATION_MATRIX.json').read_text(encoding='utf-8'))
def req_ids(key):return load_matrix()['required_requirement_sets'][key]

def record(path,body,*,evidence=False,evidence_id='q-1'):
 r={'path':path,'bytes':len(body),'sha256':hashlib.sha256(body).hexdigest(),'mode':'0644','type':'regular-file'}
 if evidence:r.update({'evidence_id':evidence_id,'classification':'SYNTHETIC_FIXTURE_RESULT'})
 return r

def release_fixture(root:Path):
 contents={'contracts/c.json':b'contract','registry/r.json':b'registry','evidence/q.json':b'synthetic'};rows=[]
 for name,body in contents.items():
  p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(body);rows.append(record(name,body,evidence=name.startswith('evidence/')))
 arts,ev=rows[:2],rows[2:]
 trusted={'schema_version':2,'release_id':'synthetic-d10','release_version':'0.1.0-synthetic','repository':{'name':'fixture/repository','id':1},'executable':{'commit':'a'*40,'tree':'b'*40},'contract_sha256':arts[0]['sha256'],'registry_sha256':arts[1]['sha256'],'required_artifacts':arts,'required_qualification_evidence':ev}
 manifest={k:trusted[k] for k in ('schema_version','release_id','release_version','repository','executable','contract_sha256','registry_sha256')};manifest.update({'artifacts':arts,'qualification_evidence':ev});(root/'release-manifest.json').write_text(json.dumps(manifest),encoding='utf-8')
 return manifest,trusted

class Directive10NegativeControls(unittest.TestCase):
 def test_NC01_missing_required_document_rejected(self):
  with tempfile.TemporaryDirectory() as t:
   with self.assertRaises(CloseoutValidationError):require_documents(Path(t),('FINAL_CENTRAL_HANDOFF.md',))
 def test_NC02_broken_internal_link_rejected(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t);(p/'index.md').write_text('[missing](absent.md)')
   with self.assertRaises(CloseoutValidationError):validate_links(p)
 def test_NC03_incorrect_pinned_source_identity_rejected(self):
  reg=json.loads((DOCS/'ARCHITECTURE_SOURCE_REGISTER.json').read_text());row={**reg['sources'][0],'commit':reg['baseline_commit'],'blob':'0'*40}
  with self.assertRaises(CloseoutValidationError):validate_source_identity(row,REPO_ROOT)
 def test_NC04_missing_or_wrong_artifact_identity_version_rejected(self):
  with tempfile.TemporaryDirectory() as t:
   manifest,trusted=release_fixture(Path(t));manifest['release_version']='9.9.9'
   with self.assertRaises(CloseoutValidationError):validate_artifact_identity(manifest,trusted)
 def test_NC05_duplicate_requirement_id_rejected(self):
  rows=copy.deepcopy(load_matrix()['requirements']);rows.append(copy.deepcopy(rows[0]))
  with self.assertRaises(CloseoutValidationError):validate_requirement_ids(rows,req_ids('M5')+req_ids('G01_G06'))
 def test_NC06_missing_J1_J6_requirement_rejected(self):
  rows=copy.deepcopy(load_matrix()['requirements']);rows=[r for r in rows if r['id']!='J3']
  with self.assertRaises(CloseoutValidationError):validate_requirement_ids(rows,req_ids('J1_J6'))
 def test_NC07_missing_MOD01_MOD12_requirement_rejected(self):
  rows=copy.deepcopy(load_matrix()['requirements']);rows=[r for r in rows if r['id']!='MOD-07']
  with self.assertRaises(CloseoutValidationError):validate_requirement_ids(rows,req_ids('MOD_01_12'))
 def test_NC08_missing_M5_requirement_rejected(self):
  rows=copy.deepcopy(load_matrix()['requirements']);rows=[r for r in rows if r['id']!='M5-04']
  with self.assertRaises(CloseoutValidationError):validate_requirement_ids(rows,req_ids('M5'))
 def test_NC09_missing_mandatory_integration_dependency_rejected(self):
  rows=copy.deepcopy(load_matrix()['requirements']);rows[0]['dependencies']=[]
  with self.assertRaises(CloseoutValidationError):validate_dependency_rows(rows)
 def test_NC10_unexecuted_future_requirement_marked_PASS_rejected(self):
  rows=copy.deepcopy(load_matrix()['requirements']);rows[0]['current_acceptance_state']='PASS'
  with self.assertRaises(CloseoutValidationError):validate_future_states(rows)
 def test_NC11_unsupported_source_implemented_claim_rejected(self):
  claims=json.loads((DOCS/'FINAL_CLAIM_TRACEABILITY.json').read_text())['claims'];bad=copy.deepcopy(claims);bad[0]['classification']='SOURCE_IMPLEMENTED';bad[0]['source_refs']=[]
  with self.assertRaises(CloseoutValidationError):validate_claim_sources(bad,{r['id'] for r in json.loads((DOCS/'FINAL_CLAIM_TRACEABILITY.json').read_text())['source_records']})
 def test_NC12_unexpected_file_in_exact_manifest_scope_rejected(self):
  with self.assertRaises(CloseoutValidationError):validate_exact_manifest_membership(['a.txt'],['a.txt','unexpected.txt'])
 def test_NC13_wrong_manifest_byte_length_rejected(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t)/'a';p.write_bytes(b'abc');row=record('a',b'abc');row['bytes']=2
   with self.assertRaises(CloseoutValidationError):validate_manifest_entry(Path(t),row)
 def test_NC14_wrong_manifest_SHA256_rejected(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t)/'a';p.write_bytes(b'abc');row=record('a',b'abc');row['sha256']='0'*64
   with self.assertRaises(CloseoutValidationError):validate_manifest_entry(Path(t),row)
 def test_NC15_wrong_manifest_mode_rejected(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t)/'a';p.write_bytes(b'abc');p.chmod(0o600);row=record('a',b'abc');row['mode']='0644'
   with self.assertRaises(CloseoutValidationError):validate_manifest_entry(Path(t),row)

class Directive10CausalControls(unittest.TestCase):
 def test_CC01_required_ID_membership_guard_detects_mutation(self):
  rows=copy.deepcopy(load_matrix()['requirements']);required=req_ids('M5');validate_requirement_ids(rows,required)
  mutated=[r for r in rows if r['id']!='M5-03']
  with self.assertRaises(CloseoutValidationError):validate_requirement_ids(mutated,required)
 def test_CC02_future_qualification_state_guard_detects_mutation(self):
  rows=copy.deepcopy(load_matrix()['requirements']);validate_future_states(rows);target=next(r for r in rows if r['id']=='G01');target['current_acceptance_state']='PASS'
  with self.assertRaises(CloseoutValidationError):validate_future_states(rows)
 def test_CC03_manifest_integrity_guard_detects_mutation(self):
  with tempfile.TemporaryDirectory(prefix='p8-d10-causal-') as t:
   root=Path(t);target=root/'artifact.bin';target.write_bytes(b'original');row=record('artifact.bin',b'original');validate_manifest_entry(root,row);target.write_bytes(b'tampered')
   with self.assertRaises(CloseoutValidationError):validate_manifest_entry(root,row)

if __name__=='__main__':unittest.main()
