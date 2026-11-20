"""Explicit safe rollback, only after manual approval; no automatic rollback."""
from __future__ import annotations
import argparse
from pathlib import Path
from GATE04_M09E_INSTALL import HERE,EXISTING,FILES,atomic_write,check_project,digest,load,read_manifest


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--project',required=True,type=Path)
    p.add_argument('--backup',required=True,type=Path)
    p.add_argument('--dry-run',action='store_true')
    a=p.parse_args();project=a.project.resolve();check_project(project)
    backup=a.backup.resolve()
    if backup.parent!=HERE or not backup.name.startswith('BACKUP_BEFORE_M09E_'):
        raise ValueError('BLOCKED: backup is not an M09E backup in installer directory')
    old_router=backup/'catalog_v2.py';old_manifest=backup/'SHA256SUMS.txt'
    if not old_router.is_file() or not old_manifest.is_file() or old_router.is_symlink() or old_manifest.is_symlink():
        raise ValueError('BLOCKED: backup incomplete')
    previous=load(HERE/'EXPECTED_M09D_BASELINE_SHA256.json');payload=load(HERE/'M09E_PAYLOAD_SHA256.json')
    if digest(old_router)!=previous[EXISTING] or read_manifest(old_manifest).get(EXISTING)!=previous[EXISTING]:
        raise ValueError('BLOCKED: backup router mismatch')
    manifest=project/'SHA256SUMS.txt'
    current=read_manifest(manifest)
    for rel,h in payload.items():
        f=project/rel
        if not f.is_file() or f.is_symlink() or digest(f)!=h or current.get(rel)!=h:
            raise ValueError('BLOCKED: M09E source has drifted: '+rel)
    backup_manifest=read_manifest(old_manifest)
    if set(current) != set(backup_manifest) | (set(FILES)-{EXISTING}):
        raise ValueError('BLOCKED: newer code changes detected')
    for rel,h in backup_manifest.items():
        f=project/rel
        if rel!=EXISTING and (not f.is_file() or f.is_symlink() or digest(f)!=h or current.get(rel)!=h):
            raise ValueError('BLOCKED: protected baseline drift: '+rel)
    if a.dry_run:
        print('M09E ROLLBACK DRY-RUN: PASS (project unchanged)');return 0
    atomic_write(project/EXISTING,old_router.read_bytes())
    for rel in FILES:
        if rel!=EXISTING:(project/rel).unlink()
    atomic_write(manifest,old_manifest.read_bytes())
    print('M09E ROLLBACK: PASS (returned to M09D pre-M09E)')
    return 0
if __name__=='__main__':raise SystemExit(main())
