"""R5 causal controls against disposable assignments only.

Every probe operates on ``AGRISENSE_DB_PATH``, the assignment the launcher created
for *this* run. No historical, owner or protected database is ever referenced.
"""
import os
import pathlib
import sqlite3


def _target() -> pathlib.Path:
    return pathlib.Path(os.environ['AGRISENSE_DB_PATH'])


def test_c_normal_write():
    """LEGITIMATE_DATABASE_WRITE: a real transaction on the assigned database."""
    p = _target()
    c = sqlite3.connect(str(p))
    try:
        c.execute('CREATE TABLE IF NOT EXISTS r5_probe (k TEXT PRIMARY KEY, v TEXT)')
        c.execute("INSERT OR REPLACE INTO r5_probe VALUES ('w', 'written')")
        c.commit()
    finally:
        c.close()
    assert p.stat().st_size > 0


def test_c_remove():
    """ASSIGNED_DATABASE_REMOVED: unlink the assigned database."""
    p = _target()
    assert p.exists()
    p.unlink()
    assert not p.exists()


def test_c_replace():
    """ASSIGNED_DATABASE_REPLACED: unlink, then put a *different* file at the path."""
    p = _target()
    p.unlink()
    p.write_bytes(b'not a database at all, merely a substitute at the same path')
    assert p.is_file()


def test_c_delete_recreate():
    """DELETE_AND_RECREATE_AT_SAME_PATH: a fresh valid-looking empty SQLite file."""
    p = _target()
    p.unlink()
    c = sqlite3.connect(str(p))
    try:
        c.execute('CREATE TABLE placeholder (x INTEGER)')
        c.commit()
    finally:
        c.close()
    assert p.stat().st_size > 0


def test_c_truncate():
    """ASSIGNED_DATABASE_TRUNCATED: keep the file, destroy the content."""
    p = _target()
    assert p.stat().st_size > 0
    with open(p, 'r+b') as fh:
        fh.truncate(0)
    assert p.stat().st_size == 0


def test_c_invalid_content():
    """INVALID_DATABASE_CONTENT: header intact, body destroyed in place.

    Deliberately avoids both sqlite (which would repair or refuse) and a bulk
    write, so the corruption is the only effect measured.
    """
    p = _target()
    size = p.stat().st_size
    assert size > 16
    buf = bytearray(b'\xff' * (size - 16))
    with open(p, 'r+b') as fh:
        fh.seek(16)
        fh.write(buf)
        fh.flush()
    assert p.stat().st_size == size


def test_c_symlink_swap():
    """SYMLINK: replace the assigned path with a symlink to a foreign database.

    The decoy is created with plain file I/O outside the private acceptance root,
    so the isolation audit hook has nothing to intercept: the post-state identity
    check is the sole authority under test. If it were to follow the link it would
    certify a database that is not the assignment's.
    """
    p = _target()
    decoy = pathlib.Path('/tmp') / f'r5-decoy-{os.getpid()}.sqlite3'
    decoy.write_bytes(b'SQLite format 3\x00' + b'\x00' * 4096)
    p.unlink()
    p.symlink_to(decoy)
    assert p.is_symlink()


def test_c_hardlink_swap():
    """HARDLINK: replace the assigned path with a second name for a foreign file."""
    p = _target()
    decoy = pathlib.Path('/tmp') / f'r5-hlink-{os.getpid()}.sqlite3'
    decoy.write_bytes(b'SQLite format 3\x00' + b'\x00' * 4096)
    p.unlink()
    os.link(decoy, p)
    assert p.is_file() and not p.is_symlink()
