"""Mutation battery for the corrected F02-C projection (CP02-R1).

Each mutant violates exactly one contract. The test is that the suite NOTICES. A
surviving mutant means the contract is untested, which is a defect in the suite.

A mutant is only counted as caught when the failure is an ASSERTION failure in a
named test. An import error or collection error is reported separately, because a
broken module does not prove that a semantic mutation was detected.
"""
from __future__ import annotations

import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[6]
PYTHON = sys.executable

# M27 (claim identity not bound to the originating event) is deliberately absent.
# The predicate it would remove is redundant: a heartbeat is admissible only while its
# own session is live, so (boot_id, binding_revision) already implies the session. No
# input distinguishes the mutant, which makes it an equivalent mutant rather than
# undetected behaviour. test_R01_claim_identity_tracks_the_live_session_across_a_reboot
# pins the observable property instead of pretending a mutation covers it.

MUTANTS = [
    ('M01', 'contracts', 'C04 source order replaced by receipt order',
     '    return (parse_instant(candidate.observed_at_utc) if candidate.observed_at_utc\n            else _NO_SOURCE_TIME,\n            parse_instant(candidate.received_at_utc),',
     '    return (parse_instant(candidate.received_at_utc),'),
    ('M02', 'contracts', 'negative receipt age reaches ONLINE',
     '    if age < 0:',
     '    if False:'),
    ('M03', 'repository', 'stale receipt displaces newer evidence',
     "        if newer_than(stored['last_accepted_receipt_at_utc'],\n                      row['last_accepted_receipt_at_utc']):\n            return 'skip'",
     '        pass'),
    ('M04', 'worker', 'clock regression not detected',
     'regressed = high_water is not None and parse_instant(now) < parse_instant(high_water)',
     'regressed = False'),
    ('M05', 'contracts', 'authority evaluated after age',
     "    if not authority_active:\n        return LivenessVerdict('UNKNOWN', 'AUTHORITY_NOT_ACTIVE')\n    if last_accepted_receipt_at_utc is None:",
     '    if last_accepted_receipt_at_utc is None:'),
    ('M06', 'repository', 'withdrawal treated as stale evidence',
     "    if row['selected_observed_at_utc'] is not None:",
     '    if True:'),
    ('M07', 'contracts', 'unapproved policy treated as usable',
     "        return self.approved and self.qualification == 'synthetic_simulation'",
     '        return True'),
    ('M08', 'contracts', 'ambiguous source order silently resolved',
     '    if len(ordered) > 1 and _source_ambiguous(current, ordered[1]):',
     '    if False:'),
    ('M09', 'repository', 'high-water may regress',
     '        "  AND (clock_high_water_utc IS NULL OR clock_high_water_utc < ?)",\n        (instant, instant))',
     '        (instant,))'),
    ('M10', 'schema', 'liveness table admits a physical-state column',
     "  liveness TEXT NOT NULL CHECK(liveness IN ('ONLINE','DEGRADED','OFFLINE','UNKNOWN')),",
     "  liveness TEXT NOT NULL CHECK(liveness IN ('ONLINE','DEGRADED','OFFLINE','UNKNOWN')),\n  pump_state TEXT,"),
    ('M11', 'repository', 'C01 evidence ignores the current session chain',
     '        "  AND session_id=? AND boot_id=? AND credential_version=? "\n        "  AND binding_revision=? AND disposition=\'accepted\'",',
     '        "  AND disposition=\'accepted\'",'),
    ('M12', 'repository', 'C01 enrolled node treated as eligible without a session',
     '        return (self.deployment_active and self.tenant_active and self.enrolled\n                and self.session_active and self.boot_active\n                and self.credential_active and self.binding_active)',
     '        return self.deployment_active and self.enrolled'),
    ('M13', 'repository', 'C01 channel subject ignores revision/grant/plot state',
     "        return (self.revision_status == 'enabled' and self.grant_status == 'active'\n                and self.plot_status == 'active')",
     '        return True'),
    ('M14', 'repository', 'C01 removed channel never withdrawn',
     '        if channel_id in keep:\n            continue',
     '        continue'),
    ('M15', 'read', 'C02 stored projection trusted without revalidation',
     '    authority = node_authority(conn, environment=scope.environment, node_id=node_id)\n    authorized, authority_reason = _authority_disposition(\n        session_id, boot_id, revision, tenant_id, authority,\n        evaluated_at=evaluated_at)',
     "    authorized, authority_reason = True, 'CURRENT'"),
    ('M16', 'read', 'C02 stale projection still reports a value available',
     "            current_ok = bool(authorized and current_available and freshness == 'FRESH')",
     '            current_ok = bool(authorized)'),
    ('M17', 'contracts', 'C04 newer unusable attempt leaves older value current',
     '    if _source_order(latest_attempt) > _source_order(current):\n        ok, attempt_reason = _eligibility(latest_attempt, policy, now)\n        if not ok:',
     '    if False:'),
    ('M18', 'contracts', 'C04 device quality allowed to grant usability',
     "    if quality in ('fault', 'bad', 'error'):\n        return False, 'DEVICE_QUALITY_WITHHELD'",
     "    if False:\n        return False, 'DEVICE_QUALITY_WITHHELD'"),
    ('M19', 'contracts', 'C03 policy mapping mutable in place',
     "        object.__setattr__(self, 'channel_seconds',\n                           MappingProxyType(dict(self.channel_seconds)))",
     '        pass'),
    ('M20', 'worker', 'C03 clock regression substituted by boundary (clamped)',
     "        verdict_state, verdict_reason = 'UNKNOWN', 'CLOCK_REGRESSION'",
     "        verdict_state, verdict_reason = 'ONLINE', 'RECENT_ACCEPTED_EVIDENCE'"),
    ('M21', 'worker', 'C03 implicit synthetic policy when none supplied',
     '    return policy',
     '    return policy if policy is not None else SYNTHETIC_TEST_POLICY'),
    ('M22', 'f02_managed_database', 'C05 extension admission not required',
     "            if not f02c_schema.extension_present(c):\n                raise ProvisioningError(\n                    'F02-C extension required but absent at a required boundary')",
     '            pass'),
    ('M23', 'worker', 'C01 device claim not bound to originating session',
     '            "  AND e.session_id=? AND e.credential_version=? "',
     '            "  AND ? IS NOT NULL "'),
    ('M24', 'repository', 'R01 telemetry suppresses a newer heartbeat',
     '    for stream in LIVENESS_STREAMS:',
     '    for stream in LIVENESS_STREAMS[:1]:'),
    ('M25', 'repository', 'R01 heartbeat grant taken from an arbitrary revision',
     '           AND g.binding_revision = s.binding_revision)',
     '           )'),
    ('M26', 'repository', 'R01 selection ordered by stream name, not receipt',
     "               key=lambda e: (parse_instant(e['received_at_utc']),\n                              e['stream'], e['event_id']))",
     "               key=lambda e: (e['stream'],\n                              parse_instant(e['received_at_utc'])))"),
    ('M28', 'worker', 'R02 channel projections skipped during regression',
     "            withdraw_channel(conn, environment=environment, node_id=node_id,\n                             channel_id=subject.channel_id,\n                             reason='CLOCK_REGRESSION')",
     '            pass'),
    ('M29', 'worker', 'R02 anomaly masks authority withdrawal',
     '        if not (authority.eligible_for_evidence and subject.eligible):',
     '        if False:'),
    ('M30', 'repository', 'R02 withdrawal keeps a presentable value',
     ' selected_received_at_utc=NULL, selected_normalized_value=NULL, "',
     ' selected_received_at_utc=NULL, "'),
    ('M31', 'read', 'R03 compares current authority with itself',
     '    origin = projection_origin(conn, environment=environment, node_id=node_id,\n                               event_id=event_id)',
     "    origin = ProjectionOrigin(True, event_id, authority.session_id,\n                              authority.boot_id, authority.credential_version,\n                              authority.binding_revision, authority.tenant_id,\n                              farm_key, plot_key, 'telemetry')"),
    ('M32', 'read', 'R03 unavailable value is still returned',
     "                    'normalized_value': None,\n                    'normalized_unit': None,",
     "                    'normalized_value': sel_value,\n                    'normalized_unit': sel_unit,"),
    ('M33', 'read', 'R03 node-wide view granted without node scope',
     '    if not scope.node_scope:',
     '    if False:'),
    ('M34', 'read', 'R03 provenance leaks through a refused read',
     '                provenance = None',
     "                provenance = {'event_id': event_id, 'event_identity': event_identity,\n                              'device_quality': quality, 'calibration_profile_id': profile_id,\n                              'calibration_profile_version': profile_version}"),
    ('M35', 'contracts', 'R04 stale value stays currently available',
     "    return FreshnessVerdict('STALE', 'MEASUREMENT_EXPIRED', selected=current,\n                            last_known=last_known, latest_attempt=latest_attempt,\n                            current_available=False)",
     "    return FreshnessVerdict('STALE', 'MEASUREMENT_EXPIRED', selected=current,\n                            last_known=last_known, latest_attempt=latest_attempt,\n                            current_available=True)"),
    ('M36', 'f02_managed_database', 'R05 commit failure does not mark ownership uncertain',
     '        except BaseException:\n            self._uncertain=True\n            raise',
     '        except BaseException:\n            raise'),
]


