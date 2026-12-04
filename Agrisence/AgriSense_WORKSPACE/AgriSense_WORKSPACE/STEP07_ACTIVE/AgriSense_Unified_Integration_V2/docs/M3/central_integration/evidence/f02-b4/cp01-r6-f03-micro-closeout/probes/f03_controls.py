"""R7 F03 controls: final certification must not create, import, or repair."""
import os
import pathlib
import sqlite3


def _target() -> pathlib.Path:
    return pathlib.Path(os.environ['AGRISENSE_DB_PATH'])


def test_normal_attestation():
    """NORMAL_APPLICATION_ATTESTATION: an initialized DB, normal workload."""
    p = _target()
    c = sqlite3.connect(str(p))
    try:
        c.execute('CREATE TABLE IF NOT EXISTS n (x INTEGER)')
        c.execute('INSERT INTO n VALUES (1)')
        c.commit()
    finally:
        c.close()


def test_legitimate_write():
    """LEGITIMATE_DATABASE_WRITE."""
    p = _target()
    c = sqlite3.connect(str(p))
    try:
        c.execute('CREATE TABLE IF NOT EXISTS w (x INTEGER)')
        c.executemany('INSERT INTO w VALUES (?)', [(i,) for i in range(40)])
        c.commit()
    finally:
        c.close()


def test_delete():
    """FINAL_ATTESTATION_LEAVES_MISSING_DATABASE_ABSENT: delete, then prove absence
    survives the entire final certification."""
    p = _target()
    p.unlink()
    assert not p.exists()


def test_wal_present():
    """COHERENT_WAL_OR_JOURNAL_DISPOSITION: leave a real WAL with committed frames."""
    p = _target()
    c = sqlite3.connect(str(p))
    try:
        c.execute('PRAGMA journal_mode=WAL')
        c.execute('CREATE TABLE IF NOT EXISTS wal_t (x INTEGER)')
        c.executemany('INSERT INTO wal_t VALUES (?)', [(i,) for i in range(30)])
        c.commit()
        p.with_name('wal-marker.txt')  # keep the connection scope explicit
    finally:
        c.close()
    # A -wal file generally survives the close; record what actually exists.
    side = {s: pathlib.Path(str(p) + s).exists() for s in ('-wal', '-shm', '-journal')}
    pathlib.Path('/tmp/r7_wal.json').write_text(str(side))


def test_replace_valid():
    """VALID_REPLACEMENT_REFUSAL_RETAINED: identity still refuses a valid substitute."""
    p = _target()
    import tempfile, shutil
    d = tempfile.mkdtemp()
    src = pathlib.Path(d) / 'sub.sqlite3'
    c = sqlite3.connect(str(src))
    try:
        c.execute('CREATE TABLE s (x INTEGER)')
        c.executemany('INSERT INTO s VALUES (?)', [(i,) for i in range(600)])
        c.commit()
    finally:
        c.close()
    p.unlink()
    shutil.move(str(src), str(p))
    shutil.rmtree(d, ignore_errors=True)
