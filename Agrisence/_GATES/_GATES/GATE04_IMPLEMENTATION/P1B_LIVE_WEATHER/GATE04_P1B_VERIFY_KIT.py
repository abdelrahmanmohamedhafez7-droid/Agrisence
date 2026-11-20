"""Kit integrity verifier. Never writes project files."""
from __future__ import annotations
import hashlib
from pathlib import Path
HERE = Path(__file__).resolve().parent

def main():
    entries={}
    for line in (HERE/'KIT_SHA256SUMS.txt').read_text(encoding='utf-8').splitlines():
        if not line.strip():continue
        sha, rel=line.strip().split(None,1)
        if rel.startswith('/') or '..' in Path(rel).parts or rel in entries:
            raise RuntimeError('Invalid kit SHA manifest')
        entries[rel]=sha
    for rel, expected in entries.items():
        path=HERE/rel
        if not path.is_file() or path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest()!=expected:
            raise RuntimeError('Kit file SHA mismatch: '+rel)
    print(f'P1B KIT SHA: PASS ({len(entries)} files)')
if __name__=='__main__':main()
