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

CP02-R4 extends the same guard rather than introducing a second one: the allowed
inventory now covers the R4 evidence directory and the F03 design directory, and
the inventory is split into two named groups so that the "publish the F02-C
executable corrections and the F03 design separately" requirement is enforced
structurally (`--check-commit`) instead of by care.

Usage:
    guard_publish.py --check-wrong-spelling          non-mutating control
    guard_publish.py --check-commit <sha> [...]      per-commit group separation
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

# The authorized changed-path inventory for this checkpoint (CP02-R4).
#
# Split into named groups because R4 publishes TWO commits, and the separation is
# a requirement rather than a convenience: the F02-C executable corrections must
# not travel in the same commit as the F03 design-only documentation. Recording
# the groups here lets `--check-commit` prove that separation structurally instead
# of trusting that whoever staged the files remembered it.
GROUP_F02C_EXECUTABLE = (
    'iot/f02c_contracts.py',
    'iot/f02c_schema.py',
    'iot/f02c_repository.py',
    'iot/f02c_worker.py',
    'iot/f02c_read.py',
    'iot/f02_managed_database.py',
    'tests/test_f02c_',
    # R4 Package A evidence: corrections A01-A04 plus the additive A05
    # reconciliation. The R3 packet above is NOT rewritten -- A05 records its
    # supersession additively, which is why that directory has no R4 prefix.
    'docs/M3/central_integration/evidence/f02-c/cp02-r4-acceptance-prerequisites/',
    # R5 Package A evidence: the reuse-closure packet for A01/A02, including the
    # attributed execution record and the pinned required-node set.
    'docs/M3/central_integration/evidence/f02-c/cp02-r5-reuse-closure/',
)

GROUP_F03_DESIGN = (
    # Design only. Zero executable source changes in this group, by construction:
    # no iot/ or tests/ prefix appears here.
    'docs/M3/central_integration/evidence/f03/cp01-command-ledger-design/',
)

GROUP_F03_EXECUTABLE = (
    # The CP02 implementation. This group owns the F03 modules and their controls
    # and nothing else, so the "publish the executable candidate before the
    # evidence that describes it" ordering is enforced rather than remembered.
    'iot/f03_contracts.py',
    'iot/f03_schema.py',
    'iot/f03_ledger.py',
    'iot/f03_outbox.py',
    'iot/f03_inbox.py',
    'iot/f03_reconciliation.py',
    'iot/f03_authority.py',
    'tests/test_f03_cp02_isolated.py',
    'tests/test_f03_b07_matrix.py',
    'docs/M3/central_integration/evidence/f03/cp02-isolated-implementation/',
)

GROUP_F03_CP03_EXECUTABLE = (
    # CP03. Only the files CP03 *introduces* are listed here. The seven CP02 modules are
    # corrected in place, and their paths already belong to F03_EXECUTABLE -- re-declaring
    # them made the CP02 commit 1a8c4b5b classify as a mixture because the CP03 prefix
    # matched first. Group membership is a property of the path, not of the checkpoint
    # that touched it.
    'iot/f03_clock.py',        # A02 durable trusted-time high-water
    'iot/f03_connected.py',    # A03 connected F01 v3 authority
    'iot/f03_domain.py',       # Package B connected domain simulation adapter
    'iot/f03_prepare.py',      # F03-A domain-authoritative preparation (Central-authorised
                                # minimum new F03-owned adapter module, FINAL checkpoint)
    'iot/f03_wire.py',
    'tests/test_f03_cp03_connected.py',
    'tests/test_f03_cp03_entry.py',
)

GROUP_F03_CP03_EVIDENCE = (
    # Package A entry qualification and Package B connected simulation evidence live in
    # separate roots so neither can absorb the other's files.
    'docs/M3/central_integration/evidence/f03/cp03-entry-qualification/',
    'docs/M3/central_integration/evidence/f03/cp03-connected-simulation/',
    # The closeout round. Its own root rather than a subdirectory of either package, for the
    # same reason the two above are separate: a checkpoint that measures a different set of
    # predicates should not be able to absorb or be absorbed by another's evidence.
    'docs/M3/central_integration/evidence/f03/cp03-connected-boundary-closeout/',
    # The finite D01-D03 closeout and its runtime handoff. A third root rather than an
    # addition to the previous one, for the same reason each round has its own: evidence that
    # answers a different set of predicates should be readable on its own.
    'docs/M3/central_integration/evidence/f03/final-connected-admission-runtime-handoff/',
    'docs/M3/central_integration/evidence/f03/pre-f04-finite-reuse-gate/',
    'docs/M3/central_integration/evidence/f03/final-domain-contract-reuse-closure/',
    # The pre-F04 integrated lifecycle gate. Its own root because it measures a different
    # predicate set: one lifecycle boundary exercised through a normal command-consuming
    # path, plus the I01/I02/I03 reuse guards.
    'docs/M3/central_integration/evidence/f03/integrated-lifecycle-reuse-gate/',
    # The F04 entry consumer gate. Its own root: a different predicate set again -- the
    # live owned consumer, run-correlated stop and explicit abandonment eligibility.
    'docs/M3/central_integration/evidence/f03/f04-entry-consumer-gate/',
)

