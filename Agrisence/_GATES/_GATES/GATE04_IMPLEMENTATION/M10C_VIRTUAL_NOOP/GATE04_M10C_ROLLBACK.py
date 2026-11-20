"""Explicit M10C rollback with pinned SHA + signed-looking local backup checks; never automatic."""
from __future__ import annotations
import argparse
from pathlib import Path
from GATE04_M10C_INSTALL import (CHANGED,CREATED,HERE,atomic,check_project,
                                   read_json,read_manifest,digest)

def main():
    p=argparse.ArgumentParser();p.add_argument('--project',required=True,type=Path)
    p.add_argument('--backup',required=True,type=Path);p.add_argument('--dry-run',action='store_true')
    a=p.parse_args();project=a.project.resolve();check_project(project)
    backup=a.backup.resolve();prior=read_json(HERE/'EXPECTED_M10B_ACCEPTED_SHA256.json')
    new=read_json(HERE/'M10C_PAYLOAD_SHA256.json')
    if backup.parent!=HERE or not backup.name.startswith('BACKUP_BEFORE_M10C_'):
        raise ValueError('BLOCKED: unsafe backup folder')
    if (not (backup/'app.py').is_file() or digest(backup/'app.py')!=prior[CHANGED]
            or not (backup/'SHA256SUMS.txt').is_file()
            or read_manifest(backup/'SHA256SUMS.txt').get(CHANGED)!=prior[CHANGED]):
        raise ValueError('BLOCKED: backup SHA mismatch')
    manifest=read_manifest(project/'SHA256SUMS.txt')
    for rel,sha in new.items():
        f=project/rel
        if not f.is_file() or f.is_symlink() or digest(f)!=sha or manifest.get(rel)!=sha:
            raise ValueError('BLOCKED: current project does not match M10C '+rel)
    for rel,sha in prior.items():
        if rel!=CHANGED and (digest(project/rel)!=sha or manifest.get(rel)!=sha):
            raise ValueError('BLOCKED: protected project drift '+rel)
    if a.dry_run:
        print('M10C ROLLBACK DRY-RUN: PASS (read-only)');return 0
    atomic(project/CHANGED,(backup/'app.py').read_bytes())
    for rel in CREATED:(project/rel).unlink()
    atomic(project/'SHA256SUMS.txt',(backup/'SHA256SUMS.txt').read_bytes())
    print('M10C EXPLICIT ROLLBACK: PASS');return 0

if __name__=='__main__':raise SystemExit(main())
