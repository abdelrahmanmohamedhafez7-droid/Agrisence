#!/usr/bin/env python3
"""Record publication-precheck diagnostics and regenerate the screened R2 manifest."""
import hashlib
import re
import shutil
from pathlib import Path

W = Path('/home/user/central-integration-cp01-b-r2-arena-d047b5b9-attempt-001')
D = W/'checkout/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/docs/M3/central_integration/evidence/cp01-b/r2-environment-recovery'
record = '''PUBLICATION_PRECHECK_ATTEMPT1=DIAGNOSTIC_ONLY_NO_COMMIT_OR_PUSH
GIT_DIFF_CHECK=FAIL_WHITESPACE_ONLY; Markdown hard-break spaces and one raw Ultralytics output trailing space were retained as evidence bytes.
PRESTAGED_MANIFEST_VERIFICATION=PASS entries=74.
FOLLOWUP_INVENTORY=12 reviewed .log files were omitted by ordinary git add because the repository ignore rule covers logs; no ignored file was silently accepted as published.
CORRECTION=record the diagnostic, explicitly force-add only the screened R2 evidence prefix, and require exact working/index/committed manifest equality.
PUBLICATION_FINALIZER_ATTEMPT1=FAIL_EXTENSIONLESS_MANIFEST_SUFFIX_ASSERTION; no commit or push occurred.
CORRECTION=permit exactly ORIGINAL_SHA256SUMS and PUBLISHED_SHA256SUMS during content screening; make finalization idempotent and rerun all checks.
PUBLICATION_COMMIT_ATTEMPT1=FAIL_AUTHOR_IDENTITY_UNKNOWN; Git rejected the commit before creating it; staged evidence and execution HEAD remained unchanged.
CORRECTION=set only the fresh clone's repo-local author/committer to the existing branch noreply identity; no global configuration or credential change.
APPLICATION_OR_RUNTIME_EFFECT=NONE.
'''
src_record = W/'evidence/publication-precheck-attempt1.txt'
src_record.write_text(record)
dst_record = D/'failed-attempts/publication-precheck-attempt1.txt'
dst_record.parent.mkdir(parents=True, exist_ok=True)
shutil.copyfile(src_record, dst_record)

new = 'FAILED_ATTEMPTS=mandatory runtime static gate failed on libGL, complete metadata comparison then also identified libGLX; one private hash-inventory glob included `__pycache__` and was corrected to regular files; publication precheck recorded whitespace-only diff-check output and 12 ignored logs omitted by ordinary `git add`, corrected by exact-prefix forced staging plus manifest equality; finalizer attempt 1 omitted extensionless manifests from allowed suffixes and was corrected; commit attempt 1 lacked author identity and was corrected with fresh-clone-local existing noreply identity. No application failed attempt exists.'
for packet in (W/'evidence/CENTRAL-INTEGRATION-CP01-B-R2-coordination-packet.md', D/'CENTRAL-INTEGRATION-CP01-B-R2-coordination-packet.md'):
    lines = packet.read_text().splitlines()
    matches = [i for i, line in enumerate(lines) if line.startswith('FAILED_ATTEMPTS=')]
    assert len(matches) == 1, packet
    lines[matches[0]] = new
    packet.write_text('\n'.join(lines)+'\n')
method = D/'publication-method.md'
text = method.read_text()
note = '\nThe first publication precheck retained whitespace-only diff-check output and\nfound 12 reviewed logs omitted by the repository ignore rule. The diagnostic is\npreserved under `failed-attempts/`; only the screened R2 prefix is force-added,\nand working/index/committed manifest equality is mandatory.\n'
if '12 reviewed logs omitted' not in text:
    method.write_text(text+note)
shutil.copyfile(Path(__file__), D/'commands/finalize_r2_publication.py')

allowed = {'.md', '.json', '.txt', '.log', '.py', '.sh', '.sha256', '.exit'}
secret_patterns = [re.compile(x, re.I) for x in (
    r'ghp_[A-Za-z0-9]+', r'github_pat_[A-Za-z0-9_]+',
    r'-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----',
    r'Authorization\s*:\s*\S+', r'Bearer\s+[A-Za-z0-9._~+/-]+=*',
    r'AKIA[0-9A-Z]{16}', r'https?://[^\s/]+:[^\s/@]+@',
)]
for p in D.rglob('*'):
    assert not p.is_symlink(), p
    if not p.is_file():
        continue
    assert p.suffix in allowed or p.name in {'ORIGINAL_SHA256SUMS', 'PUBLISHED_SHA256SUMS'}, p
    assert not any(x in p.name.lower() for x in (
        'sqlite', 'state.db', '.pt', '.pth', '.whl', '.tar', '.zip', '.xml', '.junit',
        '__pycache__', '.pyc', '.so', '.bin', '.onnx', '.pickle')), p
    data = p.read_bytes()
    assert b'\x00' not in data, p
    assert not any(pattern.search(data.decode('utf-8')) for pattern in secret_patterns), p
rows = []
for p in sorted(D.rglob('*')):
    if p.is_file() and p.name not in {'ORIGINAL_SHA256SUMS', 'PUBLISHED_SHA256SUMS', 'SCREENING.txt'}:
        rows.append(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  ./{p.relative_to(D).as_posix()}')
manifest = '\n'.join(rows)+'\n'
(D/'ORIGINAL_SHA256SUMS').write_text(manifest)
(D/'PUBLISHED_SHA256SUMS').write_text(manifest)
(W/'evidence/BLOCKED_ORIGINAL_SHA256SUMS').write_text(manifest)
total = len(rows)+3
(D/'SCREENING.txt').write_text(f'''CP01B_R2_PUBLICATION_SCREENING=PASS
CONTENT_FILES={total}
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
''')
print(f'R2_PUBLICATION_FINALIZED=PASS CONTENT_FILES={total} MANIFEST_ENTRIES={len(rows)}')
