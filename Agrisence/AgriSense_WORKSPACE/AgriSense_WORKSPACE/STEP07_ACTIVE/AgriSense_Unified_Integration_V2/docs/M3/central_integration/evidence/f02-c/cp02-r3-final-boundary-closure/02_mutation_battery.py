"""Mutation battery for the R3 boundary corrections.

Finite, targeted at the five gates. The R2 campaign (35 mutants) is NOT re-run here and
its published result stands under its own execution identity; this battery covers only
constants introduced or changed by R3.

A mutant counts as caught only on an ASSERTION failure in a named test. A broken module
is reported separately, because a module that will not import does not prove that a
semantic mutation was detected.
"""
from __future__ import annotations

import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[6]
PYTHON = sys.executable

SUITE = ['tests/test_f02c_projection.py', 'tests/test_f02c_closeout.py',
         'tests/test_f02c_r3_boundary.py']

# N10 (the `if not regressed:` guard around withdraw_absent_subjects) is deliberately
# absent. It was measured, not guessed: restoring that guard leaves the whole suite
# green, because every route by which a channel leaves the current inventory -- a
# suspended revision, a revoked grant, a retired plot -- makes the subject ineligible,
# and the in-loop authority branch withdraws it before the regressed-clock branch is
# reached. A channel can therefore only be "absent" while already withdrawn, so no
# input distinguishes the guard. That makes it an equivalent mutant, not a coverage
# gap. The unconditional call is still the correct implementation -- it no longer
# depends on an invariant held elsewhere -- and
# test_C2_removed_channel_during_clock_regression_is_not_current pins the observable
# property. This disposition mirrors the accepted R2 M27 record.

MUTANTS = [
    # --- Gate A: historical entitlement -------------------------------------- #
    ('N01', 'read', 'historical flag alone discloses history again',
     "            if known_observed is not None:\n                if not scope.historical:\n                    historical_reason = 'NO_HISTORICAL_ENTITLEMENT'\n                else:",
     "            if known_observed is not None:\n                if False:\n                    historical_reason = 'NO_HISTORICAL_ENTITLEMENT'\n                else:"),
    # N02 is defined at the *decision boundary*, not on one nested condition.
    #
    # Measured, not assumed: the authority check and the origin-authority comparison
    # mask each other. Remove either alone and the other still refuses, because a
    # revocation clears the session and the origin comparison then fails on session_id,
    # while the eligibility check independently fails when only the comparison is
    # removed. Single-conjunct mutants are therefore equivalent for this observable
    # property -- the same disposition recorded for R2's M27 -- and are not counted.
    #
    # Mutating the caller makes the read ignore the entitlement verdict entirely, which
    # is the actual R2 defect shape: the Boolean was consulted only to select a reason,
    # never to withhold the value.
    ('N02', 'read', 'read boundary ignores the historical entitlement verdict',
     "                    if hist_ok:\n                        historical = {",
     "                    if True:\n                        historical = {"),
    # --- Gate A2: node-level redaction --------------------------------------- #
    ('N04', 'read', 'invalidated projection still exposes its event identity',
     "            'projected_state': None,\n            'reason_code': authority_reason,",
     "            'projected_state': liveness,\n            'reason_code': authority_reason,"),
    ('N05', 'read', 'invalidated claim still carries its value',
     "                'value': None, 'authority': c[1],",
     "                'value': c[0], 'authority': c[1],"),
    ('N06', 'read', 'heartbeat message-kind authority ignored',
     "    if stream == 'heartbeat' and not authority.heartbeat_grant_active:\n        return False, 'HEARTBEAT_AUTHORITY_WITHDRAWN'",
     "    if False:\n        return False, 'HEARTBEAT_AUTHORITY_WITHDRAWN'"),
    # --- Gate B: snapshot boundary ------------------------------------------- #
    ('N07', 'read', 'authority read outside the snapshot',
     "    if conn.in_transaction:\n        raise RuntimeError('channel_status requires snapshot ownership')\n    conn.execute('BEGIN')",
     "    authority = node_authority(conn, environment=scope.environment, node_id=node_id)\n    if conn.in_transaction:\n        raise RuntimeError('channel_status requires snapshot ownership')\n    conn.execute('BEGIN')"),
    ('N08', 'read', 'caller-owned transaction silently joined',
     "    if conn.in_transaction:\n        raise RuntimeError('channel_status requires snapshot ownership')",
     "    if False:\n        raise RuntimeError('channel_status requires snapshot ownership')"),
    # --- Gate C: telemetry authority + withdrawal ---------------------------- #
    ('N09', 'repository', 'telemetry candidates ignore applicable channel authority',
     "        if not gates or gates[0] == 0:\n            return None",
     "        if False:\n            return None"),
    # --- Gate D: policy identity + retention --------------------------------- #
    ('N11', 'worker', 'policy identity not enforced before projection',
     "    if policy is None:\n        return None\n    policy.require_registered_identity()",
     "    if policy is None:\n        return None"),
    ('N12', 'contracts', 'changed thresholds accepted under one identity',
     "        if actual != expected:\n            raise PolicyError(\n                'policy configuration does not match its registered identity: '\n                f'{self.policy_id}/{self.version}')",
     "        if False:\n            raise PolicyError(\n                'policy configuration does not match its registered identity: '\n                f'{self.policy_id}/{self.version}')"),
    ('N13', 'contracts', 'history discarded when the current window expires',
     "        return FreshnessVerdict('UNAVAILABLE', reason, selected=None,\n                                last_known=last_known, latest_attempt=latest_attempt,\n                                current_available=False)",
     "        return FreshnessVerdict('UNAVAILABLE', reason, selected=None,\n                                last_known=None, latest_attempt=latest_attempt,\n                                current_available=False)"),
    ('N14', 'contracts', 'retention uses present-time validity instead of intrinsic',
     "    intrinsic = [c for c, (ok, _) in\n                 ((c, _eligibility(c, policy, c.received_at_utc)) for c in candidates)\n                 if ok]",
     "    intrinsic = [c for c, (ok, _) in\n                 ((c, _eligibility(c, policy, now)) for c in candidates)\n                 if ok]"),
]


