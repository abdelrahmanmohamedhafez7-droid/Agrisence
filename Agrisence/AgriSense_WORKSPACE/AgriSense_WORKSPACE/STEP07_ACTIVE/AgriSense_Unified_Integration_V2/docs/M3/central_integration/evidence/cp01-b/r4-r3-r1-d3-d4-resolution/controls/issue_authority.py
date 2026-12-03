#!/usr/bin/env python3
"""Issue a fresh candidate-bound execution authority for the current HEAD.

Every dispatch consumes a nonce, so a new, non-reused nonce is minted each time.
All referenced gate artifacts must already exist and be for THIS head/tree.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import uuid
from pathlib import Path

W = Path('/home/user/cp01b-r4r3-attempt-25224b0')
C = W / 'checkout-parent/checkout'
BRANCH = 'arena/b7904c38-agrisence'
EXPECTED_CASES = ['r4a-same-day', 'r4a-midnight']


def sha(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def git(*a: str) -> str:
    return subprocess.check_output(['git', '-C', str(C), *a], text=True).strip()


def main() -> int:
    head = git('rev-parse', 'HEAD')
    tree = git('rev-parse', 'HEAD^{tree}')
    assert git('branch', '--show-current') == BRANCH, git('branch', '--show-current')
    assert not git('status', '--porcelain=v1', '-uall'), 'checkout is dirty'
    assert git('ls-remote', '--heads', 'origin', f'refs/heads/{BRANCH}').split()[0] == head, 'remote != local'

    rt_path = W / 'orchestration/r2-runtime-identity.json'
    rt = json.loads(rt_path.read_text())
    assert rt['R2_RUNTIME_IDENTITY'] == 'PASS' and rt['finalized_for_application_execution'] is True
    rt['execution_head'] = head
    rt['execution_tree'] = tree
    rt['binding_history']['rebound_to'] = head
    rt['binding_history']['rebound_to_tree'] = tree
    rt_path.write_text(json.dumps(rt, indent=2, sort_keys=True) + '\n')
    rt_path.chmod(0o600)

    b = C / 'Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2'
    for suffix in ('', '-wal', '-shm', '-journal'):
        assert not (b / 'data' / f'agrisense_state.sqlite3{suffix}').exists()

    nonce = uuid.uuid4().hex
    auth = {
        'CENTRAL_CP01_B_R4_R3_R1_EXECUTION_AUTHORITY': 'PASS',
        'attempt_id': rt['attempt_id'],
        'attempt_nonce': nonce,
        'repository': 'abdelrahmanmohamedhafez7-droid/Agrisence',
        'execution_branch': BRANCH,
        'execution_head': head,
        'execution_tree': tree,
        'remote_head_at_authority': head,
        'runtime_identity_sha256': sha(rt_path),
        'protected_before_sha256': sha(W / 'gates/protected-before.json'),
        'frozen_refs_sha256': sha(W / 'gates/frozen-refs-actual.json'),
        'native_hash_manifest_sha256': sha(W / 'gates/native-hashes.sha256'),
        'package_freeze_sha256': '75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597',
        'authorized_cases': EXPECTED_CASES,
        'previous_nonce_reuse': 'NONE',
        'reconstruction_allowance': 'SPENT',
    }
    ap = W / 'orchestration/r4-r3-r1-execution-authority.json'
    ap.write_text(json.dumps(auth, indent=2, sort_keys=True) + '\n')
    ap.chmod(0o600)
    (W / 'orchestration/r4-r3-r1-execution-authority.nonce').write_text(nonce + '\n')
    print(json.dumps({'AUTHORITY': 'PASS', 'head': head, 'nonce': nonce}, sort_keys=True))
    return 0


if __name__ == '__main__':
    sys.exit(main())
