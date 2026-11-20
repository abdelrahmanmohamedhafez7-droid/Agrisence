"""Explicit rollback only, never automatic after accepted install."""
from __future__ import annotations
import argparse
from pathlib import Path
from GATE04_M10E_INSTALL import HERE,CHANGED,CREATED,check_project,digest,read_manifest,read_json,atomic_write

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--project',type=Path,required=True)
    ap.add_argument('--backup',type=Path,required=True)
    a=ap.parse_args();p=a.project.resolve();check_project(p)
    b=a.backup.resolve()
    if b.parent!=HERE or not b.name.startswith('BACKUP_BEFORE_M10E_') or not b.is_dir():
        raise ValueError('BLOCKED: invalid M10E backup path')
    manifest=p/'SHA256SUMS.txt'
    current=read_manifest(manifest)
    expected=read_json(HERE/'M10E_PAYLOAD_SHA256.json')
    for rel,sha in expected.items():
        if not (p/rel).is_file() or digest(p/rel)!=sha or current.get(rel)!=sha:
            raise ValueError('BLOCKED: current M10E source changed; no rollback')
    before=read_manifest(b/'SHA256SUMS.txt')
    old_app=b/'app.py'
    if before.get(CHANGED)!=digest(old_app):
        raise ValueError('BLOCKED: backup app mismatch')
    for rel in CREATED:
        if rel in before:raise ValueError('BLOCKED: backup already contained created file')
    atomic_write(p/CHANGED,old_app.read_bytes())
    for rel in CREATED:(p/rel).unlink()
    atomic_write(manifest,(b/'SHA256SUMS.txt').read_bytes())
    print('M10E SOURCE ROLLBACK: PASS; separate audit DB untouched',flush=True)
    return 0
if __name__=='__main__':raise SystemExit(main())
