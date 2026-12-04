"""A child that fails after initializing its database, and writes bad post-state."""
import os, sqlite3, sys
db = os.environ['AGRISENSE_DB_PATH']
c = sqlite3.connect(db)
c.execute('CREATE TABLE IF NOT EXISTS t (x INTEGER)'); c.commit(); c.close()
mode = sys.argv[1]
if mode == 'missing':
    print('child wrote no post-state')
    raise SystemExit(3)
if mode == 'invalid':
    open(os.environ['A3_POST_STATE_PATH'], 'w').write('{"not":"a post state"}')
    raise SystemExit(0)
if mode == 'childfail':
    raise SystemExit(7)
