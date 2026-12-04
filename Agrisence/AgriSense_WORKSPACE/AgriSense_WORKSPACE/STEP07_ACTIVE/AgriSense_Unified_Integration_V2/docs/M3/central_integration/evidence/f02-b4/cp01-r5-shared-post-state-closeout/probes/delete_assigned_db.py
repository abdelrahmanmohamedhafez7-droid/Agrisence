"""R5 control probe: delete the assigned database inside a pytest body.

Disposable DB only: AGRISENSE_DB_PATH is the assignment the launcher created for
this run. No historical, owner or protected database is ever touched.
"""
import json, os, pathlib, sys

def test_delete_assigned_database():
    p = pathlib.Path(os.environ['AGRISENSE_DB_PATH'])
    st = p.stat()
    info = {'ino': st.st_ino, 'size': st.st_size, 'existed': True}
    pathlib.Path(os.environ.get('R5_PROBE_RECORD', '/tmp/r5_probe.json')).write_text(
        json.dumps(info))
    p.unlink()
    sys.stderr.write('R5_PROBE deleted ino=%d size=%d\n' % (st.st_ino, st.st_size))
    assert not p.exists(), 'deletion must take effect'
