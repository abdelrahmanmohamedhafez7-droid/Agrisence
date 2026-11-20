"""Manual recovery only; restore exact P0 source after explicit approval of backup."""
from __future__ import annotations
import argparse
from pathlib import Path
from GATE04_P1A_INSTALL import (HERE,CHANGED,CREATED,check_project,
                               digest,read_json,read_manifest,safe_atomic)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--project',type=Path,required=True)
    ap.add_argument('--backup',type=Path,required=True)
    a=ap.parse_args();p=a.project.resolve();check_project(p);backup=a.backup.resolve()
    if backup.parent!=HERE or not backup.name.startswith('BACKUP_BEFORE_P1A_'):
        raise ValueError('BLOCKED: backup not under P1A kit')
    old=read_json(HERE/'P0_ACCEPTED_SOURCE_SHA256.json')
    new=read_json(HERE/'P1A_PAYLOAD_SHA256.json')
    for rel in CHANGED:
        if not (backup/rel).is_file() or digest(backup/rel)!=old[rel]:
            raise ValueError('BLOCKED: invalid backup '+rel)
    if not (backup/'SHA256SUMS.txt').is_file() or digest(backup/'SHA256SUMS.txt')!=(HERE/'P0_ACCEPTED_MANIFEST_SHA256.txt').read_text().strip():
        raise ValueError('BLOCKED: original manifest backup invalid')
    manifest=read_manifest(p/'SHA256SUMS.txt')
    for rel,sha in new.items():
        f=p/rel
        if not f.is_file() or f.is_symlink() or digest(f)!=sha or manifest.get(rel)!=sha:
            raise ValueError('BLOCKED: installed P1A content differs; no blind rollback')
    for rel in CHANGED:
        safe_atomic(p/rel,(backup/rel).read_bytes())
    for rel in CREATED:
        (p/rel).unlink()
    safe_atomic(p/'SHA256SUMS.txt',(backup/'SHA256SUMS.txt').read_bytes())
    mf=read_manifest(p/'SHA256SUMS.txt')
    for rel,sha in old.items():
        if digest(p/rel)!=sha or mf.get(rel)!=sha:
            raise ValueError('BLOCKED: restored P0 source integrity mismatch '+rel)
    print('P1A ROLLBACK TO ACCEPTED P0 SOURCE: PASS')
    return 0
if __name__=='__main__':raise SystemExit(main())
