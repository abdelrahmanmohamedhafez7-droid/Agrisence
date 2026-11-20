"""Restore M09A only; M08/HF01 remain untouched. Manual use only."""
from __future__ import annotations
import argparse
from pathlib import Path
from GATE04_M09A_INSTALL import HERE,FILES,digest,read_manifest,load,atomic_write,PAYLOAD,BASELINE

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--project',type=Path,required=True)
    ap.add_argument('--backup',type=Path,required=True)
    ap.add_argument('--dry-run',action='store_true')
    a=ap.parse_args();p=a.project.resolve();b=a.backup.resolve()
    if p.name!='AgriSense_Unified_Integration_V2' or p.parent.name!='STEP07_ACTIVE':
        raise SystemExit('BLOCKED: wrong project')
    if not b.is_dir() or not b.name.startswith('BACKUP_BEFORE_M09A_') or b.parent!=HERE:
        raise SystemExit('BLOCKED: wrong backup location')
    old=load(HERE/BASELINE);new=load(HERE/PAYLOAD)
    cur=read_manifest(p/'SHA256SUMS.txt')
    for rel,h in new.items():
        if cur.get(rel)!=h or not (p/rel).is_file() or digest(p/rel)!=h:
            raise SystemExit('BLOCKED: M09A state has changed: '+rel)
    backup_manifest=read_manifest(b/'SHA256SUMS.txt')
    if digest(b/'app.py')!=old['api/app.py'] or backup_manifest.get('api/app.py')!=old['api/app.py']:
        raise SystemExit('BLOCKED: backup app source mismatch')
    for rel,h in old.items():
        if backup_manifest.get(rel)!=h:raise SystemExit('BLOCKED: backup manifest prior code mismatch')
    if a.dry_run:
        print('M09A ROLLBACK DRY-RUN: PASS (no changes)');return 0
    atomic_write(p/'api/app.py',(b/'app.py').read_bytes())
    for rel in FILES:
        if rel!='api/app.py':(p/rel).unlink()
    atomic_write(p/'SHA256SUMS.txt',(b/'SHA256SUMS.txt').read_bytes())
    print('M09A ROLLBACK: PASS — M08/HF01 preserved')
    return 0
if __name__=='__main__':raise SystemExit(main())
