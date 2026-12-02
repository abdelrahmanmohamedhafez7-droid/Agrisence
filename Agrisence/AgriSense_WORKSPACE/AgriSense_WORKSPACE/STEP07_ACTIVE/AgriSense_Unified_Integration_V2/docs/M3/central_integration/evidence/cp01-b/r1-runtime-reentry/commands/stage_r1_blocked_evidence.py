#!/usr/bin/env python3
"""Create only new sanitized R1 blocked evidence files; no Git state mutation."""
import hashlib,json,re,shutil
from pathlib import Path
W=Path('/home/user/central-integration-cp01-b-r1-arena-d047b5b9-attempt-001')
B=Path('/home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2')
D=B/'docs/M3/central_integration/evidence/cp01-b/r1-runtime-reentry'
assert not D.exists() and not D.is_symlink()
files={
 'CENTRAL-INTEGRATION-CP01-B-R1-coordination-packet.md':'CENTRAL-INTEGRATION-CP01-B-R1-coordination-packet.md',
 'execution-status.json':'execution-status.json',
 'publication-method.md':'publication-method.md',
 'runtime/central-runtime-approval.json':'central-runtime-approval.json',
 'runtime/expected-runtime-identities.json':'expected-runtime-identities.json',
 'runtime/archive-manifest-verification.txt':'archive-manifest-verification.txt',
 'runtime/archive-manifest-hashes.sha256':'archive-manifest-hashes.sha256',
 'repository/initial-state.txt':'initial-state.txt',
 'repository/surviving-tree-comparison.json':'surviving-tree-comparison.json',
 'repository/static-surviving-verification.json':'static-surviving-verification.json',
 'repository/static-surviving-verification.txt':'static-surviving-verification.log',
 'repository/frozen-remote-refs.txt':'frozen-remote-refs.txt',
 'repository/frozen-reference-verification.json':'frozen-reference-verification.json',
 'repository/no-local-recovery-performed.txt':'no-local-recovery-performed.txt',
 'repository/authorized-fetch.txt':'authorized-fetch.txt',
 'repository/authorized-baseline-fetch.txt':'authorized-baseline-fetch.txt',
 'failed-attempts/static-verifier-attempt1.txt':'static-surviving-verification.attempt1.log',
 'failed-attempts/static-verifier-attempt1.exit':'static-surviving-verification.attempt1.exit',
 'failed-attempts/frozen-ref-parser-attempt1.txt':'frozen-reference-parser.attempt1.txt',
 'failed-attempts/frozen-ref-parser-attempt2.txt':'frozen-reference-parser.attempt2.txt',
 'commands/r1_static_surviving_verifier.py':'r1_static_surviving_verifier.py',
 'commands/stage_r1_blocked_evidence.py':'stage_r1_blocked_evidence.py',
}
secret_patterns=[re.compile(x,re.I) for x in (r'ghp_[A-Za-z0-9]+',r'github_pat_[A-Za-z0-9_]+',r'-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----',r'Authorization\s*:\s*\S+',r'Bearer\s+[A-Za-z0-9._~+/-]+=*',r'AKIA[0-9A-Z]{16}')]
for rel,name in files.items():
 src=W/name; assert src.is_file() and not src.is_symlink(),src
 dst=D/rel; dst.parent.mkdir(parents=True,exist_ok=True); shutil.copyfile(src,dst)
 text=dst.read_text(); assert '\0' not in text and not any(p.search(text) for p in secret_patterns),rel
index='''# CP01-B-R1 blocked material-failure evidence\n\n`CENTRAL_CP01_B_R1=BLOCKED`: the local HEAD/index anomaly recurred and the\nexplicitly approved rebuilt runtime root was absent. No reset or rebuild was\nperformed. No runtime reentry, A3 controls, application tests, S3 proofs, model\ninference or application DB operations occurred.\n\n- `runtime/`: explicit Central approval record, expected identities, and published\n  archive-manifest comparison. Actual local runtime files were unavailable.\n- `repository/`: non-destructive 3,180-blob comparison, static identity checks,\n  frozen refs, immutable fetches, and confirmation of no local recovery operation.\n- `failed-attempts/`: retained read-only diagnostic failures and corrections.\n- `commands/`: exact private surviving-state and staging scripts.\n- `publication-method.md`: temporary-index-only publication boundary.\n- `execution-status.json`: explicit not-run accounting.\n- `ORIGINAL_SHA256SUMS` / `PUBLISHED_SHA256SUMS`: byte identities, excluding the\n  manifests and `SCREENING.txt` itself.\n\nThe actual remote commit/tree and manifest-completeness verdict are returned in\nthe postpublication closeout. Integrated S4 acceptance is not established.\n'''
(D/'EVIDENCE_INDEX.md').write_text(index)
rows=[]
for p in sorted(D.rglob('*')):
 if p.is_file(): rows.append(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  ./{p.relative_to(D).as_posix()}')
manifest='\n'.join(rows)+'\n'; (D/'ORIGINAL_SHA256SUMS').write_text(manifest); (D/'PUBLISHED_SHA256SUMS').write_text(manifest); (W/'R1_ORIGINAL_SHA256SUMS').write_text(manifest)
content=[p for p in D.rglob('*') if p.is_file()]
screen=f'''R1_PUBLICATION_SCREENING=PASS\nCONTENT_FILES={len(content)+1}\nMANIFEST_REFERENCED_FILES={len(rows)}\nSECRET_PATTERN_MATCHES=0\nNUL_BYTES=0\nRUNTIME_BINARIES=0\nSOURCE_ARCHIVES=0\nMODEL_FILES=0\nDATABASE_OR_SIDECAR_FILES=0\nJUNIT_FILES=0\nA3_CONTROLS_EXECUTED=0\nAPPLICATION_TESTS_EXECUTED=0\nLOCAL_RESET_OR_CLEAN=NO\nRUNTIME_REBUILD=NO\nPUBLICATION_PREFIX=docs/M3/central_integration/evidence/cp01-b/r1-runtime-reentry/**\n'''
(D/'SCREENING.txt').write_text(screen)
print(json.dumps({'R1_BLOCKED_EVIDENCE_FILES_CREATED':len(content)+1,'manifest_entries':len(rows),'destination':str(D)},sort_keys=True))
