"""Explicit rollback of M09D only. Do not run automatically after a failed test."""
from __future__ import annotations
import argparse
from pathlib import Path
from GATE04_M09D_INSTALL import FILES,EXISTING,load,digest,read_manifest,atomic_write,check_project

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--project',type=Path,required=True);ap.add_argument('--backup',type=Path,required=True)
    a=ap.parse_args();p=a.project.resolve();check_project(p);b=a.backup.resolve()
    if not b.is_dir() or not b.name.startswith('BACKUP_BEFORE_M09D_') or b.parent!=Path(__file__).resolve().parent:
        raise SystemExit('BLOCKED: backup path must be from M09D installation')
    old=b/'catalog_v2.py';manifest=b/'SHA256SUMS.txt'
    if not old.is_file() or not manifest.is_file():raise SystemExit('BLOCKED: incomplete backup')
    patch=load(Path(__file__).resolve().parent/'M09D_PAYLOAD_SHA256.json')
    current=read_manifest(p/'SHA256SUMS.txt')
    for rel in FILES:
        if not (p/rel).is_file() or digest(p/rel)!=patch[rel] or current.get(rel)!=patch[rel]:
            raise SystemExit('BLOCKED: drift after M09D; cannot rollback: '+rel)
    if (p/EXISTING).is_symlink() or (p/'SHA256SUMS.txt').is_symlink():raise SystemExit('BLOCKED: symlink')
    atomic_write(p/EXISTING,old.read_bytes())
    for rel in FILES:
        if rel!=EXISTING:(p/rel).unlink()
    atomic_write(p/'SHA256SUMS.txt',manifest.read_bytes())
    print('M09D ROLLBACK: PASS (only M09D files restored)')
    return 0

if __name__=='__main__':raise SystemExit(main())
