"""Explicit M10D-only rollback (never auto-invoked; no DB changes)."""
from __future__ import annotations
import argparse
from pathlib import Path
from GATE04_M10D_INSTALL import (HERE,CHANGED,CREATED,check_project,read_json,
                                   digest,manifest_read,atomic_write)


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--project',type=Path,required=True)
    p.add_argument('--backup',type=Path,required=True)
    a=p.parse_args();root=a.project.resolve();check_project(root)
    backup=a.backup.resolve()
    if (backup.parent!=HERE or not backup.name.startswith('BACKUP_BEFORE_M10D_')
            or not backup.is_dir() or backup.is_symlink()):
        raise ValueError('BLOCKED: unexpected M10D backup location')
    original=read_json(HERE/'EXPECTED_M10C_ACCEPTED_SHA256.json')
    new=read_json(HERE/'M10D_PAYLOAD_SHA256.json')
    if any(digest(root/rel)!=sha for rel,sha in new.items()):
        raise ValueError('BLOCKED: installed M10D source has changed')
    manifest_path=root/'SHA256SUMS.txt';m=manifest_read(manifest_path)
    if any(m.get(rel)!=sha for rel,sha in new.items()):
        raise ValueError('BLOCKED: M10D checksum manifest drift')
    if not ((backup/'app.py').is_file() and (backup/'SHA256SUMS.txt').is_file()
            and digest(backup/'app.py')==original[CHANGED]):
        raise ValueError('BLOCKED: unsafe or modified M10D backup')
    previous=manifest_read(backup/'SHA256SUMS.txt')
    if any(previous.get(rel)!=sha for rel,sha in original.items()):
        raise ValueError('BLOCKED: M10D backup manifest does not match prior baseline')
    atomic_write(root/CHANGED,(backup/'app.py').read_bytes())
    for rel in CREATED:(root/rel).unlink()
    atomic_write(manifest_path,(backup/'SHA256SUMS.txt').read_bytes())
    if digest(root/CHANGED)!=original[CHANGED]:
        raise ValueError('M10D rollback postcheck failed')
    print('M10D EXPLICIT ROLLBACK: PASS')
    return 0

if __name__=='__main__':raise SystemExit(main())