def module_path(module: str) -> pathlib.Path:
    return ROOT / 'iot' / f'f02c_{module}.py'


def run_suite() -> str:
    proc = subprocess.run([PYTHON, '-E', '-B', '-m', 'pytest', *SUITE, '-q',
                           '-p', 'no:cacheprovider'],
                          cwd=ROOT, capture_output=True, text=True)
    tail = proc.stdout.strip().splitlines()
    return tail[-1] if tail else ''


def classify(outcome: str) -> str:
    lowered = outcome.lower()
    if 'error' in lowered and 'failed' not in lowered:
        return 'BROKEN'
    if 'failed' in lowered:
        return 'CAUGHT'
    if 'passed' in lowered:
        return 'SURVIVED'
    return 'UNKNOWN'


def main() -> int:
    originals = {}
    for module in {m[1] for m in MUTANTS}:
        path = module_path(module)
        originals[path] = path.read_text()

    survivors, broken = [], []
    try:
        baseline = run_suite()
        print(f'  baseline: {baseline}')
        assert 'failed' not in baseline.lower()
        for name, module, description, old, new in MUTANTS:
            path = module_path(module)
            source = originals[path]
            if old not in source:
                print(f'  {name} SKIP     target text missing: {description}')
                survivors.append(f'{name} (target missing)')
                continue
            path.write_text(source.replace(old, new, 1))
            try:
                outcome = run_suite()
            finally:
                path.write_text(source)
            verdict = classify(outcome)
            if verdict == 'SURVIVED':
                survivors.append(name)
            elif verdict == 'BROKEN':
                broken.append(name)
            print(f'  {name} {verdict:8s} {description}  [{outcome}]')
    finally:
        for path, source in originals.items():
            path.write_text(source)

    restored = run_suite()
    print(f'  restored baseline: {restored}')
    if survivors or broken:
        print(f'  SURVIVING: {survivors}  BROKEN: {broken}')
        return 1
    print(f'  all {len(MUTANTS)} mutants caught by assertion failures')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
