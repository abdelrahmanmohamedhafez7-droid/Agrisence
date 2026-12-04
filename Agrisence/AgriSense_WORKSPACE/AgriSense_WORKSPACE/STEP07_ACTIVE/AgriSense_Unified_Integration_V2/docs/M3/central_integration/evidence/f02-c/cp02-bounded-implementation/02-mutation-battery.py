"""Reproducible mutation battery for the F02-C projection suite.

Each mutant violates exactly one contract the accepted design requires. The test is
that the suite NOTICES. A surviving mutant means the contract is untested, which is
a defect in the suite rather than a pass.

Run from the repository root:
    python docs/M3/.../02-mutation-battery.py
"""
from __future__ import annotations

import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[6]
PYTHON = sys.executable

MUTANTS = [
    ('M1', 'contracts', 'current measurement ordered by receipt time',
     "parse_instant(candidate.observed_at_utc) if candidate.observed_at_utc\n"
     "            else _NO_SOURCE_TIME,",
     "parse_instant(candidate.received_at_utc),"),
    ('M2', 'contracts', 'negative age may reach ONLINE', '    if age < 0:',
     '    if False:'),
    ('M3', 'repository', 'stale receipt may overwrite newer',
     "    if newer_than(stored['last_accepted_receipt_at_utc'],\n"
     "                  row['last_accepted_receipt_at_utc']):\n"
     "        return 'skip'", "    pass"),
    ('M4', 'worker', 'clock regression not detected',
     'regressed = high_water is not None and now < high_water',
     'regressed = False'),
    ('M5', 'contracts', 'authority evaluated after age',
     "    if not authority_active:\n"
     "        return LivenessVerdict('UNKNOWN', 'AUTHORITY_NOT_ACTIVE')\n"
     "    if last_accepted_receipt_at_utc is None:",
     "    if last_accepted_receipt_at_utc is None:"),
    ('M6', 'repository', 'withdrawal treated as stale evidence',
     "    if row['selected_observed_at_utc'] is not None:", '    if True:'),
    ('M7', 'contracts', 'unapproved policy treated as usable',
     "        return self.approved and self.qualification == "
     "'synthetic_simulation'", '        return True'),
    ('M8', 'contracts', 'ambiguous source order silently resolved',
     "    if len(ordered) > 1 and _source_ambiguous(current, ordered[1]):",
     '    if False:'),
    ('M9', 'repository', 'high-water allowed to regress in SQL guard',
     '        "  AND (clock_high_water_utc IS NULL OR clock_high_water_utc < ?)",\n'
     '        (instant, instant))', '        (instant,))'),
    ('M10', 'schema', 'liveness table admits a physical-state column',
     "  liveness TEXT NOT NULL CHECK(liveness IN "
     "('ONLINE','DEGRADED','OFFLINE','UNKNOWN')),",
     "  liveness TEXT NOT NULL CHECK(liveness IN "
     "('ONLINE','DEGRADED','OFFLINE','UNKNOWN')),\n  pump_state TEXT,"),
]


def run_suite() -> str:
    proc = subprocess.run(
        [PYTHON, '-E', '-B', '-m', 'pytest', 'tests/test_f02c_projection.py',
         '-q', '-p', 'no:cacheprovider'],
        cwd=ROOT, capture_output=True, text=True)
    return proc.stdout.strip().splitlines()[-1]


def main() -> int:
    originals = {}
    for module in {m[1] for m in MUTANTS}:
        path = ROOT / 'iot' / f'f02c_{module}.py'
        originals[path] = path.read_text()

    survivors = []
    try:
        print(f'  baseline: {run_suite()}')
        for name, module, description, old, new in MUTANTS:
            path = ROOT / 'iot' / f'f02c_{module}.py'
            source = originals[path]
            if old not in source:
                print(f'  {name} SKIP  target text not found: {description}')
                survivors.append(f'{name} (target missing)')
                continue
            path.write_text(source.replace(old, new, 1))
            try:
                outcome = run_suite()
            finally:
                path.write_text(source)
            caught = 'failed' in outcome
            print(f'  {name} {"CAUGHT " if caught else "SURVIVED"}  '
                  f'{description}  [{outcome}]')
            if not caught:
                survivors.append(name)
    finally:
        for path, source in originals.items():
            path.write_text(source)
    print(f'  restored baseline: {run_suite()}')
    if survivors:
        print(f'  SURVIVING MUTANTS: {survivors}')
        return 1
    print(f'  all {len(MUTANTS)} mutants caught')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
