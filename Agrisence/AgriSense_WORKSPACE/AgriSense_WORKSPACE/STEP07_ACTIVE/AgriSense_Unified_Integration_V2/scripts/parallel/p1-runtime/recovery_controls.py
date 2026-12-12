"""Disposable recovery discriminators; the real interrupted zlib stage is separate."""
import json
from pathlib import Path
import tempfile

from recover_runtime import Blocked, check_zlib, private, require_storage, run, seed, sha, verified, assert_freeze


def main():
    with tempfile.TemporaryDirectory(prefix='p1-recovery-controls-') as t:
        p=Path(t); src=p/'cache'; src.mkdir(mode=0o700); dest=p/'target'; dest.mkdir(mode=0o700)
        f=src/'fixture'; f.write_bytes(b'verified bytes'); digest=sha(f)
        (src/'escape').symlink_to('/dev/null'); (dest/'stage.success').touch()
        lock={'archives':[dict(cache_relative='fixture',expected_sha256=digest,actual_bytes=f.stat().st_size)]}
        lib=dest/'lib'; lib.mkdir(); (lib/'libz.so.1.3.1').touch(); (lib/'libz.so.1').symlink_to('/dev/null')
        cases={
            'input_sha256':(lambda: verified(src,'fixture','0'*64),'identity mismatch'),
            'missing_input':(lambda: verified(src,'absent',digest),'missing required'),
            'unsafe_prefix':(lambda: private(src,p),'unsafe private prefix'),
            'symlink_escape':(lambda: verified(src,'escape',digest),'unexpected symlink'),
            'invalid_success_marker':(lambda: seed(src,dest,lock),'stage markers'),
            'component_identity':(lambda: verified(src,'fixture',digest,999),'identity mismatch'),
            'freeze_mismatch':(lambda: assert_freeze(b'other==1\n',{'freeze':'expected==1\n'}),'freeze mismatch'),
            'native_linkage':(lambda: check_zlib(dest),'incompatible native linkage'),
            'insufficient_storage':(lambda: require_storage(dest,10**30),'insufficient storage'),
            'failed_command':(lambda: run('/usr/bin/false'),'exited 1'),
        }
        results={}
        for name,(fn,match) in cases.items():
            try:
                fn()
            except Blocked as exc:
                results[name]={'pass':match in str(exc),'observed':str(exc)}
            else:
                results[name]={'pass':False,'observed':'unexpected success'}
    print(json.dumps(results,indent=2))
    return 0 if all(r['pass'] for r in results.values()) else 1


if __name__=='__main__':
    raise SystemExit(main())
