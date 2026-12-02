"""Strict root validation for this sandbox's disposable A7 experiments.

This only validates the root directory itself; it does not prove namespace,
process, toolchain, or publication safety. No chmod, mkdir, deletion or
resolution of a caller-supplied alias happens before validation.
"""
from __future__ import annotations

import os
from pathlib import Path
import re
import stat
import sys


class UnsafeRoot(ValueError):
    pass


def validate_root(raw: str, kind: str) -> Path:
    if kind not in ("run", "toolchain"):
        raise UnsafeRoot("unknown root kind")
    prefix = r"a7cp01-run\.[A-Za-z0-9_-]+" if kind == "run" else r"a7cp01(?:[-.][A-Za-z0-9_-]+)+"
    if not re.fullmatch(r"/tmp/" + prefix, raw):
        raise UnsafeRoot("root must be a literal assigned direct child of /tmp")
    path = Path(raw)
    try:
        info = path.lstat()
    except OSError as exc:
        raise UnsafeRoot(f"root is unavailable: {exc}") from exc
    if not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode):
        raise UnsafeRoot("root must be a real directory, not a symlink")
    if path.resolve(strict=True) != path:
        raise UnsafeRoot("root resolves through an alias")
    if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise UnsafeRoot("root must be owned by the executor and mode 0700")
    if kind == "run" and any(path.iterdir()):
        raise UnsafeRoot("run root must be empty; existing data is never overwritten")
    return path


def main() -> int:
    if len(sys.argv) != 3:
        print("usage: private_root.py run|toolchain /tmp/a7cp01-...", file=sys.stderr)
        return 64
    try:
        validate_root(sys.argv[2], sys.argv[1])
    except (UnsafeRoot, OSError) as exc:
        print(f"unsafe private root: {exc}", file=sys.stderr)
        return 65
    print("private root validated (root-level checks only)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
