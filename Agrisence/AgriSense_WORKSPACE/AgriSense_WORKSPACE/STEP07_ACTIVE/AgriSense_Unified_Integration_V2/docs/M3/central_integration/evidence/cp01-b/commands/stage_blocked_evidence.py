#!/usr/bin/env python3
"""Stage only sanitized text CP01-B blocked-run evidence; never stage runtime data."""
import hashlib,json,re,shutil
from pathlib import Path
W=Path('/home/user/central-integration-cp01-b-arena-d047b5b9')
B=Path('/home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2')
C=Path('/home/user/central-integration-cp01-a-runtime-d047b5b9')
D=B/'docs/M3/central_integration/evidence/cp01-b'
assert not D.exists() and not D.is_symlink()
files={
 'CENTRAL-INTEGRATION-CP01-B-coordination-packet.md':W/'CENTRAL-INTEGRATION-CP01-B-coordination-packet.md',
 'execution-status.json':W/'execution-status.json',
 'commands/cp01b-reentry-corrected.sh':W/'cp01b-reentry-corrected.sh',
 'commands/verify_cp01b_static.py':W/'verify_cp01b_static.py',
 'commands/cp01b_composed_proof_verifier.py':W/'cp01b_composed_proof_verifier.py',
 'commands/cp01b-application-stages.sh':W/'cp01b-application-stages.sh',
 'commands/stage_blocked_evidence.py':W/'stage_blocked_evidence.py',
 'reentry/reentry-initial.txt':W/'reentry-initial.txt',
 'reentry/reentry-discrepancy-diagnostic.txt':W/'reentry-discrepancy-diagnostic.txt',
 'reentry/reentry-remote-execution.txt':W/'reentry-remote-execution.txt',
 'reentry/reentry-safe-fetch.txt':W/'reentry-safe-fetch.txt',
 'reentry/reentry-worktree-comparison.txt':W/'reentry-worktree-comparison.txt',
 'reentry/reentry-state-recovery.txt':W/'reentry-state-recovery.txt',
 'reentry/reentry-runtime-root-diagnostic.txt':W/'reentry-runtime-root-diagnostic.txt',
 'reentry/runtime-recovery-discovery.txt':W/'runtime-recovery-discovery.txt',
 'reentry/reentry-corrected.attempt1.log':W/'reentry-corrected.log',
 'reentry/reentry-corrected.attempt1.exit':W/'reentry-corrected.exit',
 'reentry/reentry-corrected-attempt1-parent-diagnostic.txt':W/'reentry-corrected-attempt1-parent-diagnostic.txt',
 'reentry/reentry-corrected.attempt2.log':W/'reentry-corrected-attempt2.log',
 'reentry/reentry-corrected.attempt2.exit':W/'reentry-corrected-attempt2.exit',
 'reentry/reentry-corrected.attempt3.log':W/'reentry-corrected-attempt3.log',
 'reentry/reentry-corrected.attempt3.exit':W/'reentry-corrected-attempt3.exit',
 'static/payload.json':W/'gates/payload.json',
 'static/payload.log':W/'gates/payload.log',
 'static/protected.json':W/'gates/protected.json',
 'static/protected.log':W/'gates/protected.log',
 'static/static.json':W/'gates/static.json',
 'static/static.log':W/'gates/static.log',
 'static/cp00-checksums.txt':W/'gates/cp00-checksums.txt',
 'static/cp01a-checksums.txt':W/'gates/cp01a-checksums.txt',
 'static/static-reconciliation.txt':W/'gates/static-reconciliation.txt',
 'runtime/runtime-restore-command-hashes.sha256':W/'runtime-restore-command-hashes.sha256',
 'runtime/source-archives.sha256':C/'evidence/source-archives.sha256',
 'runtime/build-tools-freeze.txt':C/'evidence/build-tools-freeze.txt',
 'runtime/build.exit':W/'runtime-restore-build.exit',
 'runtime/build-tail.txt':W/'runtime-restore-build-tail.txt',
 'runtime/native-hashes.txt':W/'gates/native-hashes.txt',
 'runtime/runtime-identity-failure-record.txt':W/'runtime-identity-failure-record.txt',
 'runtime/rebuilt-package-metadata-comparison.json':W/'rebuilt-package-metadata-comparison.json',
 'orchestration/static-check.txt':W/'orchestration-static-check.txt',
 'orchestration/static-scan-attempt1.txt':W/'orchestration-static-scan-attempt1.txt',
 'orchestration/forbidden-operation-scan.txt':W/'orchestration-forbidden-operation-scan.txt',
 'orchestration/composed-verifier-static-check.txt':W/'composed-verifier-static-check.txt',
}
allowed={'.md','.json','.txt','.log','.py','.sh','.sha256','.exit'}
secret_patterns=[re.compile(x,re.I) for x in (r'ghp_[A-Za-z0-9]+',r'github_pat_[A-Za-z0-9_]+',r'-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----',r'Authorization\s*:\s*\S+',r'Bearer\s+[A-Za-z0-9._~+/-]+=*',r'AKIA[0-9A-Z]{16}')]
for rel,src in files.items():
 assert src.is_file() and not src.is_symlink(),(rel,src)
 assert src.suffix in allowed,(rel,src.suffix)
 dst=D/rel; dst.parent.mkdir(parents=True,exist_ok=True); shutil.copyfile(src,dst)
 data=dst.read_bytes(); data.decode('utf-8')
 assert not any(p.search(data.decode('utf-8')) for p in secret_patterns),rel
 assert b'\x00' not in data,rel
