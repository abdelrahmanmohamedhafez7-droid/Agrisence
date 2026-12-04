"""R6 F04 causal controls. Disposable Central-owned assignments only.

Every probe acts on AGRISENSE_DB_PATH, the assignment created for this run. The
REPLACEMENT controls deliberately install *valid* SQLite databases, so a refusal
can only be causal to object identity — never to a bad header or corrupt bytes.
"""
import os
import pathlib
import sqlite3


def _target() -> pathlib.Path:
    return pathlib.Path(os.environ['AGRISENSE_DB_PATH'])


def _valid_db(path, *, pages=4000, shrink=False):
    """Author a genuine, quick_check-clean SQLite database at *path*."""
    c = sqlite3.connect(str(path))
    try:
        c.execute('CREATE TABLE IF NOT EXISTS substitute (k INTEGER PRIMARY KEY, v TEXT)')
        c.executemany('INSERT OR REPLACE INTO substitute VALUES (?,?)',
                      [(i, 'x' * 40) for i in range(pages)])
        c.commit()
    finally:
        c.close()
    return path


def test_normal_initialized():
    """NORMAL_INITIALIZED_DATABASE: the workload's own initialized database."""
    p = _target()
    c = sqlite3.connect(str(p))
    try:
        c.execute('CREATE TABLE IF NOT EXISTS normal (x INTEGER)')
        c.execute('INSERT INTO normal VALUES (1)')
        c.commit()
    finally:
        c.close()
    assert p.stat().st_size > 0


def test_legitimate_write():
    """LEGITIMATE_DATABASE_WRITE: a committed transaction, same object."""
    p = _target()
    c = sqlite3.connect(str(p))
    try:
        c.execute('CREATE TABLE IF NOT EXISTS w (x INTEGER)')
        c.executemany('INSERT INTO w VALUES (?)', [(i,) for i in range(50)])
        c.commit()
    finally:
        c.close()


def test_legitimate_shrink_vacuum():
    """LEGITIMATE_PAGE_COUNT_SHRINK: VACUUM the same file in place.

    This is the control Central's F01 requires: the page count falls while the
    object identity is untouched, so a shrink must NOT be a refusal.
    """
    p = _target()
    _valid_db(p, pages=3000)
    c = sqlite3.connect(str(p))
    try:
        before = c.execute('PRAGMA page_count').fetchone()[0]
        c.execute('DELETE FROM substitute')
        c.commit()
        c.execute('VACUUM')
        after = c.execute('PRAGMA page_count').fetchone()[0]
        qc = c.execute('PRAGMA quick_check').fetchone()[0]
    finally:
        c.close()
    pathlib.Path('/tmp/r6_shrink.json').write_text(
        '{"before": %d, "after": %d, "quick_check": "%s"}' % (before, after, qc))
    assert after < before and qc == 'ok'


def test_removed():
    """ASSIGNED_DATABASE_REMOVED."""
    p = _target(); p.unlink(); assert not p.exists()


def test_replaced_valid():
    """VALID_DATABASE_REPLACEMENT: unlink, then a *valid* database at the path."""
    p = _target(); p.unlink(); _valid_db(p)


def test_recreate_smaller():
    """DELETE_RECREATE_SMALLER_DATABASE: valid, and deliberately smaller."""
    p = _target(); p.unlink(); _valid_db(p, pages=40)


def test_recreate_equal_or_larger():
    """DELETE_RECREATE_EQUAL_OR_LARGER_DATABASE: valid, and much larger."""
    p = _target(); p.unlink(); _valid_db(p, pages=9000)


def test_truncated():
    """TRUNCATED_DATABASE."""
    p = _target()
    with open(p, 'r+b') as fh:
        fh.truncate(0)
    assert p.stat().st_size == 0


def test_invalid_content():
    """INVALID_DATABASE_CONTENT: header intact, body destroyed in place."""
    p = _target(); size = p.stat().st_size
    buf = bytearray(b'\xff' * (size - 16))
    with open(p, 'r+b') as fh:
        fh.seek(16); fh.write(buf); fh.flush()
    assert p.stat().st_size == size


def _decoy(name: str):
    """A valid database authored in the run tmpdir using plain file I/O.

    Built by creating a real SQLite file in a *python-managed* temporary directory
    and then moving it, so no SQLite connection is ever opened on a path outside
    the private acceptance root. The isolation audit hook therefore is not what
    refuses; the post-state identity authority is.
    """
    import shutil
    import tempfile
    src_dir = tempfile.mkdtemp(prefix='r6-decoy-')
    src_path = pathlib.Path(src_dir) / 'decoy.sqlite3'
    c = sqlite3.connect(str(src_path))
    try:
        c.execute('CREATE TABLE d (x INTEGER)')
        c.executemany('INSERT INTO d VALUES (?)', [(i,) for i in range(500)])
        c.commit()
    finally:
        c.close()
    base = pathlib.Path(os.environ.get('TMPDIR', '/tmp')) / 'a3-tmp'
    base.mkdir(parents=True, exist_ok=True)
    decoy = base / f'r6-{name}-{os.getpid()}.sqlite3'
    shutil.move(str(src_path), str(decoy))
    shutil.rmtree(src_dir, ignore_errors=True)
    return decoy


def test_symlink():
    """SYMLINK_SUBSTITUTION: the assigned path becomes a link to another database."""
    p = _target()
    decoy = _decoy('decoy')
    p.unlink()
    p.symlink_to(decoy)
    assert p.is_symlink() and decoy.stat().st_size > 0


def test_hardlink():
    """HARDLINK_SUBSTITUTION: the assigned path becomes a second name for a foreign file."""
    p = _target()
    decoy = _decoy('hlink')
    p.unlink()
    os.link(decoy, p)
    assert p.is_file() and not p.is_symlink()
