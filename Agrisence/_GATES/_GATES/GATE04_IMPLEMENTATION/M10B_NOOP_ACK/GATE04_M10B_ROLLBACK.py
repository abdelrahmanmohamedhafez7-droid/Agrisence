"""Explicit rollback of M10B only; never invoked by Windows runner."""
from __future__ import annotations
import argparse
from pathlib import Path
from GATE04_M10B_INSTALL import read_json,read_manifest,digest,atomic,expected_prior,CHANGED,CREATED,HERE,check_project

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--project',type=Path,required=True)
    ap.add_argument('--backup',type=Path,required=True);ap.add_argument('--dry-run',action='store_true')
    a=ap.parse_args();p=a.project.resolve();check_project(p)
    backup=a.backup.resolve()
    if backup.parent!=HERE or not backup.name.startswith('BACKUP_BEFORE_M10B_'):
        raise ValueError('BLOCKED: unsafe backup location')
    old=expected_prior();new=read_json(HERE/'M10B_PAYLOAD_SHA256.json')
    manifest=read_manifest(p/'SHA256SUMS.txt')
    if (not (backup/'SHA256SUMS.txt').is_file() or
        read_manifest(backup/'SHA256SUMS.txt').get(CHANGED)!=old[CHANGED] or
        not (backup/'app.py').is_file() or digest(backup/'app.py')!=old[CHANGED]):
        raise ValueError('BLOCKED: backup not genuine')
    for rel,sha in new.items():
        f=p/rel
        if not f.is_file() or f.is_symlink() or digest(f)!=sha or manifest.get(rel)!=sha:
            raise ValueError('BLOCKED: M10B target changed '+rel)
    if a.dry_run:
        print('M10B ROLLBACK DRY-RUN: PASS (read-only)');return 0
    atomic(p/CHANGED,(backup/'app.py').read_bytes())
    for rel in CREATED:(p/rel).unlink()
    atomic(p/'SHA256SUMS.txt',(backup/'SHA256SUMS.txt').read_bytes())
    print('M10B EXPLICIT ROLLBACK: PASS');return 0

if __name__=='__main__':raise SystemExit(main())
