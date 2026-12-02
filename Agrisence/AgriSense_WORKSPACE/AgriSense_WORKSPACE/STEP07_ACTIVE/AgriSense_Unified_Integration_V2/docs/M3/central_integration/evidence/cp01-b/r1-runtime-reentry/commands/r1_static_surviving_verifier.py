#!/usr/bin/env python3
"""Non-destructive R1 surviving-state verification; never an execution pass."""
import hashlib,json,os,subprocess,sys
from pathlib import Path
repo=Path(sys.argv[1]); out=Path(sys.argv[2]); comparison=json.loads(Path(sys.argv[3]).read_text())
B=repo/'Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2'
CP00=B/'docs/M3/central_integration/evidence/cp00-r1'; A=B/'docs/M3/central_integration/evidence/cp01-a'; BLOCK=B/'docs/M3/central_integration/evidence/cp01-b'
HEAD='32da624fc93fd4a7b45c517b94c57783e38ecaf1'; TREE='bc2e78ca89cad1621f3860328d30427b14f0cdb7'; FOUNDATION='41db190a46bd7427c0077035df8d13c0ceb34a22'; SOURCE='7652f0c27e9624880f5c7b53d196f9df7a8a876c'; CP00C='93d6b52101409f22db39448eee9b2ef835fac833'; CP01A='0644da84d2b874e100bd260b2bfea3dd93be2399'
def git(*a): return subprocess.check_output(['git','-C',str(repo),*a])
def paths(raw): return {os.fsdecode(x) for x in raw.split(b'\0') if x}
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
assert comparison['SURVIVING_CONTENT_COMPARISON']=='PASS' and comparison['expected_blobs']==3180
assert set(comparison['ignored_untracked'])<= {os.fsdecode(x.split(b'\t',1)[1]) for x in git('ls-tree','-r','-z',HEAD).split(b'\0') if x}
assert git('rev-parse',HEAD).decode().strip()==HEAD and git('rev-parse',HEAD+'^{tree}').decode().strip()==TREE
chain=[HEAD,CP01A,SOURCE,CP00C,FOUNDATION]
for child,parent in zip(chain,chain[1:]): assert git('rev-parse',child+'^').decode().strip()==parent
assert git('rev-list','--count',FOUNDATION+'..'+HEAD).decode().strip()=='4'
assert git('rev-parse','d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d^{tree}').decode().strip()=='cf71d1ce232ab7dec89c947be0c9bf8dddb3f1d6'
blocked=paths(git('diff','--name-only','-z',CP01A,HEAD)); assert len(blocked)==47 and all('/evidence/cp01-b/' in x for x in blocked)
assert not paths(git('diff','--diff-filter=D','--name-only','-z',CP01A,HEAD))
evidence=paths(git('diff','--name-only','-z',SOURCE,HEAD)); assert len(evidence)==103 and all(('/evidence/cp01-a/' in x or '/evidence/cp01-b/' in x) for x in evidence)
manifest=json.loads((CP00/'cp01_proposed_file_manifest.json').read_text()); records=manifest['records']; assert len(records)==24
source_delta=paths(git('diff','--name-only','-z',CP00C,SOURCE)); assert source_delta=={x['repository_path'] for x in records}
for item in records:
 p=B/item['path']; st=p.lstat(); assert p.is_file() and not p.is_symlink(); assert sha(p)==item['sha256'] and len(p.read_bytes())==item['bytes']; mode='100755' if st.st_mode&0o111 else '100644'; assert mode==item['source_mode']
 meta,path=git('ls-tree',SOURCE,'--',item['repository_path']).decode().split('\t',1); actual_mode,typ,blob=meta.split(); assert actual_mode==item['source_mode'] and typ=='blob'
protected=json.loads((CP00/'cp01_protected_identities.json').read_text())['records']; assert len(protected)==126
for item in protected: assert sha(B/item['path'])==item['sha256'],item['path']
scientific=[x[:-4] for x in (A/'scientific-after-source.txt').read_text().splitlines() if x.endswith(': OK')]; assert len(scientific)==26 and len(set(scientific))==26
by_path={x['path']:x['sha256'] for x in protected}
for rel in scientific: assert sha(B/rel)==by_path[rel],rel
handoff=json.loads((A/'s3-proof-handoff.json').read_text()); assert len(handoff['proof_files'])==49 and handoff['proof_case_count_sum']==3795 and len(handoff['source_identity_manifest'])==73 and len(handoff['condition_manifest']['conditions'])==22
for rel,digest in handoff['source_identity_manifest'].items(): assert sha(B/rel)==digest,rel
# Verify all checksum manifests against surviving bytes.
for root,name,expected_lines in ((CP00,'PRESERVATION_SHA256SUMS',147),(A,'PUBLISHED_SHA256SUMS',55),(BLOCK,'PUBLISHED_SHA256SUMS',44)):
 lines=[x for x in (root/name).read_text().splitlines() if x]; assert len(lines)==expected_lines
 for line in lines:
  digest,rel=line.split('  ./',1); assert sha(root/rel)==digest,(root,rel)
result={'R1_SURVIVING_STATIC_IDENTITIES':'PASS','R1_REENTRY_EXECUTION_AUTHORITY':'FAIL_LOCAL_HEAD_AND_RUNTIME_ROOT','required_head':HEAD,'required_tree':TREE,'local_head':comparison['local_head'],'surviving_blobs':3180,'expected_ignored_evidence_logs':len(comparison['ignored_untracked']),'unexpected_ignored':[],'linear_central_commits':4,'blocked_evidence_additions':47,'source_to_current_evidence_additions':103,'source_payload':24,'protected_identities':126,'scientific_identities':26,'cp00_checksums':147,'cp01a_checksums':55,'cp01b_blocked_checksums':44,'s3_suites':49,'s3_cases':3795,'s3_source_identities':73,'s3_conditions':22,'local_reset_or_clean_performed':False,'application_code_imported':False,'proof_executed':False}
out.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n'); print(json.dumps(result,sort_keys=True))
