"""Explicit, hash-guarded rollback of M08 ONLY. No device/database action."""
from __future__ import annotations
import argparse
from pathlib import Path
from hashlib import sha256
import json
from GATE04_M08_INSTALL import check_project, read_hashlist, atomic_write, CHANGED, CREATED

HERE = Path(__file__).resolve().parent


def digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--project', type=Path, required=True)
    ap.add_argument('--backup', type=Path, required=True)
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()
    project = args.project.expanduser().resolve()
    check_project(project)
    backup = args.backup.expanduser().resolve()
    if backup.parent != HERE.resolve() or not backup.name.startswith('BACKUP_BEFORE_M08_'):
        raise SystemExit('BLOCKED: backup must be one M08 backup in this kit directory')
    old = json.loads((HERE / 'PREVIOUS_M07_SHA256.json').read_text('utf-8'))
    new = json.loads((HERE / 'PAYLOAD_SHA256.json').read_text('utf-8'))
    existing = read_hashlist(project / 'SHA256SUMS.txt')
    past = read_hashlist(backup / 'SHA256SUMS.txt')
    for rel in CHANGED:
        saved = backup / rel
        now = project / rel
        if (not saved.is_file() or digest(saved) != old[rel] or past.get(rel) != old[rel]
                or not now.is_file() or digest(now) != new[rel] or existing.get(rel) != new[rel]):
            raise SystemExit('BLOCKED: M08 changed-file or backup drift: ' + rel)
    for rel in CREATED:
        now = project / rel
        if not now.is_file() or digest(now) != new[rel] or existing.get(rel) != new[rel]:
            raise SystemExit('BLOCKED: M08 new file changed since installation: ' + rel)
    for rel in old:
        if rel not in CHANGED:
            now = project / rel
            if not now.is_file() or digest(now) != old[rel] or existing.get(rel) != old[rel]:
                raise SystemExit('BLOCKED: preserved M07 file drift: ' + rel)
    if args.dry_run:
        print('M08 ROLLBACK PRECHECK: PASS (project untouched)')
        return 0
    # All identities validated BEFORE any destructive filesystem change.
    for rel in CHANGED:
        atomic_write(project / rel, (backup / rel).read_bytes())
    for rel in CREATED:
        (project / rel).unlink()
    atomic_write(project / 'SHA256SUMS.txt', (backup / 'SHA256SUMS.txt').read_bytes())
    for rel in old:
        if digest(project / rel) != old[rel]:
            raise RuntimeError('M08 rollback integrity mismatch for ' + rel)
    print('M08 ROLLBACK: PASS — all four patch files restored/removed, manifest restored')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
