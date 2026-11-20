"""Manual rollback for accepted M11C, with SHA checks; NEVER automatic after success."""
from __future__ import annotations
import argparse
from pathlib import Path
from GATE04_M11C_INSTALL import CHANGED,CREATED,atomic_write,digest,read_json,read_manifest,check_project

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--project',type=Path,required=True)
    ap.add_argument('--backup',type=Path,required=True);ap.add_argument('--dry-run',action='store_true')
    a=ap.parse_args();p=a.project.resolve();b=a.backup.resolve();check_project(p)
    if not b.name.startswith('BACKUP_BEFORE_M11C_') or b.parent.name!='M11C_DECISION_HISTORY':
        raise ValueError('BLOCKED: invalid M11C backup location')
    new=read_json(b.parent/'M11C_PAYLOAD_SHA256.json')
    manifest=read_manifest(p/'SHA256SUMS.txt')
    for rel,sha in new.items():
        if not (p/rel).is_file() or digest(p/rel)!=sha or manifest.get(rel)!=sha:
            raise ValueError('BLOCKED: project changed after M11C '+rel)
    for rel in CHANGED:
        if not (b/rel).is_file():raise ValueError('BLOCKED: missing backup '+rel)
    if not (b/'SHA256SUMS.txt').is_file():raise ValueError('BLOCKED: missing manifest backup')
    if a.dry_run:
        print('M11C ROLLBACK DRY-RUN: PASS');return 0
    for rel in CHANGED:atomic_write(p/rel,(b/rel).read_bytes())
    for rel in CREATED:(p/rel).unlink()
    atomic_write(p/'SHA256SUMS.txt',(b/'SHA256SUMS.txt').read_bytes())
    print('M11C ROLLBACK: PASS');return 0
if __name__=='__main__':raise SystemExit(main())
