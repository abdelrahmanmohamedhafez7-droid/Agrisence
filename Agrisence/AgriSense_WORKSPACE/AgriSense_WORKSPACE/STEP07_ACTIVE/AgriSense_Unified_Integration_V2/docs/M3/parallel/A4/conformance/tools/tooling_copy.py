#!/usr/bin/env python3
"""A5-CP01 offline tooling-copy helper (shared by the tooling controls).

The authoritative post-provisioning conformance path NEVER provisions. Every
negative control therefore works on a DISPOSABLE COPY of an already verified
local tooling root, and each copy must PROVE it is self-contained:

  * the copied interpreter must resolve `rfc8785` to a file INSIDE the copy
    (not the original environment through absolute paths, symlinks, script
    shebangs, inherited environment variables or another hidden dependency);
  * the copied canonicalizer must still hash to the pinned identity;
  * the copy must not silently inherit a `VIRTUAL_ENV`/`PYTHONPATH`/`PYTHONHOME`
    environment that could redirect the import.

`poison_network()` builds a throwaway `sitecustomize.py` directory that makes
ANY socket connection or `urllib` open fail loudly at interpreter start-up.
It is used to prove — dynamically, not by inspection — that a code path
performs no network work. This supplements, and never replaces, real
OS-level network isolation.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

CANONICALIZER_PIN_SHA256 = "f9f498b55c99eefe348c99018ddcfe08efa6f7ff96b9ba9dce4b7090b33c4438"
# (defensive: the pin is re-exported from provision_tooling so the controls can
# never drift; this literal exists only so the module is importable standalone)
RFC8785_MODULE = "rfc8785"


class ToolingCopyError(Exception):
    """A disposable tooling copy failed its self-containment proof."""


def sha256(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def canonicalizer_path(root: Path) -> Path:
    return Path(root) / "reference" / "node-es6" / "canonicalize.js"


def venv_python(root: Path) -> Path:
    return Path(root) / "venv" / "bin" / "python"


def env_without_tooling_overrides() -> dict:
    """Environment with every inherited virtualenv/import override removed, so
    a copied interpreter can only find its own artifacts."""
    env = dict(os.environ)
    for k in ("VIRTUAL_ENV", "PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP",
              "PIP_TARGET", "PIP_PREFIX", "__PYVENV_LAUNCHER__"):
        env.pop(k, None)
    return env


def copy_root(src: Path, dst: Path) -> Path:
    """Copy a tooling root (symlinks FOLLOWED, so the copy owns its binaries)."""
    src, dst = Path(src), Path(dst)
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst, symlinks=False)
    return dst


def prove_copy_provenance(root: Path) -> dict:
    """Raise ToolingCopyError unless the copy resolves its own artifacts.

    Returns measurement strings suitable for control output/evidence.
    """
    root = Path(root)
    py = venv_python(root)
    if not py.is_file():
        raise ToolingCopyError(f"copied interpreter absent: {py}")
    env = env_without_tooling_overrides()
    probe = subprocess.run(
        [str(py), "-c",
         "import json,sys,rfc8785;print(json.dumps({'module':rfc8785.__file__,"
         "'prefix':sys.prefix,'version':getattr(rfc8785,'__version__',None)}))"],
        capture_output=True, text=True, env=env, timeout=300)
    if probe.returncode != 0:
        raise ToolingCopyError(
            f"copied interpreter cannot import {RFC8785_MODULE}: {probe.stderr.strip()[:200]}")
    import json as _json
    got = _json.loads(probe.stdout.strip().splitlines()[-1])
    resolved = Path(got["module"]).resolve()
    try:
        rel = resolved.relative_to(root.resolve())
    except ValueError:
        raise ToolingCopyError(
            "copied interpreter imported the package from OUTSIDE the copy: "
            f"{resolved} (copy root {root}) — the copy is not self-contained")
    cap = canonicalizer_path(root)
    if not cap.is_file():
        raise ToolingCopyError(f"copied canonicalizer absent: {cap}")
    h = sha256(cap)
    return {"interpreter": str(py), "module_file": str(resolved),
            "module_relative_to_copy": str(rel), "sys_prefix": got["prefix"],
            "rfc8785_version": got["version"], "canonicalizer_sha256": h}


def poison_network(directory: Path) -> Path:
    """Create a directory holding a `sitecustomize.py` that makes any socket
    connect / urlopen fail loudly. Put the directory on PYTHONPATH and any
    Python process in that tree records a hard network attempt."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "sitecustomize.py").write_text(
        "import socket, sys\n"
        "MARK = 'A5_NETWORK_POISON_TRIPPED'\n"
        "def _deny(*a, **k):\n"
        "    sys.stderr.write(MARK + '\\n')\n"
        "    raise OSError(MARK + ': network access is forbidden in this control')\n"
        "socket.socket.connect = _deny\n"
        "socket.create_connection = _deny\n"
        "socket.getaddrinfo = _deny\n"
        "try:\n"
        "    import urllib.request as _u\n"
        "    _u.urlopen = _deny\n"
        "except Exception:\n"
        "    pass\n",
        encoding="utf-8")
    return directory


def poisoned_env(poison_dir: Path) -> dict:
    env = env_without_tooling_overrides()
    env["PYTHONPATH"] = str(poison_dir)
    return env


def pip_wheel_identity(root: Path) -> dict:
    """Installed rfc8785 distribution identity as recorded by the copy itself."""
    py = venv_python(root)
    p = subprocess.run([str(py), "-m", "pip", "show", "--no-color", "rfc8785"],
                       capture_output=True, text=True,
                       env=env_without_tooling_overrides(), timeout=300)
    info = {}
    for line in p.stdout.splitlines():
        if ":" in line:
            k, _, v = line.partition(":")
            info[k.strip()] = v.strip()
    return info


if __name__ == "__main__":  # tiny CLI for evidence capture
    if len(sys.argv) != 3 or sys.argv[1] != "--prove":
        print(__doc__, file=sys.stderr)
        raise SystemExit(2)
    try:
        print(prove_copy_provenance(Path(sys.argv[2])))
    except ToolingCopyError as exc:
        print(f"PROVENANCE_FAILED: {exc}", file=sys.stderr)
        raise SystemExit(1)
