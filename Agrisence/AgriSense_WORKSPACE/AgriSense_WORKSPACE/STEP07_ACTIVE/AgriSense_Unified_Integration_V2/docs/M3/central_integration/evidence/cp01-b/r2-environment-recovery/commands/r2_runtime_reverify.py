#!/usr/bin/env python3
"""Fail-closed reverification of the frozen measured R2 runtime identity."""
import hashlib,json,os,stat,sys
from pathlib import Path
manifest=Path(sys.argv[1]); out=Path(sys.argv[2]) if len(sys.argv)>2 else None
d=json.loads(manifest.read_text()); A3=Path(d['a3_root']); R=Path(d['runtime_root'])
assert d['attempt_id']=='CENTRAL-INTEGRATION-CP01-B-R2-ATTEMPT-001'
assert A3.resolve()==A3 and not A3.is_symlink() and R==A3/'runtime' and not R.is_symlink()
assert Path(d['resolved_interpreter'])==R/'python312/bin/python3.12'
assert Path(d['interpreter']).resolve()==Path(d['resolved_interpreter'])
actual={}
for rel,expected in d['hashes'].items():
 p=A3/rel; assert p.exists() and p.stat().st_uid==os.getuid(),rel; actual[rel]=hashlib.sha256(p.read_bytes()).hexdigest(); assert actual[rel]==expected,(rel,actual[rel],expected)
assert actual['runtime/venv/bin/python']==actual['runtime/python312/bin/python3.12']==d['actual_interpreter_sha256']
assert actual['runtime/deps/lib64/libcrypto.so.3']==d['actual_libcrypto_sha256']
pth=R/'venv/lib/python3.12/site-packages/distutils-precedence.pth'; assert hashlib.sha256(pth.read_bytes()).hexdigest()=='2638ce9e2500e572a5e0de7faed6661eb569d1b696fcba07b0dd223da5f5d224'
result={'R2_RUNTIME_REVERIFY':'PASS','attempt_id':d['attempt_id'],'manifest_sha256':hashlib.sha256(manifest.read_bytes()).hexdigest(),'interpreter_sha256':d['actual_interpreter_sha256'],'libcrypto_sha256':d['actual_libcrypto_sha256'],'native_hash_count':len(actual),'pth_sha256':hashlib.sha256(pth.read_bytes()).hexdigest()}
if out: out.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
print(json.dumps(result,sort_keys=True))
