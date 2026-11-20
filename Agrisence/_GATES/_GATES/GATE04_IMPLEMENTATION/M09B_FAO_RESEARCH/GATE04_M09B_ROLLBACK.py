"""Explicit opt-in rollback; refuses if post-M09B changes are detected."""
from __future__ import annotations
import argparse,shutil
from pathlib import Path
from GATE04_M09B_INSTALL import digest,read_manifest,atomic_write,load,HERE,FILES

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--project',required=True,type=Path);ap.add_argument('--backup',required=True,type=Path);ap.add_argument('--dry-run',action='store_true')
    a=ap.parse_args();p=a.project.resolve();b=a.backup.resolve()
    if p.name!='AgriSense_Unified_Integration_V2' or p.parent.name!='STEP07_ACTIVE':raise ValueError('BLOCKED: Step07 project only')
    if b.parent!=HERE or not b.name.startswith('BACKUP_BEFORE_M09B_'):raise ValueError('BLOCKED: not an M09B installer backup')
    if not (b/'catalog_v2.py').is_file() or not (b/'SHA256SUMS.txt').is_file():raise ValueError('BLOCKED: backup incomplete')
    old=load(HERE/'EXPECTED_M09A_BASELINE_SHA256.json')
    if digest(b/'catalog_v2.py')!=old['api/catalog_v2.py'] or read_manifest(b/'SHA256SUMS.txt').get('api/catalog_v2.py')!=old['api/catalog_v2.py']:
        raise ValueError('BLOCKED: backup is not M09A expected version')
    payload=load(HERE/'M09B_PAYLOAD_SHA256.json');current=read_manifest(p/'SHA256SUMS.txt')
    for rel,h in payload.items():
        f=p/rel
        if f.is_symlink() or not f.is_file() or digest(f)!=h or current.get(rel)!=h:raise ValueError('BLOCKED: M09B source changed; cannot rollback safely: '+rel)
    if a.dry_run:print('M09B ROLLBACK DRY-RUN: PASS (no changes)');return 0
    atomic_write(p/'api/catalog_v2.py',(b/'catalog_v2.py').read_bytes())
    for rel in FILES:
        if rel!='api/catalog_v2.py':(p/rel).unlink()
    atomic_write(p/'SHA256SUMS.txt',(b/'SHA256SUMS.txt').read_bytes())
    print('M09B ROLLBACK: COMPLETE; M09A state restored');return 0
if __name__=='__main__':raise SystemExit(main())
