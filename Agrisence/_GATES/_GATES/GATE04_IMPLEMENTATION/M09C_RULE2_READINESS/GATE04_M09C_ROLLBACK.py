"""Explicit, guarded M09C-only rollback; never run automatically."""
from __future__ import annotations
import argparse
from pathlib import Path
from GATE04_M09C_INSTALL import HERE,EXISTING,FILES,atomic_write,digest,read_manifest,load,check_project

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--project',type=Path,required=True)
    p.add_argument('--backup',type=Path,required=True)
    p.add_argument('--dry-run',action='store_true')
    a=p.parse_args();project=a.project.resolve();check_project(project)
    backup=a.backup.resolve()
    if backup.parent!=HERE or not backup.name.startswith('BACKUP_BEFORE_M09C_') or not backup.is_dir() or backup.is_symlink():
        raise ValueError('BLOCKED: backup must be original local M09C installer backup')
    old=load(HERE/'EXPECTED_M09B_BASELINE_SHA256.json')
    cur=load(HERE/'M09C_PAYLOAD_SHA256.json')
    files=(backup/'catalog_v2.py', backup/'SHA256SUMS.txt')
    if not all(f.is_file() and not f.is_symlink() for f in files):
        raise ValueError('BLOCKED: backup incomplete')
    old_manifest=read_manifest(files[1])
    if digest(files[0])!=old[EXISTING] or any(old_manifest.get(rel)!=h for rel,h in old.items()):
        raise ValueError('BLOCKED: backup does not match M09B baseline')
    current=read_manifest(project/'SHA256SUMS.txt')
    for rel,h in {**old,**cur}.items():
        expected=cur.get(rel, h)
        file=project/rel
        if not file.is_file() or file.is_symlink() or digest(file)!=expected or current.get(rel)!=expected:
            raise ValueError('BLOCKED: active project changed since M09C: '+rel)
    if a.dry_run:
        print('M09C ROLLBACK DRY-RUN: PASS (no changes)');return 0
    atomic_write(project/EXISTING,files[0].read_bytes())
    for rel in FILES:
        if rel!=EXISTING:(project/rel).unlink()
    atomic_write(project/'SHA256SUMS.txt',files[1].read_bytes())
    print('M09C ROLLBACK: PASS (M09B files restored)');return 0

if __name__=='__main__':raise SystemExit(main())
