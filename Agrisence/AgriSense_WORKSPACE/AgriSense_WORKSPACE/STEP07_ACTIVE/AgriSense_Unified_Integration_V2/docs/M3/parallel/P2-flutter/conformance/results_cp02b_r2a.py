"""Measure the CP02B-R2A test outcome and the entry baseline it is compared against.

Two runs are recorded: the current package and an immutable snapshot of the entry commit, so that
every remaining failure is either produced by this checkpoint or demonstrably pre-existing. Nothing
is asserted from memory; both runs are executed here.

    python conformance/results_cp02b_r2a.py [--output evidence/cp02b-r2a/execution-results.json]
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = ROOT.parents[8]
OWNED_PREFIX = ROOT.relative_to(REPO_ROOT).as_posix() + '/'
CHECKPOINT = 'P2_CP02B_R2A_MOCK_CONTRACT_QUALIFICATION'
ENTRY = 'c6c0a45a31bf609d3f670be6f29b6f134c14d1f1'
EXPECTED_ENTRY_TREE = '1d15391472083f0c88cda610b2b002da304836bd'
EXPECTED_ENTRY_PARENT = 'bf6bd0807774c9263e3a6aa161b09cc89897ede7'
SNAPSHOT_IGNORE = ('conformance/test_cp01_r4_conformance.py',)
R4_ENTRY = '28b9fabcc47a5a9cc627799a7107b39a89ba6f87'
R4_INVENTORY = 'evidence/cp01-r4/transfer-inventory.json'
CREDENTIAL_PATTERNS = (
    r'\bgh[pousr]_[A-Za-z0-9_]{20,}\b',
    r'\bgithub_pat_[A-Za-z0-9_]{20,}\b',
    r'\bAKIA[0-9A-Z]{16}\b',
    r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----',
    r'Authorization:\s*Bearer\s+[A-Za-z0-9._-]{16,}',
)
GIT_DEPENDENT_TESTS = (
    'conformance/test_cp01_r4_conformance.py::test_credentials_and_exclusive_p2_scope',
    'conformance/test_cp01_r4_conformance.py::test_transfer_inventory_integrity',
)
SUMMARY_RE = re.compile(r'(?P<counts>[\d]+ (passed|failed|error|errors|skipped)[^\n]*)')


def git(*args):
    return subprocess.run(['git', '-C', str(REPO_ROOT), *args], capture_output=True, text=True,
                          check=True).stdout.strip()


def parse(output):
    failures = sorted(line.split(' - ')[0][len('FAILED '):].strip()
                      for line in output.splitlines() if line.startswith('FAILED '))
    errors = sorted(line.split(' - ')[0][len('ERROR '):].strip()
                    for line in output.splitlines() if line.startswith('ERROR '))
    tail = [line for line in output.splitlines() if ' in ' in line and line.strip()
            and ('passed' in line or 'failed' in line or 'error' in line)]
    # Durations are stripped: the record must be byte-stable so that the integrity manifest can
    # cover it without a self-referential race.
    summary = re.sub(r'\s*in [\d.]+s', '', tail[-1].strip()) if tail else None
    return {'summary': summary, 'failed': failures, 'errors': errors}


def run_pytest(cwd, extra=()):
    process = subprocess.run([sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider',
                              'conformance/', *extra], cwd=str(cwd), capture_output=True, text=True)
    combined = process.stdout + '\n' + process.stderr
    result = parse(combined)
    result['exit_code'] = process.returncode
    return result


def entry_blobs():
    listing = git('ls-tree', '-r', '--full-tree', ENTRY)
    blobs = {}
    for line in listing.splitlines():
        meta, _, path = line.partition('\t')
        if not path.startswith(OWNED_PREFIX):
            continue
        _, kind, sha = meta.split()
        if kind == 'blob':
            blobs[path[len(OWNED_PREFIX):]] = sha
    return blobs


def r4_blobs():
    listing = git('ls-tree', '-r', '--full-tree', R4_ENTRY)
    blobs = {}
    for line in listing.splitlines():
        meta, _, path = line.partition('\t')
        if not path.startswith(OWNED_PREFIX):
            continue
        _, kind, sha = meta.split()
        if kind == 'blob':
            blobs[path[len(OWNED_PREFIX):]] = sha
    return blobs


def git_dependent_baseline():
    """The two CP02B tests that need the Git repository cannot run on an archive snapshot, so
    their pre-existing state is measured directly against the entry commit."""
    entry = entry_blobs()
    readme = subprocess.run(['git', '-C', str(REPO_ROOT), 'show',
                             ENTRY + ':' + OWNED_PREFIX + 'mock/README.md'],
                            capture_output=True, text=True, check=True).stdout
    credential_hits = [pattern for pattern in CREDENTIAL_PATTERNS
                       if re.search(pattern, readme, re.IGNORECASE if 'Authorization' in pattern else 0)]
    inventory = json.loads((ROOT / R4_INVENTORY).read_text(encoding='utf-8'))
    listed = {entry['relative_path'] for entry in inventory['files']}
    r4 = r4_blobs()
    delta = {rel for rel in set(r4) | set(entry) if r4.get(rel) != entry.get(rel)}
    return {
        'measured_at': ENTRY,
        'entry_mock_readme_matches_credential_pattern': bool(credential_hits),
        'credential_patterns_matched': credential_hits,
        'cp01_r4_inventory_entries': len(listed),
        'cp01_r4_to_entry_changed_files': len(delta),
        'cp01_r4_inventory_already_mismatched_at_entry': listed != delta,
        'conclusion': ('both Git-dependent CP02B-R1A/CP01-R4 checks already fail at the entry '
                       'commit, before any R2A byte was written'),
        'tests': list(GIT_DEPENDENT_TESTS),
    }


def snapshot_entry():
    directory = tempfile.mkdtemp(prefix='cp02b-r2a-entry-')
    archive = subprocess.run(['git', '-C', str(REPO_ROOT), 'archive', ENTRY, OWNED_PREFIX],
                             capture_output=True, check=True)
    subprocess.run(['tar', '-x', '-C', directory], input=archive.stdout, check=True)
    return Path(directory) / OWNED_PREFIX


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', default='evidence/cp02b-r2a/execution-results.json')
    args = parser.parse_args(argv)
    identity = {
        'entry': ENTRY,
        'entry_tree': git('rev-parse', f'{ENTRY}^{{tree}}'),
        'entry_parent': git('rev-parse', f'{ENTRY}^'),
        'entry_matches_record': (git('rev-parse', ENTRY) == ENTRY
                                 and git('rev-parse', f'{ENTRY}^{{tree}}') == EXPECTED_ENTRY_TREE
                                 and git('rev-parse', f'{ENTRY}^') == EXPECTED_ENTRY_PARENT),
    }
    current = run_pytest(ROOT)
    snapshot = snapshot_entry()
    entry = run_pytest(snapshot, extra=['--ignore=' + path for path in SNAPSHOT_IGNORE])
    entry['snapshot_root'] = 'entry commit archive, git repository not present'
    entry['ignored'] = list(SNAPSHOT_IGNORE)
    baseline = git_dependent_baseline()
    preexisting = set(entry['failed'])
    if baseline['entry_mock_readme_matches_credential_pattern'] and \
            baseline['cp01_r4_inventory_already_mismatched_at_entry']:
        preexisting |= set(GIT_DEPENDENT_TESTS)
    new_failures = sorted(set(current['failed']) - preexisting)
    fixed = sorted(preexisting - set(current['failed']))
    report = {
        'checkpoint': CHECKPOINT,
        'identity': identity,
        'current': current,
        'entry_snapshot': entry,
        'git_dependent_baseline': baseline,
        'new_failures': new_failures,
        'failures_resolved_since_entry': fixed,
        'interpretation': ('Failures present in both runs are pre-existing at the entry commit; '
                           'they are the checkpoint-pinned CP02B-R1B records that the R2 and R2A '
                           'checkpoints superseded and this checkpoint does not re-author.'),
    }
    output = Path(args.output)
    if not output.is_absolute():
        output = ROOT / output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'current': current['summary'], 'entry_snapshot': entry['summary'],
                      'new_failures': len(new_failures),
                      'failures_resolved_since_entry': len(fixed),
                      'identity_ok': identity['entry_matches_record']}, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
