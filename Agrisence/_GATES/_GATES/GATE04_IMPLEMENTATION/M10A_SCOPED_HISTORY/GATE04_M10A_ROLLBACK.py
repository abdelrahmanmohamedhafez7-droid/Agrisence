"""Explicit guarded M10A rollback; never touches the optional history database."""
from __future__ import annotations
import argparse
from pathlib import Path
from GATE04_M10A_INSTALL import (HERE,CHANGED,CREATED,check_project,load,digest,
                                 manifest_read,atomic_write)

def main()->int:
    ap=argparse.ArgumentParser()
    ap.add_argument('--project',required=True,type=Path)
    ap.add_argument('--backup',required=True,type=Path)
    ap.add_argument('--dry-run',action='store_true')
    args=ap.parse_args();project=args.project.resolve();check_project(project)
    backup=args.backup.resolve()
    if backup.parent!=HERE or not backup.name.startswith('BACKUP_BEFORE_M10A_'):
        raise ValueError('BLOCKED: backup is not original M10A installation backup')
    base=load(HERE/'EXPECTED_M09E_BASELINE_SHA256.json')
    patch=load(HERE/'M10A_PAYLOAD_SHA256.json')
    manifest=project/'SHA256SUMS.txt'
    current=manifest_read(manifest)
    for rel,sha in patch.items():
        if not (project/rel).is_file() or digest(project/rel)!=sha or current.get(rel)!=sha:
            raise ValueError('BLOCKED: installed M10A file drift '+rel)
    for rel,sha in base.items():
        if rel!=CHANGED and (not(project/rel).is_file() or digest(project/rel)!=sha or current.get(rel)!=sha):
            raise ValueError('BLOCKED: protected M09E file changed '+rel)
    prior=manifest_read(backup/'SHA256SUMS.txt')
    if digest(backup/'app.py')!=base[CHANGED] or prior.get(CHANGED)!=base[CHANGED]:
        raise ValueError('BLOCKED: backup app invalid')
    for rel in CREATED:
        if rel in prior:raise ValueError('BLOCKED: backup contains M10A newly-created file')
    if args.dry_run:
        print('M10A ROLLBACK DRY-RUN: PASS; no changes made',flush=True)
        return 0
    atomic_write(project/CHANGED,(backup/'app.py').read_bytes())
    for rel in CREATED:(project/rel).unlink()
    atomic_write(manifest,(backup/'SHA256SUMS.txt').read_bytes())
    if digest(project/CHANGED)!=base[CHANGED]:raise ValueError('Rollback app postcheck failed')
    print('M10A ROLLBACK: PASS (optional gate-folder history DB not touched)',flush=True)
    return 0

if __name__=='__main__':raise SystemExit(main())
