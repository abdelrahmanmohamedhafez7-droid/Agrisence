#!/usr/bin/env python3
"""Build an exact, path-limited CP04 candidate manifest including ignored logs.

The generated manifest self-excludes and excludes its post-publication identity
receipt to avoid circular hashes. All other regular files under the three P8
allowlisted namespaces are enumerated by path, mode, size and SHA-256.
"""
from __future__ import annotations
import hashlib,json,os,subprocess,stat
from pathlib import Path

ROOT=Path(__file__).resolve().parents[8]  # repo root
PROJECT=Path(__file__).resolve().parents[3] # AgriSense_Unified_Integration_V2
DOCS=PROJECT/'docs/M3/parallel/P8-release-preparation'
MANIFEST=DOCS/'CP04_CANDIDATE_MANIFEST.json'
RECEIPT=DOCS/'evidence/P8-CP04/ACTIVE_MANIFEST_IDENTITY.json'
PREFIXES=('docs/M3/parallel/P8-release-preparation/','scripts/parallel/p8_release_preparation/','tests/parallel/p8_release_preparation/')
BASE='629ea02f6af32b5ebeeaf288c84c258a7fed4a95'
EXEC_REF='refs/heads/arena/21be6054-agrisence'
OFFICIAL_REF='refs/heads/parallel/p8-m5-release-preparation'

def git(*args):return subprocess.check_output(['git','-C',str(ROOT),*args],text=True).strip()
def digest(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
def ignored(path):return subprocess.run(['git','-C',str(ROOT),'check-ignore','--no-index','-q','--',path]).returncode==0

def main():
 project_repo=PROJECT.relative_to(ROOT).as_posix()
 tracked=set(x for x in git('ls-files','-z').split('\0') if x and x.startswith(tuple(project_repo+'/'+p for p in PREFIXES)))
 actual=set()
 for prefix in PREFIXES:
  for p in (PROJECT/prefix).rglob('*'):
   if not p.is_file():continue
   rel=p.relative_to(PROJECT).as_posix()
   if any(part in {'.git','__pycache__'} for part in p.parts) or p.suffix=='.pyc':continue
   if rel not in (MANIFEST.relative_to(PROJECT).as_posix(),RECEIPT.relative_to(PROJECT).as_posix()):actual.add(rel)
 rows=[]; ignored_rows=[]
 for rel in sorted(actual):
  p=PROJECT/rel; st=p.stat()
  if not stat.S_ISREG(st.st_mode):raise SystemExit(f'non-regular candidate path refused: {rel}')
  mode='100755' if st.st_mode & 0o111 else '100644'
  base_blob=None
  gitrel=project_repo+'/'+rel
  if gitrel in tracked:
   try:base_blob=subprocess.check_output(['git','-C',str(ROOT),'rev-parse',f'{BASE}:{gitrel}'],text=True,stderr=subprocess.DEVNULL).strip()
   except subprocess.CalledProcessError:base_blob=None
  row={'path':rel,'mode':mode,'bytes':st.st_size,'sha256':digest(p),
       'candidate_state':'inherited_or_modified' if base_blob else 'new',
       'base_blob':base_blob}
  # Distinguish inherited from changed using the immutable source-tree blob.
  if base_blob:
   try:
    base_raw=subprocess.check_output(['git','-C',str(ROOT),'show',f'{BASE}:{gitrel}'])
    row['candidate_state']='inherited' if hashlib.sha256(base_raw).hexdigest()==row['sha256'] else 'modified'
   except subprocess.CalledProcessError:row['candidate_state']='new'
  is_ignored=ignored(gitrel)
  row['ignored_by_repository_rule']=is_ignored
  if is_ignored:
   reason=('fresh test stdout/stderr log retained as execution evidence' if rel.endswith('.log') else
           'explicitly enumerated generated evidence; not an executable/product source')
   ignored_rows.append({'path':rel,'reason':reason,'included_in_manifest':True})
  rows.append(row)
 excluded=[]
 for prefix in PREFIXES:
  for p in (PROJECT/prefix).rglob('*'):
   if p.is_file() and (p.suffix=='.pyc' or '__pycache__' in p.parts):
    rel=p.relative_to(PROJECT).as_posix();excluded.append({'path':rel,'reason':'ignored interpreter bytecode/cache; derived, non-source, non-evidence artifact; not required for reproduction'})
 manifest={'schema_version':1,'checkpoint':'P8_CP04_CP05_BOUNDED_HANDOFF','manifest_kind':'bounded CP04 closeout and CP05 handoff candidate; not Central acceptance or production qualification',
   'repository':{'name':'abdelrahmanmohamedhafez7-droid/Agrisence','repository_id':1465939392},
   'execution_ref':EXEC_REF,'branch_entry_subject':{'commit':BASE,'tree':'9367f34d82eeb11c41491ae0592214856eeb15dc','parent':'19648040635ee45b4d6f495fb492457848e160aa'},'session_declared_base_commit':'3649cc69e16ecd49d80ca08a0bf806738a1f888f','official_ref':{'name':OFFICIAL_REF,'must_remain_at':BASE,'advance_authorized':False},
   'scope':{'allowed_namespaces':list(PREFIXES),'candidate_file_count':len(rows),'listed_file_count':len(rows),
     'files':rows,'ignored_evidence_included':ignored_rows,'excluded_ignored_artifacts':sorted(excluded,key=lambda x:x['path'])},
   'manifest_exclusions':{MANIFEST.relative_to(PROJECT).as_posix():'self-reference; active SHA-256 and byte length are in the post-publication identity receipt',
     RECEIPT.relative_to(PROJECT).as_posix():'post-publication readback receipt; records candidate commit/tree and manifest identity after authenticated remote readback'},
   'test_evidence':'CP04_TEST_INVENTORY.json plus exact logs/JUnit files are enumerated. Repeated attempts and initial failed import are preserved, not silently overwritten.',
   'directive_09':{'part_a_cp04_gate':'PASS; authenticated readback recorded in evidence/P8-CP04/directive-09-attempt-07/D09_CP04_CLOSEOUT.json','cp05_scope':'bounded documentation/evidence handoff only'},
   'boundaries':{'central_integration':False,'production_runtime_qualification':False,'final_M5_acceptance':False,'deployment':False,'merge':False,'physical_validation':False,'CP05_authorized':True,'CP05_formal_acceptance':False}}
 MANIFEST.write_text(json.dumps(manifest,indent=2,sort_keys=True)+'\n',encoding='utf-8')
 # Immediate independent digest/readback of every listed candidate file.
 loaded=json.loads(MANIFEST.read_text()); assert len(loaded['scope']['files'])==loaded['scope']['candidate_file_count']
 for row in loaded['scope']['files']:
  p=PROJECT/row['path']; assert p.is_file() and p.stat().st_size==row['bytes'] and digest(p)==row['sha256'],row['path']
 print(json.dumps({'manifest':MANIFEST.relative_to(PROJECT).as_posix(),'listed':len(rows),'ignored_evidence':len(ignored_rows),'excluded_cache_artifacts':len(excluded),'self_and_receipt_excluded':2},sort_keys=True))
if __name__=='__main__':main()