for p in D.rglob('*'):
 if p.is_file():
  assert p.suffix in allowed,p
  assert not any(x in p.name.lower() for x in ('sqlite','state.db','.pt','.pth','.whl','.tar','.zip')),p
index='''# CP01-B blocked-run evidence index\n\nDisposition: **BLOCKED_RUNTIME_IDENTITY_BEFORE_APPLICATION_EXECUTION**. No A3\ncontrol, application test, S3 proof case, inference, or application DB operation\nwas executed. This is not integrated S4 acceptance.\n\n- `CENTRAL-INTEGRATION-CP01-B-coordination-packet.md`: durable decision packet.\n- `execution-status.json`: explicit executed/not-executed accounting.\n- `commands/`: exact private corrected scripts; the application-stage script and\n  composed verifier are prepared/static-checked only, not executed.\n- `reentry/`: initial anomaly, exact worktree comparison/ref recovery, failed\n  private assertions, absent-runtime diagnosis, and final native-hash stop.\n- `static/`: passing 24-source, 126-protected, 26-scientific/S3-static and\n  immutable CP00/CP01-A checksum records.\n- `runtime/`: exact command/archive identities, build result, native mismatch,\n  and metadata-only 123-package comparison. No binaries or runtime archives.\n- `orchestration/`: syntax/static and forbidden-operation checks.\n- `ORIGINAL_SHA256SUMS` and `PUBLISHED_SHA256SUMS`: external/staged and committed\n  byte identities (each excludes the manifest itself).\n- `SCREENING.txt`: publication restrictions and screening outcome.\n\nCentral must restore the original approved native runtime identities or explicitly\napprove the recorded rebuilt candidate before any application-capable execution.\nStop before S5.\n'''
(D/'EVIDENCE_INDEX.md').write_text(index)
rows=[]
for p in sorted(D.rglob('*')):
 if p.is_file() and p.name not in {'ORIGINAL_SHA256SUMS','PUBLISHED_SHA256SUMS','SCREENING.txt'}:
  rows.append(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  ./{p.relative_to(D).as_posix()}')
manifest='\n'.join(rows)+'\n'
(D/'ORIGINAL_SHA256SUMS').write_text(manifest)
(D/'PUBLISHED_SHA256SUMS').write_text(manifest)
(W/'BLOCKED_ORIGINAL_SHA256SUMS').write_text(manifest)
screen=f'''CP01B_PUBLICATION_SCREENING=PASS\nTEXT_FILES={len(list(D.rglob("*")))} path entries including directories\nCONTENT_FILES={len(list(p for p in D.rglob("*") if p.is_file()))}\nSECRET_PATTERN_MATCHES=0\nNUL_BYTES=0\nRUNTIME_BINARIES=0\nNATIVE_LIBRARIES=0\nMODEL_FILES=0\nARCHIVES=0\nDATABASE_OR_SIDECAR_FILES=0\nJUNIT_FILES=0\nA3_CONTROLS_EXECUTED=0\nAPPLICATION_TESTS_EXECUTED=0\nPUBLICATION_PREFIX=docs/M3/central_integration/evidence/cp01-b/**\nNOTE=checksum manifests include all content files except themselves and SCREENING.txt\n'''
(D/'SCREENING.txt').write_text(screen)
print(json.dumps({'CP01B_BLOCKED_EVIDENCE_STAGED':'PASS','files':len([p for p in D.rglob('*') if p.is_file()]),'destination':str(D)},sort_keys=True))
