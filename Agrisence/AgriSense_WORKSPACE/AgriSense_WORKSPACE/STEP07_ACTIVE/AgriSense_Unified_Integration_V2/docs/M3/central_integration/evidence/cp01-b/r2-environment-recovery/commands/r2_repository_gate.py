#!/usr/bin/env python3
"""R2 static repository/protected-state gate; no application import or DB open."""
import hashlib,json,os,stat,subprocess,sys
from pathlib import Path
C=Path(sys.argv[1]).resolve(strict=True); OUT=Path(sys.argv[2])
B=C/'Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2'
CP00=B/'docs/M3/central_integration/evidence/cp00-r1'; A=B/'docs/M3/central_integration/evidence/cp01-a'; CB=B/'docs/M3/central_integration/evidence/cp01-b'; R1=CB/'r1-runtime-reentry'
HEAD='80e7a6c85685583ece050ed5701a2aa54cbda322'; TREE='20a83d6b404374242953db439b82f231c8b619df'; F='41db190a46bd7427c0077035df8d13c0ceb34a22'; CP00C='93d6b52101409f22db39448eee9b2ef835fac833'; S='7652f0c27e9624880f5c7b53d196f9df7a8a876c'; AHEAD='0644da84d2b874e100bd260b2bfea3dd93be2399'; BLOCK='32da624fc93fd4a7b45c517b94c57783e38ecaf1'; R1H='80e7a6c85685583ece050ed5701a2aa54cbda322'
def git(*a): return subprocess.check_output(['git','-C',str(C),*a])
def paths(raw): return {os.fsdecode(x) for x in raw.split(b'\0') if x}
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
assert git('remote','get-url','origin').decode().strip()=='https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence.git'
assert git('branch','--show-current').decode().strip()=='arena/d047b5b9-agrisence'
assert git('rev-parse','HEAD').decode().strip()==HEAD and git('rev-parse','HEAD^{tree}').decode().strip()==TREE
assert not git('status','--porcelain=v1','--untracked-files=all') and not git('ls-files','--others','--ignored','--exclude-standard')
chain=[R1H,BLOCK,AHEAD,S,CP00C,F]
for child,parent in zip(chain,chain[1:]): assert git('rev-parse',child+'^').decode().strip()==parent
assert git('rev-list','--count',F+'..'+HEAD).decode().strip()=='5'
assert git('rev-parse','d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d^{tree}').decode().strip()=='cf71d1ce232ab7dec89c947be0c9bf8dddb3f1d6'
assert len(paths(git('diff','--name-only','-z',AHEAD,BLOCK)))==47
assert len(paths(git('diff','--name-only','-z',BLOCK,R1H)))==26
evidence=paths(git('diff','--name-only','-z',S,HEAD)); assert len(evidence)==129 and all('/docs/M3/central_integration/evidence/' in x for x in evidence)
assert not paths(git('diff','--diff-filter=D','--name-only','-z',S,HEAD))
manifest=json.loads((CP00/'cp01_proposed_file_manifest.json').read_text()); records=manifest['records']; assert len(records)==24
assert paths(git('diff','--name-only','-z',CP00C,S))=={x['repository_path'] for x in records}
for item in records:
 p=B/item['path']; st=p.lstat(); assert stat.S_ISREG(st.st_mode) and not p.is_symlink(); assert sha(p)==item['sha256'] and len(p.read_bytes())==item['bytes']; mode='100755' if st.st_mode&0o111 else '100644'; assert mode==item['source_mode']
 meta,_=git('ls-tree',S,'--',item['repository_path']).decode().split('\t',1); assert meta.split()[0]==item['source_mode'] and meta.split()[1]=='blob'
protected=json.loads((CP00/'cp01_protected_identities.json').read_text())['records']; assert len(protected)==126
for item in protected:
 p=B/item['path']; assert not p.is_symlink() and p.is_file(); assert sha(p)==item['sha256'],item['path']
by_path={x['path']:x['sha256'] for x in protected}; scientific=[x[:-4] for x in (A/'scientific-after-source.txt').read_text().splitlines() if x.endswith(': OK')]; assert len(scientific)==26 and len(set(scientific))==26
for rel in scientific: assert sha(B/rel)==by_path[rel],rel
for root,name,count in ((CP00,'PRESERVATION_SHA256SUMS',147),(A,'PUBLISHED_SHA256SUMS',55),(CB,'PUBLISHED_SHA256SUMS',44),(R1,'PUBLISHED_SHA256SUMS',23)):
 lines=[x for x in (root/name).read_text().splitlines() if x]; assert len(lines)==count
 for line in lines:
  digest,rel=line.split('  ./',1); assert sha(root/rel)==digest,(root,rel)
handoff=json.loads((A/'s3-proof-handoff.json').read_text()); assert len(handoff['proof_files'])==49 and handoff['proof_case_count_sum']==3795 and len(handoff['source_identity_manifest'])==73 and len(handoff['condition_manifest']['conditions'])==22
for rel,digest in handoff['source_identity_manifest'].items(): assert sha(B/rel)==digest,rel
# Literal protected ancestors and default DB metadata only.
p=B
while p!=C:
 assert not p.is_symlink() and p.is_dir(); assert p.stat().st_uid==os.getuid(); p=p.parent
for suffix in ('','-wal','-shm','-journal'):
 p=B/'data'/('agrisense_state.sqlite3'+suffix); assert not p.exists() and not p.is_symlink()
assert 'AGRISENSE_DB_PATH' not in os.environ and 'AGRISENCE_DB_PATH' not in os.environ
result={'R2_REPOSITORY_PROTECTED_STATE':'PASS','head':HEAD,'tree':TREE,'central_descendant_commits':5,'source_to_current_evidence_additions':129,'source_payload':24,'protected_paths':126,'scientific_artifacts':26,'checksum_entries':{'CP00':147,'CP01A':55,'CP01B_BLOCKED':44,'CP01B_R1':23},'s3':{'suites':49,'cases':3795,'source_identities':73,'conditions':22},'default_db_and_sidecars':'ABSENT_METADATA_ONLY','parent_db_environment':'BOTH_ABSENT','clean_and_no_unexpected_ignored':True,'application_code_imported':False}
OUT.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n'); print(json.dumps(result,sort_keys=True))
