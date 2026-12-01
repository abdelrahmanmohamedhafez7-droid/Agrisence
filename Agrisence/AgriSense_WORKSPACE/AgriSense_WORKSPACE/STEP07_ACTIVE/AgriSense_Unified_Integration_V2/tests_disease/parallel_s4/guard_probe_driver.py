"""Lane-local causal-control probe for the R3 database-safety guard.

Runs an INDEPENDENT pre-gate import tripwire (meta_path finder) plus the
fail-closed pre-import gate.  On any failed prerequisite it exits with
status 3 and a JSON verdict WITHOUT importing the application; the tripwire
file independently records any application-root import attempt that occurred
before the gate passed, so negative controls do not rely on the guard's
self-reported field alone.  Only after the gate passes does it import
``api.app`` and run the in-process app/store/PRAGMA verification.

Test-only argv seams (``--backend-root``, ``--control-file``,
``--preimport-app``) exercise protected-root, default-DB, diagnostic-file
and premature-import cases without touching real protected state.  The
process-directory assignment always arrives via ``AGRISENCE_LANE_PROCESS_DIR``
(the trusted wrapper is the production allocator; tests allocate equivalent
private directories under the same assignment root).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

APP_ROOTS = ('api', 'agrisense', 'services', 'component_registry')


class _Tripwire:
    def __init__(self) -> None:
        self.gate_ok = False
        self.hits: list[str] = []

    def install(self) -> None:
        tw = self

        class _Finder:
            def find_spec(self, fullname, path=None, target=None):  # noqa: ANN001
                if not tw.gate_ok and fullname.split('.')[0] in APP_ROOTS:
                    tw.hits.append(fullname)
                return None

        sys.meta_path.insert(0, _Finder())


def main(argv: list[str]) -> int:
    backend: Path | None = None
    control: Path | None = None
    preimport_app = False
    args = list(argv[1:])
    while args:
        arg = args.pop(0)
        if arg == '--backend-root':
            backend = Path(args.pop(0))
        elif arg == '--control-file':
            control = Path(args.pop(0))
        elif arg == '--preimport-app':
            preimport_app = True
        else:
            print(f'unknown argument: {arg}', file=sys.stderr)
            return 2

    trip = _Tripwire()
    trip.install()

    def _emit_tripwire() -> None:
        print('TRIPWIRE_JSON=' + json.dumps(
            {'hits': sorted(set(trip.hits)), 'gate_ok': trip.gate_ok,
             'independent': 'YES'}, sort_keys=True), flush=True)

    try:
        from tests_disease.parallel_s4 import db_guard
        if preimport_app:
            # Deliberate boundary violation used only by the premature-import
            # control: import the application BEFORE the gate, which must then
            # DETECT (not prevent) the already-occurred import.
            import api.app  # noqa: F401,PLC0415
        report = db_guard.preimport_gate(backend_root=backend, control_file=control)
        if trip.hits:
            db_guard._failure(
                'PRE_GATE_IMPORT_DETECTED',
                {**report, 'PRE_GATE_IMPORT_MODULES': sorted(set(trip.hits)),
                 'TRIPWIRE_INDEPENDENT': 'YES'})
        trip.gate_ok = True
        report['PRE_GATE_IMPORT_TRIPWIRE'] = 'CLEAN'
        report['TRIPWIRE_INDEPENDENT'] = 'YES'
        report = db_guard.verify_after_import(report)
        print(json.dumps(report, sort_keys=True, default=str, ensure_ascii=False))
        _emit_tripwire()
        return 0
    except SystemExit:
        _emit_tripwire()
        raise


if __name__ == '__main__':
    # SystemExit(3) from db_guard._failure propagates unchanged; the JSON
    # rejection verdict has already been printed at that point.
    sys.exit(main(sys.argv))
