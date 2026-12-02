#!/usr/bin/env python3
"""Stage screened CP01-B-R2 blocked evidence; never copy runtime/application data."""
import hashlib
import json
import re
import shutil
from pathlib import Path

W = Path('/home/user/central-integration-cp01-b-r2-arena-d047b5b9-attempt-001')
B = W / 'checkout/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2'
D = B / 'docs/M3/central_integration/evidence/cp01-b/r2-environment-recovery'
assert not D.exists() and not D.is_symlink(), D

files = {
    'CENTRAL-INTEGRATION-CP01-B-R2-coordination-packet.md': W/'evidence/CENTRAL-INTEGRATION-CP01-B-R2-coordination-packet.md',
    'execution-status.json': W/'evidence/execution-status.json',
    'conditional-approval-evaluation.json': W/'evidence/conditional-approval-evaluation.json',
    'measured-build-identity.json': W/'evidence/measured-build-identity.json',
    'environment/environment-initial.txt': W/'environment-initial.txt',
    'repository/clone.log': W/'clone.log',
    'repository/fresh-checkout-verification.txt': W/'fresh-checkout-verification.txt',
    'repository/repository.json': W/'gates/repository.json',
    'repository/repository.log': W/'gates/repository.log',
    'repository/protected-before.json': W/'gates/protected-before.json',
    'repository/protected-before.log': W/'gates/protected-before.log',
    'repository/frozen-refs.json': W/'gates/frozen-refs.json',
    'repository/frozen-remote-refs.txt': W/'gates/frozen-remote-refs.txt',
    'runtime/source-archive-verification.json': W/'gates/source-archive-verification.json',
    'runtime/source-archives-original.sha256': W/'a3-runtime/evidence/source-archives-original.sha256',
    'runtime/source-archives.sha256': W/'a3-runtime/evidence/source-archives.sha256',
    'runtime/original-archive-manifest-check.txt': W/'gates/original-archive-manifest-check.txt',
    'runtime/archive-fetch.log': W/'evidence/runtime-archive-fetch.log',
    'runtime/build-tools-freeze.txt': W/'a3-runtime/evidence/build-tools-freeze.txt',
    'runtime/build-tools.log': W/'evidence/runtime-build-tools.log',
    'runtime/build.exit': W/'evidence/runtime-build.exit',
    'runtime/native-identity-failure.json': W/'gates/native-identity-failure.json',
    'runtime/material-failure-post-state.txt': W/'gates/material-failure-post-state.txt',
    'runtime/runtime-preflight-freeze.txt': W/'a3-runtime/runtime/runtime-preflight-freeze.txt',
    'orchestration/all-source-hashes.sha256': W/'orchestration/all-source-hashes.sha256',
    'orchestration/runtime-command-hashes.sha256': W/'orchestration/runtime-command-hashes.sha256',
    'orchestration/static-check-attempt1.txt': W/'orchestration/static-check-attempt1.txt',
    'orchestration/static-check.txt': W/'orchestration/static-check.txt',
    'verifier/verifier-fixture-discovery.txt': W/'gates/verifier-fixture-discovery.txt',
    'verifier/verifier-preflight.json': W/'gates/verifier-preflight.json',
    'verifier/verifier-preflight.log': W/'gates/verifier-preflight.log',
}
for src in sorted((W/'orchestration').iterdir()):
    if src.is_file() and not src.is_symlink() and src.suffix in {'.py', '.sh'}:
        files[f'commands/{src.name}'] = src
files['commands/r2_repository_gate.py'] = W/'r2_repository_gate.py'
files['commands/stage_r2_blocked_evidence.py'] = W/'orchestration/stage_r2_blocked_evidence.py'
for name in ('valid-fixture', 'missing-required-proof-case', 'renamed-required-proof-identity',
             'failed-required-proof-case', 'missing-required-group', 'invalid-execution-authority'):
    for suffix in ('.json', '.log', '.exit'):
        src = W/'verifier-fixture'/f'{name}{suffix}'
        files[f'verifier/controls/{name}{suffix}'] = src
for name in ('authority.json', 'invalid-authority.json', 'generator-wrapper.json', 'proof-wrapper.json'):
    files[f'verifier/fixture-metadata/{name}'] = W/'verifier-fixture'/name

allowed = {'.md', '.json', '.txt', '.log', '.py', '.sh', '.sha256', '.exit'}
secret_patterns = [re.compile(x, re.I) for x in (
    r'ghp_[A-Za-z0-9]+', r'github_pat_[A-Za-z0-9_]+',
    r'-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----',
    r'Authorization\s*:\s*\S+', r'Bearer\s+[A-Za-z0-9._~+/-]+=*',
    r'AKIA[0-9A-Z]{16}', r'https?://[^\s/]+:[^\s/@]+@',
)]
for rel, src in files.items():
    assert src.is_file() and not src.is_symlink(), (rel, src)
    assert src.suffix in allowed, (rel, src.suffix)
    dst = D/rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)

build_log = W/'evidence/runtime-build.log'
build_hash = hashlib.sha256(build_log.read_bytes()).hexdigest()
build_lines = build_log.read_text().splitlines()
(D/'runtime/build-log-identity.txt').write_text(
    f'PRIVATE_COMPLETE_BUILD_LOG={build_log}\nBYTES={build_log.stat().st_size}\n'
    f'SHA256={build_hash}\nPUBLICATION=tail retained below; complete private log not copied\n')