GROUP_F04_PREPARATION = (
    # Documentation only. F04_EXECUTABLE_IMPLEMENTATION is not authorized, so this group
    # exists to hold preparation material and must never carry an implementation file.
    'docs/M3/central_integration/evidence/f04/preparation/',
)

GROUP_COORDINATION_EVIDENCE = (
    # The R5 attribution record covers the F02-C population and the F03 CP02 population in
    # ONE run, because they were measured together against one published candidate. A
    # commit that spans both lanes is therefore expected here and only here: this group is
    # evidence about a publication, not source that changes behaviour.
    'docs/M3/central_integration/evidence/f02-c/cp02-r5-reuse-closure/',
    'docs/M3/central_integration/evidence/f03/cp02-isolated-implementation/',
    # The guard itself. It is edited when a group is added, so it travels with the change
    # that depends on it rather than being stranded in the F02-C executable group.
    'docs/M3/central_integration/evidence/f02-c/cp02-r4-acceptance-prerequisites/guard_publish.py',
)

ALLOWED_PATH_PREFIXES = (GROUP_F02C_EXECUTABLE + GROUP_F03_DESIGN
                         + GROUP_F03_EXECUTABLE + GROUP_COORDINATION_EVIDENCE
                         + GROUP_F03_CP03_EXECUTABLE + GROUP_F03_CP03_EVIDENCE
                         + GROUP_F04_PREPARATION)

# Prefix -> group name, for the per-commit separation proof.
# Order matters: the first matching prefix wins, so the most specific groups are listed
# first. Without this, the broader F02-C prefix 'evidence/f02-c/' would claim the R5
# coordination evidence that lives under it, and the R5 commit would be judged a mixture.
GROUP_OF_PREFIX = (
    [(p, 'F03_CP03_EVIDENCE') for p in GROUP_F03_CP03_EVIDENCE]
    + [(p, 'F03_CP03_EXECUTABLE') for p in GROUP_F03_CP03_EXECUTABLE]
    + [(p, 'COORDINATION_EVIDENCE') for p in GROUP_COORDINATION_EVIDENCE]
    + [(p, 'F03_EXECUTABLE') for p in GROUP_F03_EXECUTABLE]
    + [(p, 'F02C_EXECUTABLE') for p in GROUP_F02C_EXECUTABLE]
    + [(p, 'F03_DESIGN') for p in GROUP_F03_DESIGN]
    + [(p, 'F04_PREPARATION') for p in GROUP_F04_PREPARATION]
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


def group_of(path: str) -> str:
    """Classify a backend-root-relative path into its publication group."""
    for prefix, name in GROUP_OF_PREFIX:
        if path.startswith(prefix):
            return name
    return 'UNAUTHORIZED'


BACKEND_PREFIX = ('Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/'
                  'AgriSense_Unified_Integration_V2/')


def commit_paths(sha: str, cwd) -> list[str]:
    """Backend-root-relative paths touched by a single commit."""
    out = _git('diff-tree', '--no-commit-id', '--name-only', '-r', sha, cwd=cwd).stdout
    paths = []
    for line in out.splitlines():
        line = line.strip()
        if not line:
            continue
        if not line.startswith(BACKEND_PREFIX):
            raise GuardRefusal(f'commit {sha} touches a path outside the backend root: {line}')
        paths.append(line[len(BACKEND_PREFIX):])
    return paths


def assert_single_group(sha: str, cwd) -> str:
    """Refuse a commit that mixes publication groups.

    This is the structural form of "publish F02-C executable and F03 docs
    separately". A mixed commit is refused before it is ever pushed, so the
    requirement cannot be lost to a staging mistake.
    """
    paths = commit_paths(sha, cwd)
    if not paths:
        raise GuardRefusal(f'commit {sha} changes nothing')
    groups = {group_of(p) for p in paths}
    bad = sorted(g for g in groups if g == 'UNAUTHORIZED')
    if bad:
        unauthorized = [p for p in paths if group_of(p) == 'UNAUTHORIZED']
        raise GuardRefusal(
            f'commit {sha} has unauthorized paths: ' + ', '.join(sorted(unauthorized)))
    if len(groups) != 1:
        raise GuardRefusal(
            f'commit {sha} MIXES publication groups {sorted(groups)}; '
            f'F02-C executable and F03 design must be separate commits')
    return groups.pop()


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
    parser.add_argument('--check-commit', action='append', default=None,
                        metavar='SHA',
                        help='refuse if this commit mixes publication groups')
    parser.add_argument('--cwd', default=None)
    args = parser.parse_args(argv)

    if args.check_wrong_spelling:
        return check_wrong_spelling()

    if args.check_commit:
        rc = 0
        for sha in args.check_commit:
            full = local_head(sha, args.cwd)
            try:
                group = assert_single_group(full, args.cwd)
            except GuardRefusal as exc:
                print(f'  REFUSED {full[:12]}  {exc}')
                rc = 1
                continue
            paths = commit_paths(full, args.cwd)
            print(f'  {full[:12]}  group={group}  {len(paths)} paths')
            for path in paths:
                print(f'    {group}: {path}')
        return rc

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
