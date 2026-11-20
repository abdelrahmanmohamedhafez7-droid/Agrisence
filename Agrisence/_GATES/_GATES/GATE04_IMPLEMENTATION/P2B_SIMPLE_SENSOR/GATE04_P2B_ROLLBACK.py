"""Manual P2B rollback, only after diagnostic review."""
from __future__ import annotations
import argparse
from pathlib import Path
from GATE04_P2B_INSTALL import HERE,CHANGED,CREATED,atomic,check_project,digest,manifest,obj

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--project',type=Path,required=True)
    p.add_argument('--backup',type=Path,required=True)
    a=p.parse_args();project=a.project.resolve();check_project(project)
    backup=a.backup.resolve()
    if backup.parent!=HERE or not backup.name.startswith('BACKUP_BEFORE_P2B_') or not backup.is_dir():
        raise ValueError('BLOCKED: backup not from kit')
    source=obj(HERE/'P1A_ACCEPTED_SOURCE_SHA256.json')
    modified=obj(HERE/'P2B_PAYLOAD_SHA256.json')
    current=manifest(project/'SHA256SUMS.txt')
    if any(current.get(rel)!=modified[rel] or digest(project/rel)!=modified[rel] for rel in modified):
        raise ValueError('BLOCKED: manual changes since P2B install; do not rollback blindly')
    previous=manifest(backup/'SHA256SUMS.txt')
    for rel in CHANGED:
        if not (backup/rel).is_file() or digest(backup/rel)!=source[rel] or previous.get(rel)!=source[rel]:
            raise ValueError('BLOCKED: backup source changed')
    for rel in CHANGED:atomic(project/rel,(backup/rel).read_bytes())
    for rel in CREATED:(project/rel).unlink()
    atomic(project/'SHA256SUMS.txt',(backup/'SHA256SUMS.txt').read_bytes())
    for rel,sha in source.items():
        if digest(project/rel)!=sha:
            raise ValueError('BLOCKED: restored project digest mismatch '+rel)
    print('GATE04 P2B ROLLBACK: PASS, P1A baseline restored')

if __name__=='__main__':main()
