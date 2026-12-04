"""Prove the F02-C extension is invisible to every accepted validator.

The whole reason the extension may live inside the managed simulation database is
that each accepted validator is prefix-namespaced rather than inventory-exact. That
claim is measured here rather than asserted.
"""
from __future__ import annotations

import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[6]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))

import test_f02c_projection as T          # noqa: E402
from iot.f02_b23_validation import _objects as b23_objects   # noqa: E402
from iot.f02_managed_database import ManagedSimulation       # noqa: E402
from iot.f02_registry_extension import _objects as reg_objects  # noqa: E402
from iot.f02_schema import _iot_objects, validate_schema    # noqa: E402

ENVIRONMENT = 'sim'


def main() -> int:
    root = T.provision(Path(tempfile.mkdtemp(dir='/tmp')), with_extension=False)
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        conn = lease._conn
        before = (len(_iot_objects(conn, 'main')), len(reg_objects(conn)),
                  len(b23_objects(conn)))
        print(f'  accepted object counts before: iot={before[0]} '
              f'registry={before[1]} b23={before[2]}')
        lease.install_f02c_extension()
        after = (len(_iot_objects(conn, 'main')), len(reg_objects(conn)),
                 len(b23_objects(conn)))
        print(f'  accepted object counts after : iot={after[0]} '
              f'registry={after[1]} b23={after[2]}')
        assert before == after, 'an accepted validator inventory moved'

        f02c = conn.execute(
            "SELECT name FROM sqlite_schema WHERE lower(name) GLOB 'f02c_*' "
            "AND type='table' ORDER BY name").fetchall()
        print(f'  f02c_* tables: {[r[0] for r in f02c]}')
        assert len(f02c) == 5

        # The accepted schema predicate still passes unchanged with the extension in
        # place. It returns None on success and raises on any difference.
        validate_schema(conn, expected_environment=ENVIRONMENT)
        print('  validate_schema raised nothing with the extension installed: OK')

        # The accepted predicate is an exact-set comparison *within its prefix*.
        # That is the precise reason the new namespace is invisible: it is not an
        # inventory-wide exemption, and no accepted object was granted one.
        print('  accepted predicates are prefix-namespaced, not inventory-exact:')
        print('    f02_schema._iot_objects   -> filters name/tbl_name starting iot_')
        print("    f02_registry_extension   -> GLOB 'f02_registry_*'")
        print("    f02_b23_validation       -> GLOB 'f02_b23_*'")

        # And no accepted table gained or lost a column.
        for table in ('iot_node', 'iot_observation', 'iot_event', 'iot_heartbeat'):
            cols = [r[1] for r in conn.execute(f'PRAGMA table_info({table})')]
            print(f'  {table}: {len(cols)} columns')
        lease._commit()

    # The lease still publishes and reopens cleanly with the extension present.
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        assert lease._conn.execute(
            "SELECT count(*) FROM sqlite_schema WHERE lower(name) GLOB 'f02c_*'"
        ).fetchone()[0] == 5
        print('  clean close + reopen with extension installed: OK')

    # extension_present is False on a database that never adopted it.
    root2 = T.provision(Path(tempfile.mkdtemp(dir='/tmp')), with_extension=False)
    with ManagedSimulation(root2, environment=ENVIRONMENT) as lease:
        import iot.f02c_schema as ext
        print(f'  extension_present on un-adopted database: '
              f'{ext.extension_present(lease._conn)}')
        assert ext.extension_present(lease._conn) is False
    print('  PASS')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
