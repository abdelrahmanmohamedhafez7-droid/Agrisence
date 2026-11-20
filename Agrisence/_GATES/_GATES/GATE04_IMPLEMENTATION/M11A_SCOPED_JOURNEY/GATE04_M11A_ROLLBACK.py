"""Manual rollback of a successful M11A install. Not run by Windows runner."""
from __future__ import annotations
import argparse
from pathlib import Path
from GATE04_M11A_INSTALL import CHANGED,CREATED,atomic_write,digest,read_json,read_manifest,check_project

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--project',type=Path,required=True)
    ap.add_argument('--backup',type=Path,required=True);ap.add_argument('--dry-run',action='store_true')
    args=ap.parse_args();p=args.project.resolve();b=args.backup.resolve();check_project(p)
    if not b.name.startswith('BACKUP_BEFORE_M11A_') or b.parent.name!='M11A_SCOPED_JOURNEY':
        raise ValueError('BLOCKED: backup outside M11A kit')
    new=read_json(b.parent/'M11A_PAYLOAD_SHA256.json')
    manifest=read_manifest(p/'SHA256SUMS.txt')
    for rel,sha in new.items():
        if not (p/rel).is_file() or digest(p/rel)!=sha or manifest.get(rel)!=sha:
            raise ValueError('BLOCKED: project changed after M11A, manual review required '+rel)
    if not (b/'app.py').is_file() or not (b/'SHA256SUMS.txt').is_file():
        raise ValueError('BLOCKED: backup incomplete')
    if args.dry_run:
        print('M11A ROLLBACK DRY-RUN: PASS');return 0
    atomic_write(p/CHANGED,(b/'app.py').read_bytes())
    for rel in CREATED:(p/rel).unlink()
    atomic_write(p/'SHA256SUMS.txt',(b/'SHA256SUMS.txt').read_bytes())
    print('M11A ROLLBACK: PASS');return 0
if __name__=='__main__':raise SystemExit(main())
