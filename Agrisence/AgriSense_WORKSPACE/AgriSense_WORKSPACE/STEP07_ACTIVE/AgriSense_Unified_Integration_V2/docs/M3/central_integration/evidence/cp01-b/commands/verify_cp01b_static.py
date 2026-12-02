#!/usr/bin/env python3
"""Read-only CP01-B static S3 and scientific reentry verification; no lane import."""
import hashlib,json,subprocess,sys
from pathlib import Path
repo=Path(sys.argv[1]).resolve(strict=True)
backend=repo/'Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2'
cp00=backend/'docs/M3/central_integration/evidence/cp00-r1'
cp01a=backend/'docs/M3/central_integration/evidence/cp01-a'
out=Path(sys.argv[2])
expected='0644da84d2b874e100bd260b2bfea3dd93be2399'
a4='ebfbe9ab58df5e95b809de903259e77a1c264680'
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def git(*a): return subprocess.check_output(['git','-C',str(repo),*a])
assert git('rev-parse','HEAD').decode().strip()==expected
handoff=json.loads((cp01a/'s3-proof-handoff.json').read_text())
assert handoff['proof_suite_count']==49 and handoff['proof_case_count_sum']==3795
assert len(handoff['proof_files'])==49 and len(set(handoff['proof_files']))==49
assert len(handoff['proof_manifest'])==49
assert sum(v[0] for v in handoff['proof_manifest'].values())==3795
assert len(handoff['source_identity_manifest'])==73
assert len(handoff['condition_manifest']['conditions'])==22
assert len(handoff['source_consumers'])==9 and len(handoff['coverage_dimensions'])==10
assert len(handoff['pure_reusable_proof_function_identities'])==13
for rel,digest in handoff['source_identity_manifest'].items():
 assert not (backend/rel).is_symlink() and (backend/rel).is_file(),rel
 assert sha(backend/rel)==digest,rel
for suite,(count,namesha) in handoff['proof_manifest'].items():
 p=backend/'tests'/f'{suite}.py'; assert p.is_file() and not p.is_symlink(),suite
for p in handoff['proof_files']: assert (backend/p).is_file(),p
scientific=[]
for line in (cp01a/'scientific-after-source.txt').read_text().splitlines():
 assert line.endswith(': OK'),line
 scientific.append(line[:-4])
assert len(scientific)==26 and len(set(scientific))==26
changed=git('diff','--name-only','-z',a4,expected,'--',*scientific)
assert changed==b'',changed
for rel in scientific: assert (backend/rel).is_file(),rel
protected=json.loads((cp00/'cp01_protected_identities.json').read_text())
assert len(protected['records'])==126
result={'CP01B_STATIC_REENTRY':'PASS','head':expected,'source_payload_files':24,'protected_identities':126,'scientific_identities_unchanged_from_frozen_A4':26,'s3_suites':49,'s3_cases':3795,'s3_source_identities':73,'s3_conditions':22,'s3_consumers':9,'s3_coverage_dimensions':10,'pure_proof_function_identities':13,'application_code_imported':False,'proof_executed':False}
out.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
print(json.dumps(result,sort_keys=True))
