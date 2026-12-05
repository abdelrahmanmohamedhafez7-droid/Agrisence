#!/usr/bin/env python3
"""Narrowly scoped publication guard for the Central F02-C lane.

Exists because CP02 pushed one commit to the forbidden duplicate spelling of this
lane's branch. The failure mode was human: the two ref names differ by a single
character and were typed literally into the push command.

This guard removes the possibility rather than adding a warning:

  * the destination is a fixed literal, never assembled or retyped;
  * the same literal is used for validation and for the push itself;
  * the forbidden spelling is refused explicitly and by exact comparison;
  * the remote head is measured fresh, not read from a tracking ref;
  * fast-forward ancestry and the changed-path inventory are proven before pushing;
  * `--force` and `--force-with-lease` are structurally unavailable.

Usage:
    guard_publish.py --check-wrong-spelling          non-mutating control
    guard_publish.py --candidate HEAD                dry run (default)
    guard_publish.py --candidate HEAD --publish      fast-forward publication
"""
from __future__ import annotations

import argparse
import subprocess
import sys

# --------------------------------------------------------------------------- #
# Fixed literals. These are the only destination strings this program knows.
# --------------------------------------------------------------------------- #
REPOSITORY = 'abdelrahmanmohamedhafez7-droid/Agrisence'
EXPECTED_ORIGIN = 'https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence.git'

ALLOWED_TARGET = 'refs/heads/arena/b7904c38-agrisence'      # final 'e'
FORBIDDEN_TARGET = 'refs/heads/arena/b7904c38-agrisense'    # final 's'

# The authorized changed-path inventory for this checkpoint.
ALLOWED_PATH_PREFIXES = (
    'iot/f02c_contracts.py',
    'iot/f02c_schema.py',
    'iot/f02c_repository.py',
    'iot/f02c_worker.py',
    'iot/f02c_read.py',
    'iot/f02_managed_database.py',
    'tests/test_f02c_',
    # CP02-R2 scope, named individually rather than by a broad directory grant.
    'docs/M3/central_integration/evidence/f02-c/cp02-r2-micro-closeout/',
    # The one pre-existing packet file this checkpoint was instructed to correct:
    # the CP02 incident record. Named in full rather than by a directory prefix so
    # that no other file in cp02-bounded-implementation/ becomes writable.
    'docs/M3/central_integration/evidence/f02-c/cp02-bounded-implementation/'
    '06-PUBLICATION-INCIDENT-AND-RESTORATION.md',
)


class GuardRefusal(RuntimeError):
    """Publication refused. Raised before any mutating Git command runs."""


def _git(*args, check=True, cwd=None):
    proc = subprocess.run(['git', *args], capture_output=True, text=True, cwd=cwd)
    if check and proc.returncode != 0:
        raise GuardRefusal(f'git {" ".join(args)} failed: {proc.stderr.strip()}')
    return proc


def assert_destination(destination: str) -> str:
    """Refuse anything that is not exactly the approved literal.

    Exact comparison, not a prefix or a normalised match: the whole point is that
    a one-character difference is not "close enough".
    """
    if destination == FORBIDDEN_TARGET:
        raise GuardRefusal(
            f'FORBIDDEN destination refused: {destination!r} is the duplicate ref '
            f'and must never be published to')
    if destination != ALLOWED_TARGET:
        raise GuardRefusal(
            f'destination refused: {destination!r} is not the approved literal '
            f'{ALLOWED_TARGET!r}')
    return destination


def assert_origin(cwd):
    url = _git('remote', 'get-url', 'origin', cwd=cwd).stdout.strip()
    if url != EXPECTED_ORIGIN:
        raise GuardRefusal(f'origin refused: {url!r} != {EXPECTED_ORIGIN!r}')
    return url


def remote_head(destination: str, cwd) -> str:
    """Measure the authenticated remote head fresh. Never trust a tracking ref."""
    out = _git('ls-remote', 'origin', destination, cwd=cwd).stdout.strip()
    if not out:
        raise GuardRefusal(f'remote ref not found: {destination}')
    sha = out.split()[0]
    if len(sha) != 40:
        raise GuardRefusal(f'malformed remote head: {sha!r}')
    return sha


