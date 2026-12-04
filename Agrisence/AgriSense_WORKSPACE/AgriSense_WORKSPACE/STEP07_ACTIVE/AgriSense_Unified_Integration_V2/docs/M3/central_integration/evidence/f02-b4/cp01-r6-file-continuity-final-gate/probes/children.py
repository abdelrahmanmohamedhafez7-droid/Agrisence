"""Script-mode children for the post-state and continuity controls."""
import os
import sqlite3
import sys

mode = sys.argv[1]
db = os.environ['AGRISENSE_DB_PATH']

if mode == 'init':
    c = sqlite3.connect(db)
    c.execute('CREATE TABLE IF NOT EXISTS t (x INTEGER)')
    c.execute('INSERT INTO t VALUES (1)')
    c.commit()
    c.close()

if mode == 'missing':
    raise SystemExit(3)

if mode == 'invalid':
    open(os.environ['A3_POST_STATE_PATH'], 'w').write('{"not":"a post state"}')
    raise SystemExit(0)

if mode == 'childfail':
    raise SystemExit(7)
