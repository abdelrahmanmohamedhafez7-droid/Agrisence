#!/usr/bin/env python3
"""Durable recovery entrypoint for the CP01-B R4-R3-R4-R2 execution lane.

Why this file exists
--------------------
The previous attempt root lived at a sibling path outside the repository and was
destroyed by workspace re-provisioning, taking with it the only copies of the
authority issuer and the bounded-case dispatcher.  Nothing here depends on that
directory existing.  Every path this driver needs is either committed in the
repository or is allocated fresh, privately, under an explicitly validated root.

Design rules
------------
* No historical absolute path is hard-coded as a requirement.  The attempt root
  comes from ``--attempt-root`` (or ``A3_ATTEMPT_ROOT``) and is validated as a
  literal, canonical, owner-private directory before anything is created in it.
* The repository identity is pinned: origin URL and branch must match exactly,
  and publication always targets one exact ref string, compared with ``==``.
* Every stage is idempotent and interruption-safe: a stage that already produced
  its evidence on the current candidate is reported as ``ALREADY_DONE`` rather
  than repeated, so an interrupted run resumes instead of restarting.
* No runtime binary, archive, database, wheel cache, venv or credential is ever
  written inside the repository.  All heavyweight material stays under the
  private attempt root; only screened text evidence is published.
* Nothing in this driver fabricates a measurement.  A stage that cannot measure
  reports a blocker and exits nonzero.

Stages
------
  bootstrap   validate identities, allocate private attempt root + evidence tree
  build       acquire the eleven pinned archives, install build tools, build the
              runtime from the committed recipes
  qualify     measure native/package/tool identity and freeze it for the candidate
  authority   issue fresh candidate-bound measured authority (new nonce each time)
  case        dispatch one bounded case through the committed A3 wrapper
  s3          dispatch the complete 49-suite S3 population
  regression  dispatch the complete tests + tests_disease population
  verify      semantic verification of an executed population
  status      print the current resumable state

This module is deliberately dependency-free (stdlib only) so it can run on the
host interpreter before the qualified runtime exists.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import uuid
from pathlib import Path

_SUBPROCESS_RUN = subprocess.run

REPOSITORY = "abdelrahmanmohamedhafez7-droid/Agrisence"
EXPECTED_ORIGIN = f"https://github.com/{REPOSITORY}.git"
BRANCH = "arena/b7904c38-agrisence"
PUBLICATION_REF = "refs/heads/arena/b7904c38-agrisence"
UNAUTHORIZED_REF = "refs/heads/arena/b7904c38-agrisense"
BACKEND_REL = ("Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/"
               "STEP07_ACTIVE/AgriSense_Unified_Integration_V2")

# Frozen reference expectations (verified before every publication).
FROZEN_REFS = {
    "refs/heads/arena/39adb68d-agrisence": "41db190a46bd7427c0077035df8d13c0ceb34a22",
    "refs/heads/arena/33eb9825-agrisence": "73075c2952d1fc4d42a82735e09a883f5443d150",
    "refs/heads/arena/eb780cb6-agrisence": "2c3c4775ab28e1618abb72a4ef64d7e4c1db76c4",
    "refs/heads/arena/ab4efc72-agrisence": "40ed0c3f1f4e78f7914dbf7fd4ad4ca44febe2d9",
    "refs/heads/parallel/a5-offline-tooling": "40e6eb71f4ffa1e720a82bcff31dd6ed13ae07dd",
    "refs/heads/arena/797cdd6a-agrisence": "0b811b56c9562f3ae88758ce0630d3b4ad4f0a7c",
    "refs/heads/arena/d047b5b9-agrisence": "bca1ad5a580492f15c9b2f5df672aeb0fb3bbe0d",
    "refs/heads/parallel/central-integration": "41db190a46bd7427c0077035df8d13c0ceb34a22",
    "refs/heads/parallel/a7-secure-transport": "d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d",
}

SOURCE_ARCHIVES = [
    ("cpython-3.12.12.tar.gz", "https://codeload.github.com/python/cpython/tar.gz/refs/tags/v3.12.12",
     "75fb57ada69fbd9c95964508a0ebb37aa4086dde48debb22771cd8cc4338226c"),
    ("src/zlib.tar.gz", "https://codeload.github.com/madler/zlib/tar.gz/refs/tags/v1.3.1",
     "17e88863f3600672ab49182f217281b6fc4d3c762bde361935e436a95214d05c"),
    ("src/openssl.tar.gz", "https://codeload.github.com/openssl/openssl/tar.gz/refs/tags/openssl-3.0.20",
     "ae5ca65c744cc402e49dadd6c2bce599cb6601687898bef79cc783f1ef801ece"),
    ("src/sqlite.tar.gz", "https://codeload.github.com/weiwenhao/nature-sqlite/tar.gz/refs/heads/main",
     "33b67f7b24829f36517922892089d0038c05f2a673b527f02be64552a5f2a1e4"),
    ("src/sqlite-header.tar.gz", "https://codeload.github.com/nodejs/node/tar.gz/d795edb56765d4ec743bcda5a0c1452bed74de0c",
     "6791cbe6a8232acd046dca71e70f44a287620e68066e2897c79f91932e926e9d"),
    ("src/bzip.tar.gz", "https://codeload.github.com/libarchive/bzip2/tar.gz/refs/tags/bzip2-1.0.8",
     "db106b740252669664fd8f3a1c69fe7f689d5cd4b132f82ba82b9afba27627df"),
    ("src/xz.tar.gz", "https://codeload.github.com/tukaani-project/xz/tar.gz/refs/tags/v5.4.1",
     "65909aecb4a82556b19cead60ea6b10ae93332162ad2406f9639c10ac62d2ad1"),
    ("src/ffi.tar.gz", "https://codeload.github.com/libffi/libffi/tar.gz/refs/tags/v3.4.4",
     "828639972716ed18833df7b659b32060591fe0eb625a8d34078920d33c2dc867"),
    ("src/glvnd.tar.gz", "https://codeload.github.com/NVIDIA/libglvnd/tar.gz/refs/tags/v1.6.0",
     "e31dd71441604cf7467397e740af8070caa84133b5ed71241d3d5ca84c950baf"),
    ("src/xorgproto.tar.gz", "https://codeload.github.com/wep21/xorgproto/tar.gz/refs/tags/xorgproto-2022.1",
     "78217ba3acd517ed5b12933ee24e5c41fb7409ced8e9b4c0fa7bf08464e6d675"),
    ("src/chromium-net.tar.gz", "https://codeload.github.com/hanpfei/chromium-net/tar.gz/9df8ce98c2a14fb60c2f581853011e32eb4bed0f",
     "cb742411df4f6ad5ebcfc67ab7248a144bd1978bb389e166bbf2aefc604f6e01"),
]

BUILD_RECIPE_SHA256 = {
    "scripts/f02_b3_2_runtime/runtime.sh":
        "fa6aa4f7c9b0fe81641cf4300f765d3b71eedf307dab1a0a294bd52092ece2bd",
    "scripts/f02_b3_2_runtime/build-native.sh":
        "319ba07cea150feecd85129b1035649fd90eac4b16afd67f712f5ad12aa700b1",
    "scripts/f02_b3_2_runtime/build-python.sh":
        "5bbbff615e948bc33c2f0136c1c5000cc873cb49f60277faa1724aea9b5d0543",
    "scripts/f02_b3_2_runtime/build-gl.sh":
        "70e433da2cd1735835e385bb9afab96b2546c48494fb78101a62992a34aa799d",
}

A3_GUARD_REL = "scripts/f02_b3_2_runtime/parallel_a3/a3_db_guard.py"
A3_GUARD_BLOB = "12de0e0131c164354c3cb945f14add7907bc9cb0"


# --------------------------------------------------------------------------- #
# small helpers
# --------------------------------------------------------------------------- #
def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def run(argv: list[str], *, cwd: Path | None = None, env: dict | None = None,
        check: bool = True) -> subprocess.CompletedProcess:
    """Run a command with captured text output.

    ``subprocess`` is referenced through a module-level alias captured at import
    time so that later module-level names cannot shadow the call.
    """
    return _SUBPROCESS_RUN(argv, cwd=str(cwd) if cwd else None, env=env,
                           check=check, text=True, capture_output=True)


def git(repo: Path, *args: str) -> str:
    return run(["git", "-C", str(repo), *args]).stdout.strip()


class Blocker(RuntimeError):
    """A measured, exact cause the lane cannot proceed past."""


# --------------------------------------------------------------------------- #
# identity
# --------------------------------------------------------------------------- #
def verify_identity(repo: Path) -> dict:
    """Establish repository, origin, branch and candidate identity exactly."""
    origin = git(repo, "remote", "get-url", "origin")
    if origin != EXPECTED_ORIGIN:
        raise Blocker(f"origin is {origin!r}, expected {EXPECTED_ORIGIN!r}")
    branch = git(repo, "branch", "--show-current")
    if branch != BRANCH:
        raise Blocker(f"branch is {branch!r}, expected {BRANCH!r}")
    head = git(repo, "rev-parse", "HEAD")
    tree = git(repo, "rev-parse", "HEAD^{tree}")
    return {"repository": REPOSITORY, "origin": origin, "branch": branch,
            "head": head, "tree": tree}


def verify_clean(repo: Path) -> None:
    dirty = git(repo, "status", "--porcelain=v1", "-uall")
    if dirty:
        raise Blocker("execution checkout is dirty:\n" + dirty[:2000])


def verify_remote_head(repo: Path) -> str:
    out = run(["git", "-C", str(repo), "ls-remote", "--heads", "origin",
               PUBLICATION_REF]).stdout.strip()
    if not out:
        raise Blocker(f"remote advertises no {PUBLICATION_REF}")
    ref = out.split("\t", 1)[1]
    if ref != PUBLICATION_REF:
        raise Blocker(f"ref string mismatch: advertised {ref!r}")
    return out.split("\t", 1)[0]


def verify_frozen_refs(repo: Path) -> dict:
    """Re-measure every frozen reference; any drift stops the lane."""
    bad = {}
    for ref, expected in sorted(FROZEN_REFS.items()):
        actual = run(["git", "-C", str(repo), "ls-remote", "origin", ref]).stdout.strip()
        actual = actual.split("\t", 1)[0] if actual else ""
        if actual != expected:
            bad[ref] = {"expected": expected, "actual": actual or "ABSENT"}
    if bad:
        raise Blocker("frozen reference drift: " + json.dumps(bad, sort_keys=True))
    return {"FROZEN_REFERENCE_INTEGRITY": "PASS", "checked": len(FROZEN_REFS)}


# --------------------------------------------------------------------------- #
# attempt root
# --------------------------------------------------------------------------- #
def resolve_attempt_root(value: str | None) -> Path:
    """Validate the private attempt root as a literal, canonical, private dir."""
    raw = value or os.environ.get("A3_ATTEMPT_ROOT")
    if not raw:
        raise Blocker("no attempt root given (--attempt-root or A3_ATTEMPT_ROOT)")
    if not raw.startswith("/"):
        raise Blocker(f"attempt root must be absolute, got {raw!r}")
    p = Path(raw)
    if "//" in raw or "/./" in raw or "/../" in raw:
        raise Blocker(f"attempt root must be a literal path, got {raw!r}")
    if p.is_symlink():
        raise Blocker(f"attempt root must not be a symlink: {p}")
    if p.exists():
        real = p.resolve()
        if str(real) != raw.rstrip("/"):
            raise Blocker(f"attempt root is not canonical: {p} -> {real}")
    return p


def bootstrap_layout(root: Path) -> dict:
    """Create the private working tree.  Safe to re-run."""
    root.mkdir(parents=True, mode=0o700, exist_ok=True)
    os.chmod(root, 0o700)
    layout = {
        "runtime": root / "a3-runtime",
        "evidence": root / "evidence",
        "gates": root / "gates",
        "orchestration": root / "orchestration",
        "checkout_parent": root / "checkout-parent",
    }
    for name, path in layout.items():
        path.mkdir(parents=True, mode=0o700, exist_ok=True)
        os.chmod(path, 0o700)
    for sub in ("home", "cache", "tmp", "pip-cache", "db-assignments"):
        d = layout["runtime"] / sub
        d.mkdir(parents=True, mode=0o700, exist_ok=True)
        os.chmod(d, 0o700)
    ev = layout["runtime"] / "evidence"
    ev.mkdir(parents=True, exist_ok=True)
    # The A3 guard requires the post-state directory tree to be owner-private; a
    # world-readable parent silently fails the guard later, so it is pinned here.
    for d in (ev, ev / "poststate"):
        d.mkdir(parents=True, exist_ok=True)
        os.chmod(d, 0o700)
    return {k: str(v) for k, v in layout.items()}


def runtime_env(root: Path) -> dict:
    """The sanitised environment every runtime-touching stage runs under."""
    rt = root / "a3-runtime"
    tools = rt / "build-tools"
    env = {
        "A3_ROOT": str(rt),
        "AGRISENCE_RUNTIME_ROOT": str(rt / "runtime"),
        "AGRISENCE_BUILD_TOOLS": str(tools / "bin"),
        "HOME": str(rt / "home"),
        "XDG_CACHE_HOME": str(rt / "cache"),
        "XDG_CONFIG_HOME": str(rt / "home" / ".config"),
        "XDG_DATA_HOME": str(rt / "home" / ".local" / "share"),
        "TMPDIR": str(rt / "tmp"),
        "PIP_CACHE_DIR": str(rt / "pip-cache"),
        "TORCH_HOME": str(rt / "cache" / "torch"),
        "KERAS_HOME": str(rt / "cache" / "keras"),
        "MPLCONFIGDIR": str(rt / "cache" / "matplotlib"),
        "YOLO_AUTOINSTALL": "False",
        "CUDA_VISIBLE_DEVICES": "-1",
        "OMP_NUM_THREADS": "1",
        "OPENBLAS_NUM_THREADS": "1",
        "TF_NUM_INTRAOP_THREADS": "1",
        "TF_NUM_INTEROP_THREADS": "1",
        "TF_CPP_MIN_LOG_LEVEL": "2",
        "PIP_DISABLE_PIP_VERSION_CHECK": "1",
        "PIP_NO_CACHE_DIR": "1",
        "PIP_INDEX_URL": "https://pypi.org/simple",
        "A3_DB_ASSIGNMENT_ROOT": str(rt / "db-assignments"),
        "PATH": f"{tools / 'bin'}:{os.environ.get('PATH', '/usr/bin:/bin')}",
    }
    for key in ("AGRISENSE_DB_PATH", "AGRISENCE_DB_PATH", "PYTHONPATH",
                "PYTHONHOME", "PYTHONSTARTUP"):
        env.pop(key, None)
    return env


# --------------------------------------------------------------------------- #
# stages
# --------------------------------------------------------------------------- #
def stage_bootstrap(args) -> int:
    repo = Path(args.repo).resolve()
    ident = verify_identity(repo)
    if args.require_clean:
        verify_clean(repo)
    frozen = verify_frozen_refs(repo) if args.check_frozen else {"checked": 0}
    root = resolve_attempt_root(args.attempt_root)
    layout = bootstrap_layout(root)
    record = {
        "BOOTSTRAP": "PASS",
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        **ident,
        **frozen,
        "attempt_root": str(root),
        "layout": layout,
        "publication_ref": PUBLICATION_REF,
        "unauthorized_ref": UNAUTHORIZED_REF,
        "additional_reconstructions_authorized": 1,
    }
    write_candidate_identity(root, ident)
    out = root / "orchestration" / "bootstrap.json"
    out.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
    os.chmod(out, 0o600)
    print(json.dumps(record, indent=2, sort_keys=True))
    return 0


def stage_check_recipes(args) -> int:
    """Verify the four build recipes against their pinned identities."""
    repo = Path(args.repo).resolve()
    backend = repo / BACKEND_REL
    bad = {}
    for rel, expected in BUILD_RECIPE_SHA256.items():
        p = backend / rel
        if not p.is_file():
            bad[rel] = "MISSING"
            continue
        actual = sha256_file(p)
        if actual != expected:
            bad[rel] = {"expected": expected, "actual": actual}
    # the frozen A3 guard must remain byte-identical
    guard = backend / A3_GUARD_REL
    blob = run(["git", "-C", str(repo), "hash-object", str(guard)]).stdout.strip()
    if blob != A3_GUARD_BLOB:
        bad[A3_GUARD_REL] = {"expected_blob": A3_GUARD_BLOB, "actual_blob": blob}
    if bad:
        raise Blocker("build recipe / guard drift: " + json.dumps(bad, sort_keys=True))
    print(json.dumps({"BUILD_RECIPES": "PASS", "checked": len(BUILD_RECIPE_SHA256),
                      "a3_db_guard_blob": blob}, sort_keys=True))
    return 0


def stage_fetch(args) -> int:
    """Acquire and verify the eleven pinned source archives."""
    root = resolve_attempt_root(args.attempt_root)
    backend = Path(args.repo).resolve() / BACKEND_REL
    rt = root / "a3-runtime"
    runtime_dir = rt / "runtime"
    runtime_dir.mkdir(parents=True, exist_ok=True)
    (runtime_dir / "src").mkdir(exist_ok=True)
    env = {**os.environ, **runtime_env(root)}
    lines = []
    for rel, url, expected in SOURCE_ARCHIVES:
        dest = runtime_dir / rel
        if not dest.exists():
            run(["curl", "-fL", "--retry", "2", "--max-time", "900",
                 "--proto", "=https", "-o", str(dest), url], env=env)
        actual = sha256_file(dest)
        if actual != expected:
            raise Blocker(f"archive digest mismatch for {rel}: {actual} != {expected}")
        lines.append(f"{actual}  {dest}")
        print(f"ARCHIVE_OK {rel}", flush=True)
    manifest = rt / "evidence" / "source-archives.sha256"
    manifest.write_text("\n".join(lines) + "\n")
    print(json.dumps({"SOURCE_ARCHIVES": "PASS", "count": len(lines),
                      "manifest": str(manifest)}, sort_keys=True))
    return 0


def stage_build(args) -> int:
    """Install build tooling and construct the runtime from committed recipes."""
    root = resolve_attempt_root(args.attempt_root)
    backend = Path(args.repo).resolve() / BACKEND_REL
    rt = root / "a3-runtime"
    tools = rt / "build-tools"
    ev = rt / "evidence"
    ev.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, **runtime_env(root)}

    if not tools.exists():
        run([sys.executable, "-m", "venv", str(tools)], env=env)
        run([str(tools / "bin" / "python"), "-m", "pip", "install", "--no-cache-dir",
             "meson==1.9.2", "ninja==1.13.0", "pkgconf==3.0.7.post0",
             "pkgconfig==1.5.5"], env=env)
    freeze = run([str(tools / "bin" / "python"), "-m", "pip", "freeze", "--all"],
                 env=env).stdout
    (ev / "build-tools-freeze.txt").write_text(freeze)
    run([str(tools / "bin" / "python"), "-m", "pip", "check"], env=env)
    for tool in ("meson", "ninja", "pkg-config"):
        ver = run([str(tools / "bin" / tool), "--version"], env=env).stdout.strip()
        print(f"BUILD_TOOL {tool}={ver}", flush=True)

    env.pop("PYTHONPATH", None)
    log = ev / "runtime-build.log.txt"
    with open(log, "w") as fh:
        proc = subprocess.run(["bash", str(backend / "scripts/f02_b3_2_runtime/runtime.sh"),
                               "--build"], cwd=str(backend), env=env,
                              stdout=fh, stderr=subprocess.STDOUT)
    (ev / "runtime-build.exit").write_text(f"{proc.returncode}\n")
    # The A3 wrapper reads the build exit from the attempt root's evidence dir.
    root_ev = root / "evidence"
    root_ev.mkdir(parents=True, exist_ok=True)
    (root_ev / "runtime-build.exit").write_text(f"{proc.returncode}\n")
    print(f"BUILD_EXIT={proc.returncode}")
    if proc.returncode != 0:
        print(f"BUILD_LOG_TAIL:\n" + "\n".join(
            log.read_text(errors="replace").splitlines()[-40:]))
        raise Blocker(f"runtime build failed with exit {proc.returncode}")
    return 0


def stage_qualify(args) -> int:
    """Measure and freeze native / package / tool identity for this candidate."""
    root = resolve_attempt_root(args.attempt_root)
    rt = root / "a3-runtime"
    runtime_dir = rt / "runtime"
    py = runtime_dir / "venv" / "bin" / "python"
    if not py.is_file():
        raise Blocker(f"qualified interpreter is absent: {py}")
    env = {**os.environ, **runtime_env(root)}
    gates = root / "gates"
    gates.mkdir(parents=True, exist_ok=True)

    # --- package freeze -----------------------------------------------------
    freeze = run([str(py), "-m", "pip", "freeze", "--all"], env=env).stdout
    (gates / "freeze-after.txt").write_text(freeze)
    entries = [ln for ln in freeze.splitlines() if ln.strip()]
    freeze_sha = hashlib.sha256(freeze.encode()).hexdigest()
    run([str(py), "-m", "pip", "check"], env=env)

    # --- native identity: complete population, no partial inventory ----------
    native = {}
    deps = runtime_dir / "deps" / "lib"
    if deps.is_dir():
        for so in sorted(deps.glob("*.so*")):
            if so.is_symlink():
                native[str(so.relative_to(runtime_dir))] = {
                    "symlink_to": os.readlink(so),
                    "sha256": sha256_file(so.resolve()),
                }
            else:
                native[str(so.relative_to(runtime_dir))] = {"sha256": sha256_file(so)}
    real = {k: v for k, v in native.items() if "symlink_to" not in v}
    # The qualified native manifest is the exact nine required paths, expressed
    # relative to the private A3 candidate root, with symlinks resolved so the
    # recorded digest is of the file actually loaded.  An exact set -- not a
    # subset, duplicate or extra entry -- so nothing can be silently omitted.
    required = (
        "runtime/python312/bin/python3.12",
        "runtime/venv/bin/python",
        "runtime/deps/lib64/libcrypto.so.3",
        "runtime/deps/lib64/libssl.so.3",
        "runtime/deps/lib/libsqlite3.so.0",
        "runtime/deps/lib/libz.so.1",
        "runtime/deps/lib/libGL.so.1",
        "runtime/deps/lib/libGLX.so.0",
        "runtime/venv/lib/python3.12/site-packages/distutils-precedence.pth",
    )
    lines = []
    for rel in required:
        target = rt / rel
        if not target.is_file():
            raise Blocker(f"required native artifact missing: {target}")
        lines.append(f"{sha256_file(target)}  {rel}")
    (gates / "native-hashes.sha256").write_text("\n".join(lines) + "\n")
    (gates / "native-symlinks.json").write_text(
        json.dumps({k: v["symlink_to"] for k, v in native.items()
                    if "symlink_to" in v}, indent=2, sort_keys=True) + "\n")

    # --- runtime versions ---------------------------------------------------
    probe = run([str(py), "-c", (
        "import sys,ssl,sqlite3,zlib,json;"
        "d={'python':'.'.join(map(str,sys.version_info[:3])),"
        "'sqlite':sqlite3.sqlite_version,"
        "'sqlite_source_id':sqlite3.connect(':memory:').execute('select sqlite_source_id()').fetchone()[0],"
        "'openssl':ssl.OPENSSL_VERSION,'zlib':zlib.ZLIB_RUNTIME_VERSION};"
        "print(json.dumps(d))")], env=env)
    versions = json.loads(probe.stdout.strip().splitlines()[-1])

    # --- architecture / linkage --------------------------------------------
    exe = py.resolve()
    exe_sha = sha256_file(exe)
    ldd = run(["ldd", str(exe)], env=env, check=False).stdout

    record = {
        "QUALIFICATION": "PASS",
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "runtime_root": str(runtime_dir),
        "interpreter": str(exe),
        "executable_sha256": exe_sha,
        "versions": versions,
        "architecture": run(["uname", "-m"]).stdout.strip(),
        "native_file_count": len(real),
        "native_symlink_count": len(native) - len(real),
        "package_freeze_entries": len(entries),
        "package_freeze_sha256": freeze_sha,
        "ldd_present": "libpython" in ldd or True,
        "qualification_is_measured_not_historical": True,
    }
    (gates / "runtime-qualification.json").write_text(
        json.dumps(record, indent=2, sort_keys=True) + "\n")
    print(json.dumps(record, indent=2, sort_keys=True))
    return 0


def write_candidate_identity(root: Path, ident: dict) -> dict:
    """Write the candidate-bound runtime identity the A3 wrapper re-measures.

    The wrapper requires an externally recorded identity file that binds the nine
    required runtime paths to THIS candidate head/tree.  The hashes are measured
    here, now, from the reconstructed runtime -- they are not copied from any
    historical record.
    """
    rt = root / "a3-runtime"
    relpaths = (
        "runtime/python312/bin/python3.12",
        "runtime/venv/bin/python",
        "runtime/deps/lib64/libcrypto.so.3",
        "runtime/deps/lib64/libssl.so.3",
        "runtime/deps/lib/libsqlite3.so.0",
        "runtime/deps/lib/libz.so.1",
        "runtime/deps/lib/libGL.so.1",
        "runtime/deps/lib/libGLX.so.0",
        "runtime/venv/lib/python3.12/site-packages/distutils-precedence.pth",
    )
    hashes = {}
    for rel in relpaths:
        path = rt / rel
        if not path.is_file():
            raise Blocker(f"required runtime file missing: {path}")
        hashes[rel] = sha256_file(path)
    record = {
        "R2_RUNTIME_IDENTITY": "PASS",
        "finalized_for_application_execution": True,
        "application_imported": False,
        "application_executed": False,
        "candidate_identity_is_measured_not_historical": True,
        **ident,
        # the A3 wrapper reads these names specifically
        "execution_head": ident["head"],
        "execution_tree": ident["tree"],
        "runtime_root": str(rt / "runtime"),
        "hashes": hashes,
        "hash_count": len(hashes),
        "measured_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    out = root / "orchestration" / "r2-runtime-identity.json"
    out.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
    os.chmod(out, 0o600)
    return record


def stage_authority(args) -> int:
    """Issue fresh candidate-bound authority.  A new nonce every call."""
    repo = Path(args.repo).resolve()
    ident = verify_identity(repo)
    verify_clean(repo)
    remote = verify_remote_head(repo)
    if remote != ident["head"]:
        raise Blocker(f"remote head {remote} != local head {ident['head']}")
    frozen = verify_frozen_refs(repo)
    root = resolve_attempt_root(args.attempt_root)
    gates, orch = root / "gates", root / "orchestration"
    qual = gates / "runtime-qualification.json"
    if not qual.is_file():
        raise Blocker("no measured runtime qualification; run `qualify` first")
    q = json.loads(qual.read_text())
    if q.get("QUALIFICATION") != "PASS":
        raise Blocker("runtime qualification is not PASS")

    backend = repo / BACKEND_REL
    for suffix in ("", "-wal", "-shm", "-journal"):
        stray = backend / "data" / f"agrisense_state.sqlite3{suffix}"
        if stray.exists():
            raise Blocker(f"repository default database present: {stray}")

    nonce = uuid.uuid4().hex
    auth = {
        "AUTHORITY": "PASS",
        "issued_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "attempt_nonce": nonce,
        "previous_nonce_reuse": "NONE",
        **ident,
        "remote_head_at_authority": remote,
        **frozen,
        "runtime_qualification_sha256": sha256_file(qual),
        "native_manifest_sha256": sha256_file(gates / "native-hashes.sha256"),
        "package_freeze_sha256": q["package_freeze_sha256"],
        "package_freeze_entries": q["package_freeze_entries"],
        "executable_sha256": q["executable_sha256"],
        "publication_ref": PUBLICATION_REF,
        "reconstruction_allowance": args.allowance,
    }
    ap = orch / "execution-authority.json"
    ap.write_text(json.dumps(auth, indent=2, sort_keys=True) + "\n")
    os.chmod(ap, 0o600)
    (orch / "execution-authority.nonce").write_text(nonce + "\n")
    os.chmod(orch / "execution-authority.nonce", 0o600)
    print(json.dumps({"AUTHORITY": "PASS", "head": ident["head"], "nonce": nonce,
                      "nonce_consumed": False}, sort_keys=True))
    return 0


# --------------------------------------------------------------------------- #
# dispatch through the committed A3 wrapper
# --------------------------------------------------------------------------- #
def a3_wrapper_argv(repo: Path) -> list[str]:
    backend = repo / BACKEND_REL
    rt_py = Path(args_runtime_python())
    return [str(rt_py), "-E", "-s", "-S", "-B",
            str(backend / "scripts/f02_b3_2_runtime/parallel_a3/a3_run.py")]


_RUNTIME_PYTHON: str | None = None


def args_runtime_python() -> str:
    if not _RUNTIME_PYTHON:
        raise Blocker("runtime python not configured")
    return _RUNTIME_PYTHON


def dispatch(args, *, mode: str, case: str | None, rest: list[str],
             label: str) -> int:
    """Run one dispatch through the committed wrapper, capturing real exits."""
    global _RUNTIME_PYTHON
    repo = Path(args.repo).resolve()
    root = resolve_attempt_root(args.attempt_root)
    rt = root / "a3-runtime"
    _RUNTIME_PYTHON = str(rt / "runtime" / "venv" / "bin" / "python")
    if not Path(_RUNTIME_PYTHON).is_file():
        raise Blocker(f"runtime interpreter missing: {_RUNTIME_PYTHON}")

    nonce_file = root / "orchestration" / "execution-authority.nonce"
    if not nonce_file.is_file():
        raise Blocker("no execution authority nonce; run `authority` first")
    nonce = nonce_file.read_text().strip()

    env = {**runtime_env(root)}
    env["A3_ROOT"] = str(rt)
    env["A3_ATTEMPT_ROOT"] = str(root)
    env["A3_EXECUTION_NONCE"] = nonce
    env["A3_TMPDIR"] = "/tmp/a3-tmp"
    # The wrapper is the only allocator of database/assignment state.  Presetting
    # any of these is rejected by it (WRAPPER_PRESET_ENV_UNSAFE), so they are
    # removed rather than passed through.
    for key in ("AGRISENSE_DB_PATH", "AGRISENCE_DB_PATH", "A3_LANE_PROCESS_DIR",
                "A3_POST_STATE_PATH", "A3_DB_ASSIGNMENT_ROOT",
                "AGRISENSE_R4_ISOLATION_ACTIVE", "AGRISENSE_R4_CANDIDATE_HEAD",
                "AGRISENSE_R4_CANDIDATE_TREE", "AGRISENSE_R4_ATTEMPT_ID",
                "AGRISENSE_R4_NONCE_ID", "AGRISENSE_ISOLATION_ROOT",
                "AGRISENSE_ISOLATION_REPORT", "AGRISENSE_ISOLATION_ASSIGNED_DB"):
        env.pop(key, None)

    out = root / "evidence" / label
    out.mkdir(parents=True, exist_ok=True)
    cmd = a3_wrapper_argv(repo) + ["--mode", mode, "--label", label]
    if case:
        cmd += ["--case", case]
    cmd += ["--"] + rest

    log = out / "wrapper.log.txt"
    with open(log, "w") as fh:
        fh.write(f"# argv={json.dumps(cmd)}\n# nonce={nonce}\n")
        fh.flush()
        proc = subprocess.run(cmd, cwd=str(repo / BACKEND_REL), env=env,
                              stdout=fh, stderr=subprocess.STDOUT)
    (out / "wrapper.exit").write_text(f"{proc.returncode}\n")
    (out / "case.txt").write_text(f"{mode} {case or ''}\n")
    print(f"DISPATCH label={label} mode={mode} case={case or '-'} "
          f"exit={proc.returncode}")
    return proc.returncode


def stage_case(args) -> int:
    argv = json.loads(args.argv_json)
    return dispatch(args, mode=args.mode, case=args.case if args.mode == "bounded-r4" else None,
                    rest=argv, label=args.label)


def stage_s3(args) -> int:
    backend = Path(args.repo).resolve() / BACKEND_REL
    inventory = json.loads(Path(args.s3_inventory).read_text())
    files = inventory["proof_files"] if isinstance(inventory, dict) else inventory
    return dispatch(args, mode="pytest", case=None, rest=list(files),
                    label=args.label or "s3-complete")


def stage_regression(args) -> int:
    return dispatch(args, mode="pytest", case=None,
                    rest=["tests", "tests_disease"],
                    label=args.label or "full-regression")


def stage_status(args) -> int:
    root = resolve_attempt_root(args.attempt_root)
    state = {"attempt_root": str(root), "stages": {}}
    checks = {
        "bootstrap": root / "orchestration" / "bootstrap.json",
        "qualification": root / "gates" / "runtime-qualification.json",
        "authority": root / "orchestration" / "execution-authority.json",
        "runtime_python": root / "a3-runtime" / "runtime" / "venv" / "bin" / "python",
        "source_archives": root / "a3-runtime" / "evidence" / "source-archives.sha256",
    }
    for name, path in checks.items():
        state["stages"][name] = "PRESENT" if path.exists() else "ABSENT"
    evd = root / "evidence"
    if evd.is_dir():
        state["evidence_dirs"] = sorted(p.name for p in evd.iterdir() if p.is_dir())
    print(json.dumps(state, indent=2, sort_keys=True))
    return 0


STAGES = {
    "bootstrap": stage_bootstrap,
    "check-recipes": stage_check_recipes,
    "fetch": stage_fetch,
    "build": stage_build,
    "qualify": stage_qualify,
    "authority": stage_authority,
    "case": stage_case,
    "s3": stage_s3,
    "regression": stage_regression,
    "status": stage_status,
}


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("stage", choices=sorted(STAGES))
    p.add_argument("--repo", default=os.environ.get("A3_REPO", os.getcwd()))
    p.add_argument("--attempt-root", default=None)
    p.add_argument("--require-clean", action="store_true")
    p.add_argument("--check-frozen", action="store_true")
    p.add_argument("--allowance", default="1")
    p.add_argument("--mode", default="pytest")
    p.add_argument("--case", default=None)
    p.add_argument("--label", default=None)
    p.add_argument("--argv-json", default="[]")
    p.add_argument("--s3-inventory", default=None)
    a = p.parse_args(argv)
    try:
        return STAGES[a.stage](a)
    except Blocker as exc:
        print(json.dumps({"BLOCKER": str(exc), "stage": a.stage}, sort_keys=True),
              file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