def local_head(candidate: str, cwd) -> str:
    return _git('rev-parse', '--verify', f'{candidate}^{{commit}}', cwd=cwd).stdout.strip()


def assert_fast_forward(old: str, new: str, cwd) -> None:
    proc = _git('merge-base', '--is-ancestor', old, new, cwd=cwd, check=False)
    if proc.returncode != 0:
        raise GuardRefusal(
            f'not a fast-forward: {old} is not an ancestor of {new}. '
            f'History rewriting is not authorized.')


def changed_paths(old: str, new: str, cwd) -> list[str]:
    out = _git('diff', '--name-only', old, new, cwd=cwd).stdout
    return [line for line in out.splitlines() if line.strip()]


def assert_authorized_paths(paths, cwd) -> list[str]:
    """Paths are checked relative to the active backend root, not the git root."""
    root = _git('rev-parse', '--show-toplevel', cwd=cwd).stdout.strip()
    prefix = ('Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/'
              'AgriSense_Unified_Integration_V2/')
    offenders = []
    for path in paths:
        if not path.startswith(prefix):
            offenders.append(path)
            continue
        if not path[len(prefix):].startswith(ALLOWED_PATH_PREFIXES):
            offenders.append(path)
    if offenders:
        raise GuardRefusal('unauthorized changed paths: ' + ', '.join(offenders))
    return paths


def check_wrong_spelling() -> int:
    """Non-mutating control: prove the forbidden spelling is refused."""
    print('  control: exact-literal destination enforcement')
    refusals = 0
    for probe in (FORBIDDEN_TARGET,
                  'refs/heads/arena/b7904c38-agrisence ',   # trailing space
                  'refs/heads/arena/B7904C38-AGRISENCE',    # case
                  'refs/heads/arena/b7904c38-agrisence/..', # traversal
                  'refs/heads/*b7904c38*',                  # wildcard
                  ALLOWED_TARGET.replace('agrisence', 'agrisense')):
        try:
            assert_destination(probe)
        except GuardRefusal as exc:
            refusals += 1
            print(f'    REFUSED {probe!r}')
            print(f'            {exc}')
        else:
            print(f'    ACCEPTED {probe!r}  <-- DEFECT')
            return 1
    try:
        assert_destination(ALLOWED_TARGET)
        print(f'    ACCEPTED {ALLOWED_TARGET!r} (approved)')
    except GuardRefusal as exc:
        print(f'    REFUSED approved literal: {exc}  <-- DEFECT')
        return 1
    print(f'  control passed: {refusals} wrong spellings refused, '
          f'approved literal accepted')
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog='guard_publish')
    parser.add_argument('--candidate', default='HEAD')
    parser.add_argument('--publish', action='store_true')
    parser.add_argument('--check-wrong-spelling', action='store_true')
    parser.add_argument('--cwd', default=None)
    args = parser.parse_args(argv)

    if args.check_wrong_spelling:
        return check_wrong_spelling()

    # Everything below validates BEFORE any mutating command is constructed.
    destination = assert_destination(ALLOWED_TARGET)
    origin = assert_origin(args.cwd)
    old = remote_head(destination, args.cwd)
    new = local_head(args.candidate, args.cwd)
    assert_fast_forward(old, new, args.cwd)
    paths = assert_authorized_paths(changed_paths(old, new, args.cwd), args.cwd)

    print(f'  origin       {origin}')
    print(f'  destination  {destination}')
    print(f'  remote head  {old}')
    print(f'  candidate    {new}')
    print(f'  fast-forward yes, {len(paths)} changed paths, all authorized')
    for path in paths:
        print(f'    {path}')

    if not args.publish:
        print('  DRY RUN: no push performed')
        return 0
    if old == new:
        print('  already published; nothing to push')
        return 0

    # The push uses the very literal that was validated above. It is not rebuilt.
    print('  publishing...')
    _git('push', 'origin', f'{new}:{destination}', cwd=args.cwd)

    after = remote_head(destination, args.cwd)
    if after != new:
        raise GuardRefusal(
            f'post-publication verification failed: remote {after} != candidate {new}')
    print(f'  published and verified: {after}')
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except GuardRefusal as exc:
        print(f'  GUARD REFUSED: {exc}', file=sys.stderr)
        raise SystemExit(2)
