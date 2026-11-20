"""Rollback hotfix only, to original installed M08, with hashes and dry-run."""
from __future__ import annotations
import argparse
from pathlib import Path
from GATE04_M08_HF01_INSTALL import (FILES, HERE, atomic_write, digest, hashes,
                                     read_manifest)

def main() -> int:
    ap=argparse.ArgumentParser()
    ap.add_argument('--project', type=Path, required=True)
    ap.add_argument('--backup', type=Path, required=True)
    ap.add_argument('--dry-run', action='store_true')
    args=ap.parse_args()
    project=args.project.expanduser().resolve()
    backup=args.backup.expanduser().resolve()
    if project.name!='AgriSense_Unified_Integration_V2' or project.parent.name!='STEP07_ACTIVE':
        raise SystemExit('BLOCKED: invalid Step07 target')
    if backup.parent!=HERE.resolve() or not backup.name.startswith('BACKUP_BEFORE_M08_HF01_'):
        raise SystemExit('BLOCKED: invalid hotfix backup path')
    before=hashes('EXPECTED_INSTALLED_M08_SHA256.json')
    after=hashes('HOTFIX_PAYLOAD_SHA256.json')
    manifest=project/'SHA256SUMS.txt'
    current=read_manifest(manifest)
    saved=read_manifest(backup/'SHA256SUMS.txt')
    for rel in FILES:
        if (digest(project/rel)!=after[rel] or current.get(rel)!=after[rel]
                or digest(backup/rel)!=before[rel] or saved.get(rel)!=before[rel]):
            raise SystemExit('BLOCKED: backup or patched file drift: '+rel)
    if args.dry_run:
        print('M08 HF01 ROLLBACK DRY-RUN: PASS; no files touched')
        return 0
    for rel in FILES:
        atomic_write(project/rel,(backup/rel).read_bytes())
    atomic_write(manifest,(backup/'SHA256SUMS.txt').read_bytes())
    print('M08 HF01 ROLLBACK: PASS; original M08 restored')
    return 0
if __name__ == '__main__':
    raise SystemExit(main())