(D/'runtime/build-tail.txt').write_text('\n'.join(build_lines[-160:])+'\n')

index = '''# CP01-B-R2 blocked-evidence index

Disposition: **BLOCKED_UNCHANGED_NATIVE_IDENTITY_BEFORE_APPLICATION_EXECUTION**.
The fresh exact checkout and all repository/static/archive gates passed. One
bounded runtime build exited 0, but rebuilt `libGL.so.1` and `libGLX.so.0` do not
match mandatory unchanged hashes. The conditional interpreter/libcrypto policy
was not and cannot be used to waive those mismatches. No application-capable
authority was created and no application test, A3 control, inference, fresh S3
proof, generator check, full regression, or application DB operation ran.

- `CENTRAL-INTEGRATION-CP01-B-R2-coordination-packet.md`: durable blocked packet.
- `execution-status.json`: explicit zero-execution and authorization accounting.
- `conditional-approval-evaluation.json`: all 12 conditional requirements and stop.
- `measured-build-identity.json`: measured-only, rejected candidate identity.
- `environment/`, `repository/`: initial environment, fresh checkout, ancestry,
  payload/protected/scientific/checksum and frozen-reference evidence.
- `runtime/`: exact 11 source-archive identities, reviewed build provenance,
  build result/tail/log digest, native mismatch and post-failure state. The
  build-time preflight/freeze is retained only as build output, not accepted R2
  reentry evidence. No binaries, archives, models or runtime files are included.
- `commands/`, `orchestration/`: exact private scripts, hashes, syntax checks and
  the failed hash-inventory attempt. Application scripts were not dispatched.
- `verifier/`: fixture-only semantic preflight and five causal rejection outputs;
  no JUnit/XML proof files are republished and no fresh proof is claimed.
- `ORIGINAL_SHA256SUMS` and `PUBLISHED_SHA256SUMS`: screened content identities;
  each excludes both manifests and `SCREENING.txt`.
- `SCREENING.txt`: file-type/content restrictions and execution accounting.

A valid native runtime and explicit coordination are required before any further
attempt. Integrated S4 acceptance is not self-authorized; S5 and merge are not
started or authorized.
'''
(D/'EVIDENCE_INDEX.md').write_text(index)
method = '''# R2 blocked-evidence publication method

Publication uses only the fresh ordinary private checkout at exact execution
subject `80e7a6c85685583ece050ed5701a2aa54cbda322`; the preserved anomalous
checkout is not used or modified. Only newly screened files under
`docs/M3/central_integration/evidence/cp01-b/r2-environment-recovery/**` are
added. The evidence commit has the execution subject as its sole parent. Before
pushing, the complete committed delta, manifest paths/digests and protected tree
state are verified. A normal non-force push updates only
`refs/heads/arena/d047b5b9-agrisence` if the remote still equals the execution
subject. Final remote/commit identities and independent committed-manifest
verification are recorded in the external postpublication closeout and final
coordination packet to avoid a self-referential in-commit head value.
'''
(D/'publication-method.md').write_text(method)

for p in D.rglob('*'):
    if p.is_symlink():
        raise AssertionError(f'symlink forbidden: {p}')
    if not p.is_file():
        continue
    assert p.suffix in allowed, p
    assert not any(x in p.name.lower() for x in (
        'sqlite', 'state.db', '.pt', '.pth', '.whl', '.tar', '.zip', '.xml', '.junit',
        '__pycache__', '.pyc', '.so', '.bin', '.onnx', '.pickle')), p
    data = p.read_bytes()
    text = data.decode('utf-8')
    assert b'\x00' not in data, p
    assert not any(pattern.search(text) for pattern in secret_patterns), p

rows = []
for p in sorted(D.rglob('*')):
    if p.is_file() and p.name not in {'ORIGINAL_SHA256SUMS', 'PUBLISHED_SHA256SUMS', 'SCREENING.txt'}:
        rows.append(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  ./{p.relative_to(D).as_posix()}')
manifest = '\n'.join(rows)+'\n'
(D/'ORIGINAL_SHA256SUMS').write_text(manifest)
(D/'PUBLISHED_SHA256SUMS').write_text(manifest)
(W/'evidence/BLOCKED_ORIGINAL_SHA256SUMS').write_text(manifest)
content_files = [p for p in D.rglob('*') if p.is_file()]
screen = f'''CP01B_R2_PUBLICATION_SCREENING=PASS
CONTENT_FILES={len(content_files)}
MANIFEST_ENTRIES={len(rows)}
SECRET_PATTERN_MATCHES=0
NUL_BYTES=0
RUNTIME_BINARIES=0
NATIVE_LIBRARIES=0
MODEL_FILES=0
ARCHIVES=0
DATABASE_OR_SIDECAR_FILES=0
JUNIT_OR_XML_FILES=0
CACHE_OR_COMPILED_PYTHON_FILES=0
A3_CONTROLS_EXECUTED=0
APPLICATION_TESTS_EXECUTED=0
FRESH_S3_PROOFS_EXECUTED=0
PUBLICATION_PREFIX=docs/M3/central_integration/evidence/cp01-b/r2-environment-recovery/**
NOTE=checksum manifests include every content file except both manifests and SCREENING.txt
'''
(D/'SCREENING.txt').write_text(screen)
print(json.dumps({'CP01B_R2_BLOCKED_EVIDENCE_STAGED': 'PASS', 'content_files': len(content_files),
                  'manifest_entries': len(rows), 'destination': str(D)}, sort_keys=True))
