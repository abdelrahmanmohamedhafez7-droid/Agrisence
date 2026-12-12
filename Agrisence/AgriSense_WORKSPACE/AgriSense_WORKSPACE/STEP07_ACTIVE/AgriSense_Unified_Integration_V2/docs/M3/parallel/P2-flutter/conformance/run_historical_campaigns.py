#!/usr/bin/env python3
"""Re-run the historical CP01/CP02 campaigns against their own immutable subject.

The R3 checkpoint changed the mock (`addressed_scope` plus the R3 integration export) *after* the
R2B evidence tag, so a historical validator pointed at the working tree measures the working tree,
not history. This runner therefore separates three things and reports all three:

``preservation``  every historical campaign's own ``evidence/`` directory is compared byte-for-byte
                  (Git blob SHA-1 per path) between its entry commit and what is on disk now, and the
                  whole package is diffed against the R3 entry so the R3 change set is explicit.
``reexecution``   campaigns whose validators read only the package (`CP02B-R2A`, `CP02B-R2B`) are
                  executed in a scratch export of their own entry commit. Their exit code and last
                  output lines are recorded as observed.
``live``          every historical validator is also executed against the working tree, so drift
                  caused by later work is recorded rather than assumed away.

No result is edited. A command that fails stays failing. Campaigns whose validators assert
repository-wide git provenance (`CP01-R4`, `CP02A`, `CP02B-R1A`, `CP02B-R1B`, `CP02B-R2`) need the
full ~400 MB historical tree plus a matching git index, so they are *not* re-executed here; that is
recorded as `NOT_REEXECUTED_ENVIRONMENT`, never as a pass.

    python conformance/run_historical_campaigns.py [--json PATH] [--skip-live]

Exit codes: 0 when every preservation check holds, 1 when a historical package was modified or a
re-executable campaign failed.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = ROOT.parents[8]
OWNED_PREFIX = ROOT.relative_to(REPO_ROOT).as_posix().rstrip('/') + '/'
OUTPUT = 'evidence/cp02b-r3/historical-campaigns.json'

# `entry` is the commit at which the campaign qualified its package (its own verified entry, not R3).
CAMPAIGNS = (
    {'campaign': 'CP01-R4', 'checkpoint': 'P2_CP01_R4_SOURCE_GROUNDED_ENDPOINT_INVENTORY',
     'entry': '89832b6a0c685fc0198ac3f81f751c877b470bd2', 'recorded_verdict': 'CP01_R4_QUALIFIED',
     'validator': 'conformance/validate_cp01_r4.py', 'package_scoped': False,
     'evidence': 'evidence/cp01-r4',
     'evidence_subject': '28b9fabcc47a5a9cc627799a7107b39a89ba6f87'},
    {'campaign': 'CP02A', 'checkpoint': 'P2_CP02A_FLUTTER_ARCHITECTURE_AND_DESIGN',
     'entry': '28b9fabcc47a5a9cc627799a7107b39a89ba6f87', 'recorded_verdict': 'CP02A_QUALIFIED',
     'validator': 'conformance/validate_cp02a.py', 'package_scoped': False,
     'evidence': 'evidence/cp02a',
     'evidence_subject': 'fe8b222f6380639bd9d179203273b6d5aa5d47ed'},
    {'campaign': 'CP02B-R1A', 'checkpoint': 'P2_CP02B_R1A_FIELD_BINDING_QUALIFICATION',
     'entry': 'fe8b222f6380639bd9d179203273b6d5aa5d47ed', 'recorded_verdict': 'R1A_QUALIFIED',
     'validator': 'conformance/validate_cp02b_r1a.py', 'package_scoped': False,
     'evidence': 'evidence/cp02b-r1a',
     'evidence_subject': '82ea7df529cdcadc9f05894243866b8c24ead3f9'},
    {'campaign': 'CP02B-R1B', 'checkpoint': 'P2_CP02B_R1B_PROPOSED_CONTRACT_QUALIFICATION',
     'entry': '82ea7df529cdcadc9f05894243866b8c24ead3f9', 'recorded_verdict': 'R1B_QUALIFIED',
     'validator': 'conformance/validate_cp02b_r1b.py', 'package_scoped': False,
     'evidence': 'evidence/cp02b-r1b',
     'evidence_subject': 'bf6bd0807774c9263e3a6aa161b09cc89897ede7'},
    {'campaign': 'CP02B-R2', 'checkpoint': 'P2_CP02B_R2_ENDPOINT_CONFORMANCE_QUALIFICATION',
     'entry': 'bf6bd0807774c9263e3a6aa161b09cc89897ede7', 'recorded_verdict': 'R2_QUALIFIED',
     'validator': 'conformance/validate_cp02b_r2.py', 'package_scoped': False,
     'evidence': 'evidence/cp02b-r2',
     'evidence_subject': 'c6c0a45a31bf609d3f670be6f29b6f134c14d1f1'},
    {'campaign': 'CP02B-R2A', 'checkpoint': 'P2_CP02B_R2A_FIXTURE_REPRODUCTION',
     'entry': 'c6c0a45a31bf609d3f670be6f29b6f134c14d1f1', 'recorded_verdict': 'R2A_QUALIFIED',
     'execution_subject': 'c04f15199d686a84aeee0f3156414254b35afdcf', 'package_scoped': True,
     'validator': 'conformance/validate_cp02b_r2a.py', 'evidence': 'evidence/cp02b-r2a',
     'evidence_subject': 'c04f15199d686a84aeee0f3156414254b35afdcf'},
    {'campaign': 'CP02B-R2B', 'checkpoint': 'P2_CP02B_R2B_JOURNEY_LIFECYCLE_QUALIFICATION',
     'entry': 'c04f15199d686a84aeee0f3156414254b35afdcf', 'recorded_verdict': 'R2B_QUALIFIED',
     'execution_subject': '5c46450ba0bf8eeb2be87c9fb216b6837c97928c', 'package_scoped': True,
     'validator': 'conformance/validate_cp02b_r2b.py', 'evidence': 'evidence/cp02b-r2b',
     'evidence_subject': '5c46450ba0bf8eeb2be87c9fb216b6837c97928c'},
)


def git(*args, check=True):
    return subprocess.run(['git', '-C', str(REPO_ROOT), *args], capture_output=True, text=True,
                          check=check)


def git_blob_sha(data):
    import hashlib
    return hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()


def entry_blobs(entry):
    listing = git('ls-tree', '-r', '--full-tree', entry, '--', OWNED_PREFIX).stdout
    blobs = {}
    for line in listing.splitlines():
        meta, _, path = line.partition('\t')
        _, kind, sha = meta.split()
        if kind == 'blob':
            blobs[path[len(OWNED_PREFIX):]] = sha
    return blobs


def subtree_state(commit, subpath):
    listing = git('ls-tree', '-r', '--full-tree', commit, '--', OWNED_PREFIX + subpath).stdout
    blobs = {}
    prefix = OWNED_PREFIX + (subpath.rstrip('/') + '/' if subpath else '')
    for line in listing.splitlines():
        meta, _, path = line.partition('\t')
        _, kind, sha = meta.split()
        if kind == 'blob' and path.startswith(prefix):
            blobs[path[len(prefix):]] = sha
    return blobs


def evidence_intact(campaign):
    recorded = subtree_state(campaign['evidence_subject'], campaign['evidence'])
    current = {}
    directory = ROOT / campaign['evidence']
    if directory.is_dir():
        for path in directory.rglob('*'):
            if path.is_file():
                current[path.relative_to(directory).as_posix()] = git_blob_sha(path.read_bytes())
    modified = sorted(p for p in (set(recorded) & set(current)) if recorded[p] != current[p])
    missing = sorted(set(recorded) - set(current))
    return {'evidence_dir': campaign['evidence'],
            'evidence_subject': campaign['evidence_subject'], 'file_count': len(recorded),
            'modified': modified, 'missing': missing,
            'intact': not modified and not missing}


def baseline_drift(baseline):
    """Every package file that differs from the checkpoint entry, i.e. exactly what R3 changed."""
    entry = subtree_state(baseline, '')
    entry.pop('manifests/artifact-manifest.json', None)
    current = {}
    for path in ROOT.rglob('*'):
        if not path.is_file() or '__pycache__' in path.parts or path.name.endswith('.pyc'):
            continue
        relative = path.relative_to(ROOT).as_posix()
        if relative in ('manifests/artifact-manifest.json', OUTPUT):
            continue
        current[relative] = git_blob_sha(path.read_bytes())
    modified = sorted(p for p in (set(entry) & set(current)) if entry[p] != current[p])
    deleted = sorted(set(entry) - set(current))
    added = sorted(set(current) - set(entry))
    return {'baseline': baseline, 'modified': modified, 'deleted': deleted, 'added': added}


def run_command(package_root, argv):
    process = subprocess.run([sys.executable, *argv], cwd=str(package_root), capture_output=True,
                             text=True, timeout=1800)
    output = (process.stdout + process.stderr).strip().splitlines()
    return {'command': 'python ' + ' '.join(argv), 'exit_code': process.returncode,
            'tail': output[-10:]}


def reexecute(campaign):
    if not campaign['package_scoped']:
        return {'status': 'NOT_REEXECUTED_ENVIRONMENT',
                'reason': ('the validator asserts repository-wide git provenance and needs the full '
                           'historical tree plus a matching git index; only its preserved package is '
                           'verified here')}
    scratch = Path(tempfile.mkdtemp(prefix='cp02b-r3-subject-'))
    try:
        archive = subprocess.run(['git', '-C', str(REPO_ROOT), 'archive', '--format=tar',
                                  campaign['execution_subject'], OWNED_PREFIX],
                                 capture_output=True, check=True)
        tarball = scratch / 'subject.tar'
        tarball.write_bytes(archive.stdout)
        subprocess.run(['tar', '-xf', str(tarball), '-C', str(scratch)], check=True)
        package_root = scratch / OWNED_PREFIX
        result = run_command(package_root, [campaign['validator']])
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    result['status'] = 'PASS' if result['exit_code'] == 0 else 'FAIL'
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--json', default=None)
    parser.add_argument('--skip-live', action='store_true')
    args = parser.parse_args(argv)

    head = git('rev-parse', 'HEAD').stdout.strip()
    records = []
    for campaign in CAMPAIGNS:
        record = {'campaign': campaign['campaign'], 'checkpoint': campaign['checkpoint'],
                  'entry': campaign['entry'], 'recorded_verdict': campaign['recorded_verdict'],
                  'validator': campaign['validator']}
        record['evidence_intact'] = evidence_intact(campaign)
        record['reexecution'] = reexecute(campaign)
        if not args.skip_live:
            live = run_command(ROOT, [campaign['validator']])
            live['status'] = 'PASS' if live['exit_code'] == 0 else 'FAIL'
            record['live'] = live
        records.append(record)

    document = {
        'campaign': 'CP02B-R3 historical campaign split',
        'working_head': head,
        'entry_of_this_checkpoint': '5c46450ba0bf8eeb2be87c9fb216b6837c97928c',
        'note': ('Historical subjects are immutable: each campaign is judged at its own entry commit. '
                 'Preservation compares Git blob SHA-1 per path for the package subtree. Live results '
                 'are recorded so later drift is visible; they are not used to rewrite a historical '
                 'verdict. CP01-R4, CP02A, R1A, R1B and R2 assert repository-wide provenance and are '
                 'therefore not re-executed off-tree; CP02B-R2A and CP02B-R2B are re-executed from '
                 'their own exported subjects.'),
        'baseline_drift': baseline_drift('5c46450ba0bf8eeb2be87c9fb216b6837c97928c'),
        'campaigns': records,
        'evidence_failures': [r['campaign'] for r in records if not r['evidence_intact']['intact']],
        'reexecution_failures': [r['campaign'] for r in records
                                 if r['reexecution'].get('status') == 'FAIL'],
        'live_failures': [r['campaign'] for r in records if r.get('live', {}).get('status') == 'FAIL'],
    }
    target = Path(args.json) if args.json else ROOT / OUTPUT
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(document, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'evidence_failures': document['evidence_failures'],
                      'reexecution_failures': document['reexecution_failures'],
                      'live_failures': document['live_failures'],
                      'reexecuted': [r['campaign'] for r in records
                                     if r['reexecution'].get('status') in ('PASS', 'FAIL')]}, indent=2))
    return 0 if not document['evidence_failures'] and not document['reexecution_failures'] else 1


if __name__ == '__main__':
    sys.exit(main())
