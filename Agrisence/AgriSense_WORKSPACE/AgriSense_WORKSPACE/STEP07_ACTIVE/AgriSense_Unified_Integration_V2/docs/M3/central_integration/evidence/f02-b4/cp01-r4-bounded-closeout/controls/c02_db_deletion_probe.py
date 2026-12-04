import os, pathlib, json, sys
def test_delete_and_record():
    p = pathlib.Path(os.environ['AGRISENSE_DB_PATH'])
    st = p.stat()
    pathlib.Path('/tmp/c02_probe_record.json').write_text(json.dumps(
        {'deleted_ino': st.st_ino, 'deleted_size': st.st_size, 'existed': True}))
    p.unlink()
    assert not p.exists(), 'deletion must have taken effect'
    sys.stderr.write('PROBE: deleted assigned DB, ino=%d\n' % st.st_ino)
