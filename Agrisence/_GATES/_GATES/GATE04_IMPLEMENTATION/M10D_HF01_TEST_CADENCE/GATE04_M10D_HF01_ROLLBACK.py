"""Only on explicit instruction. Restore a verified HF01 test + manifest backup."""
from __future__ import annotations
import argparse
from pathlib import Path
from GATE04_M10D_HF01_INSTALL import (HERE, CHANGED, check_project, read_json,
                                       read_manifest, digest, atomic_write)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--project', type=Path, required=True)
    ap.add_argument('--backup', type=Path, required=True)
    a = ap.parse_args()
    project = a.project.resolve()
    backup = a.backup.resolve()
    check_project(project)
    if (backup.parent != HERE or not backup.name.startswith('BACKUP_BEFORE_M10D_HF01_')
            or not backup.is_dir() or backup.is_symlink()):
        raise ValueError('BLOCKED: unknown M10D HF01 backup')
    old = read_json(HERE / 'EXPECTED_M10D_BASELINE_SHA256.json')
    new = read_json(HERE / 'M10D_HF01_PAYLOAD_SHA256.json')
    mf = project / 'SHA256SUMS.txt'
    current = read_manifest(mf)
    if digest(project / CHANGED) != new[CHANGED] or current.get(CHANGED) != new[CHANGED]:
        raise ValueError('BLOCKED: HF01 test was modified since installation')
    saved_test = backup / Path(CHANGED).name
    saved_mf = backup / 'SHA256SUMS.txt'
    if (not saved_test.is_file() or not saved_mf.is_file()
            or digest(saved_test) != old[CHANGED]):
        raise ValueError('BLOCKED: M10D original backup damaged')
    previous = read_manifest(saved_mf)
    if any(previous.get(rel) != sha for rel, sha in old.items()):
        raise ValueError('BLOCKED: M10D original manifest backup mismatched')
    for rel, sha in old.items():
        if rel != CHANGED and (digest(project / rel) != sha or current.get(rel) != sha):
            raise ValueError('BLOCKED: unrelated source drift')
    atomic_write(project / CHANGED, saved_test.read_bytes())
    atomic_write(mf, saved_mf.read_bytes())
    if digest(project / CHANGED) != old[CHANGED]:
        raise ValueError('BLOCKED: rollback postcheck failed')
    print('M10D HF01 EXPLICIT ROLLBACK: PASS')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
