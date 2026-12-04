"""Does the coherent read see WAL-only committed data, and leave the original alone?

A live writer connection holds committed frames in an UNCHECKPOINTED -wal while the
inspector runs. This is exactly the state that ``immutable=1`` misrepresents: it
would read the main file only and silently miss those committed pages.
"""
import hashlib
import json
import os
import pathlib
import sqlite3
import sys
import tempfile

sys.path.insert(0, os.path.join(os.environ['A3_BACKEND'],
                                'scripts/f02_b3_2_runtime/parallel_a3'))
import a3_db_guard as guard  # noqa: E402

d = pathlib.Path(tempfile.mkdtemp(prefix='walprobe-'))
db = d / 'live.sqlite3'
out = {'database': str(db)}

writer = sqlite3.connect(str(db))
writer.execute('PRAGMA journal_mode=WAL')
writer.execute('PRAGMA wal_autocheckpoint=0')
writer.execute('CREATE TABLE t (x INTEGER)')
writer.executemany('INSERT INTO t VALUES (?)', [(i,) for i in range(500)])
writer.commit()          # committed, but only in the WAL

out['wal_present'] = pathlib.Path(str(db) + '-wal').exists()
out['wal_size'] = pathlib.Path(str(db) + '-wal').stat().st_size
main_before = hashlib.sha256(db.read_bytes()).hexdigest()
wal_before = hashlib.sha256(pathlib.Path(str(db) + '-wal').read_bytes()).hexdigest()

# The writer is STILL OPEN: post-state would not be quiescent.
rec = guard.coherent_structural_read(db)

out['sidecar_copied_for_coherence'] = rec.get('sidecar_copied_for_coherence')
out['journal_mode'] = rec.get('journal_mode')
out['quick_check'] = rec.get('quick_check')
out['visible_rows_after_copy'] = None

# Prove the copy actually carried the WAL-only rows.
scratch = tempfile.mkdtemp(prefix='walverify-')
cp = pathlib.Path(scratch) / 'v.sqlite3'
import shutil
shutil.copy2(str(db), str(cp))
shutil.copy2(str(db) + '-wal', str(cp) + '-wal')
c = sqlite3.connect(str(cp))
out['visible_rows_after_copy'] = c.execute('SELECT count(*) FROM t').fetchone()[0]
c.close()
shutil.rmtree(scratch, ignore_errors=True)

# immutable=1 on the live path, for contrast: how many rows can it see?
imm = sqlite3.connect(f'file:{db}?mode=ro&immutable=1', uri=True)
try:
    out['visible_rows_immutable_live'] = imm.execute('SELECT count(*) FROM t').fetchone()[0]
except sqlite3.Error as exc:
    # The decisive observation: immutable=1 ignores the WAL entirely, so committed
    # data is invisible. R6 used this as its structural view.
    out['visible_rows_immutable_live'] = f'{exc.__class__.__name__}: {exc}'
finally:
    imm.close()

out['main_sha256_before'] = main_before
out['main_sha256_after'] = hashlib.sha256(db.read_bytes()).hexdigest()
out['wal_sha256_before'] = wal_before
out['wal_sha256_after'] = hashlib.sha256(pathlib.Path(str(db) + '-wal').read_bytes()).hexdigest()
out['original_unchanged'] = rec.get('original_unchanged')
out['main_bytes_identical'] = out['main_sha256_before'] == out['main_sha256_after']
out['wal_bytes_identical'] = out['wal_sha256_before'] == out['wal_sha256_after']

writer.close()
shutil.rmtree(d, ignore_errors=True)
print(json.dumps(out, indent=2))
