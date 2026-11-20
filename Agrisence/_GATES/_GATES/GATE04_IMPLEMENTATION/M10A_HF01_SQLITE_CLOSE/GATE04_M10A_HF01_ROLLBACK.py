"""Explicit, hash-guarded rollback of only the two HF01 files and SHA256SUMS."""
from __future__ import annotations
import argparse
from pathlib import Path
from GATE04_M10A_HF01_INSTALL import read_json, read_manifest, digest, atomic, CHANGED

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--project',required=True,type=Path)
    parser.add_argument('--backup',required=True,type=Path)
    parser.add_argument('--dry-run',action='store_true')
    a=parser.parse_args()
    p=a.project.resolve();backup=a.backup.resolve();kit=Path(__file__).resolve().parent
    if p.name!='AgriSense_Unified_Integration_V2' or p.parent.name!='STEP07_ACTIVE':
        raise ValueError('BLOCKED: wrong project')
    if backup.parent!=kit or not backup.name.startswith('BACKUP_BEFORE_M10A_HF01_'):
        raise ValueError('BLOCKED: wrong backup')
    now=read_json(kit/'HF01_PAYLOAD_SHA256.json')
    original=read_json(kit/'EXPECTED_M10A_PAYLOAD_SHA256.json')
    m=read_manifest(p/'SHA256SUMS.txt')
    for rel,sha in now.items():
        f=p/rel
        if not f.is_file() or digest(f)!=sha or m.get(rel)!=sha:
            raise ValueError('BLOCKED: HF01 currently modified: '+rel)
        old=backup/Path(rel).name
        if not old.is_file() or digest(old)!=original[rel]:
            raise ValueError('BLOCKED: backup differs: '+rel)
    saved=backup/'SHA256SUMS.txt'
    if not saved.is_file() or any(read_manifest(saved).get(rel)!=original[rel] for rel in CHANGED):
        raise ValueError('BLOCKED: backup manifest invalid')
    if a.dry_run:
        print('M10A HF01 ROLLBACK DRY-RUN: PASS (no change)')
        return 0
    for rel in CHANGED:
        atomic(p/rel,(backup/Path(rel).name).read_bytes())
    atomic(p/'SHA256SUMS.txt',saved.read_bytes())
    print('M10A HF01 EXPLICIT ROLLBACK: PASS')
    return 0
if __name__=='__main__': raise SystemExit(main())
