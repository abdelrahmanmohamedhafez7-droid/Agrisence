"""Verify all shipped kit files before running a diagnostic."""
from pathlib import Path
import hashlib
import sys

HERE=Path(__file__).resolve().parent

def main():
    manifest=HERE/'KIT_SHA256SUMS.txt'
    if not manifest.is_file():raise RuntimeError('kit manifest missing')
    expected={}
    for line in manifest.read_text(encoding='utf-8').splitlines():
        if not line.strip():continue
        sha,rel=line.split(maxsplit=1)
        rel=rel.lstrip('*').strip()
        if rel in expected or '/' in rel or '\\' in rel or '..' in rel or len(sha)!=64:
            raise RuntimeError('kit inventory invalid')
        expected[rel]=sha
    if len(expected)<6:raise RuntimeError('kit inventory incomplete')
    for rel,sha in expected.items():
        f=HERE/rel
        if not f.is_file() or f.is_symlink() or hashlib.sha256(f.read_bytes()).hexdigest()!=sha:
            raise RuntimeError('kit SHA mismatch: '+rel)
    print(f'M11D KIT SHA: PASS ({len(expected)} files)')
    return 0
if __name__=='__main__':
    try:raise SystemExit(main())
    except Exception as exc:
        print('M11D KIT SHA: FAIL ('+str(exc)+')',file=sys.stderr)
        raise SystemExit(1)