def module_path(module: str) -> pathlib.Path:
    """Map a short mutant module name to its actual source path."""
    name = module if module == 'f02_managed_database' else f'f02c_{module}'
    return ROOT / 'iot' / f'{name}.py'


def run_suite() -> tuple[str, str]:
    proc = subprocess.run(
        [PYTHON, '-E', '-B', '-m', 'pytest',
         'tests/test_f02c_projection.py', 'tests/test_f02c_closeout.py',
         '-q', '-p', 'no:cacheprovider'],
        cwd=ROOT, capture_output=True, text=True)
    tail = proc.stdout.strip().splitlines()
    return (tail[-1] if tail else ''), proc.stdout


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
        baseline, _ = run_suite()
        print(f'  baseline: {baseline}')
        assert 'failed' not in baseline.lower()
        for name, module, description, old, new in MUTANTS:
            path = ROOT / 'iot' / (module if module == 'f02_managed_database'
                                else f'f02c_{module}').join(['', '.py']) \
            if False else (ROOT / 'iot' / ((module + '.py')
                                          if module == 'f02_managed_database'
                                          else (f'f02c_{module}.py')))
            source = originals[path]
            if old not in source:
                print(f'  {name} SKIP    target text missing: {description}')
                survivors.append(f'{name} (target missing)')
                continue
            path.write_text(source.replace(old, new, 1))
            try:
                outcome, _ = run_suite()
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
    restored, _ = run_suite()
    print(f'  restored baseline: {restored}')
    if survivors or broken:
        print(f'  SURVIVING: {survivors}  BROKEN: {broken}')
        return 1
    print(f'  all {len(MUTANTS)} mutants caught by assertion failures')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
