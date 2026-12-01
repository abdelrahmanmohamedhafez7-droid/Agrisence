"""Lane-local causal-control probe for the R2-B database-safety guard.

Runs the fail-closed pre-import gate; on any failed prerequisite it exits
with status 3 and a JSON verdict WITHOUT importing the application.  Only
after the gate passes does it import ``api.app`` and run the in-process
app/store/PRAGMA verification.  Test-only argv seams (``--backend-root``,
``--control-file``, ``--preimport-app``) let the lane's sandboxed negative
controls exercise protected-root, default-DB, diagnostic-file and
premature-import cases without touching real protected state.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path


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
    from tests_disease.parallel_s4 import db_guard
    if preimport_app:
        # Deliberate violation used only by the premature-import control:
        # import the application BEFORE the gate, which must then reject.
        import api.app  # noqa: F401,PLC0415
    report = db_guard.preimport_gate(backend_root=backend, control_file=control)
    report = db_guard.verify_after_import(report)
    print(json.dumps(report, sort_keys=True, default=str, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    # SystemExit(3) from db_guard._failure propagates unchanged; the JSON
    # rejection verdict has already been printed at that point.
    sys.exit(main(sys.argv))
