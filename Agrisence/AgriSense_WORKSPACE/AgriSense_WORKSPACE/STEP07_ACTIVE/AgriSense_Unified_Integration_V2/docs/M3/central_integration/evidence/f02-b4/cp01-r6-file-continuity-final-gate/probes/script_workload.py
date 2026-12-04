"""A script-mode workload that legitimately initializes its assigned database.

This is the authorized non-pytest application path: the child owns the database,
creates its schema and commits, so the launcher's synthesised post-state has a
genuinely initialized target to certify.
"""
import os
import sqlite3

db = os.environ['AGRISENSE_DB_PATH']
c = sqlite3.connect(db)
try:
    c.execute('CREATE TABLE IF NOT EXISTS workload_state (k TEXT PRIMARY KEY, v TEXT)')
    c.execute("INSERT OR REPLACE INTO workload_state VALUES ('phase', 'initialized')")
    c.commit()
finally:
    c.close()
print('script workload initialized', db, os.path.getsize(db), 'bytes')
