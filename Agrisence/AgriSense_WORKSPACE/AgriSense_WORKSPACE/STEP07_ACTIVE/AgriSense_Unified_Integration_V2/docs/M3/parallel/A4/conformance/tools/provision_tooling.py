#!/usr/bin/env python3
"""A4-R1 lightweight tooling restoration (R03) — lane-owned, pinned, verifiable.

Provisions an isolated tooling root containing EXACTLY the tool identities the
F01 reference conformance requires, with no dependency on /tmp transience, no
dependence on any other lane's runtime/cache, and no heavyweight ML/application
runtime reconstruction:

  * a Python venv with rfc8785==0.1.4 installed from the PINNED PyPI wheel
    (sha256 verified BEFORE install; installed via --no-index from the local
    pinned file only);
  * the pinned cyberphone/json-canonicalization node-es6/canonicalize.js at
    commit 32a48195b9b20fe67b1795e39e4509f14d860b45 (sha256 verified after
    extraction). NO second canonicalization authority is introduced.

Pinned identities (discovered from the actual previously-used tooling and the
PyPI/codeload APIs — NOT inferred from abbreviated evidence):

  python            3.11.2 (tested); rfc8785 requires >=3.8
  rfc8785           0.1.4  wheel rfc8785-0.1.4-py3-none-any.whl
                    sha256 520d690b448ecf0703691c76e1a34a24ddcd4fc5bc41d589cb7c58ec651bcd48 (9240 B)
                    sdist sha256 e545841329fe0eee4f6a3b44e7034343100c12b4ec566dc06ca9735681deb4da (14321 B)
                    module attribute rfc8785.__version__ == "0.1.4"
  canonicalizer     cyberphone/json-canonicalization @ 32a48195b9b20fe67b1795e39e4509f14d860b45
                    node-es6/canonicalize.js sha256
                    f9f498b55c99eefe348c99018ddcfe08efa6f7ff96b9ba9dce4b7090b33c4438 (2230 B)
  node              v22.22.3 (tested); any >=18 providing Buffer/crypto/require

Network access is permitted ONLY for this documented lightweight provisioning
step (pypi.org, codeload.github.com) and ONLY when it is explicitly requested
(--allow-network / provision(..., allow_network=True)). A5-CP01 separates
one-time provisioning from post-provisioning conformance: WITHOUT the explicit
network authorization `provision()` refuses with
TOOLING_PROVISION_NETWORK_FORBIDDEN before any socket is opened, so the
authoritative aggregate/P12 path can never restore tooling over the network.
All subsequent conformance execution is offline. The tooling root is
CONFIGURABLE (--tooling-root / $A4_TOOLING_ROOT); nothing hardcodes /tmp.

CLI:
  provision:  python3 provision_tooling.py --tooling-root <dir> --allow-network [--force]
              (A5-CP01: --allow-network is REQUIRED; without it the provisioner
               fails closed with TOOLING_PROVISION_NETWORK_FORBIDDEN)
  verify:     python3 provision_tooling.py --tooling-root <dir> --verify-only
              (add --strict to fail on ANY identity problem; default verify
               reports issues without forcing exit semantics)
  identities: python3 provision_tooling.py --print-spec

verify_tooling(root, strict) returns (ok, issues) and is the actual code path
used by check_tooling_controls.py and the primary runner.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

TOOLING_SPEC = {
    "python": {
        "tested_version": "3.11.2",
        "requirement": ">=3.8 (rfc8785 Requires-Python); venv module available",
    },
    "rfc8785": {
        "version": "0.1.4",
        "pypi_json": "https://pypi.org/pypi/rfc8785/0.1.4/json",
        "wheel": {
            "filename": "rfc8785-0.1.4-py3-none-any.whl",
            "sha256": "520d690b448ecf0703691c76e1a34a24ddcd4fc5bc41d589cb7c58ec651bcd48",
            "bytes": 9240,
        },
        "sdist": {
            "filename": "rfc8785-0.1.4.tar.gz",
            "sha256": "e545841329fe0eee4f6a3b44e7034343100c12b4ec566dc06ca9735681deb4da",
            "bytes": 14321,
        },
        "module_version_attr": "__version__",
        "expected_module_version": "0.1.4",
    },
    "canonicalizer": {
        "project": "cyberphone/json-canonicalization (RFC 8785 reference implementation)",
        "commit": "32a48195b9b20fe67b1795e39e4509f14d860b45",
        "codeload_url": "https://codeload.github.com/cyberphone/json-canonicalization/tar.gz/32a48195b9b20fe67b1795e39e4509f14d860b45",
        "file": "node-es6/canonicalize.js",
        "sha256": "f9f498b55c99eefe348c99018ddcfe08efa6f7ff96b9ba9dce4b7090b33c4438",
        "bytes": 2230,
        "policy": "pinned reference reused read-only; NO second canonicalization authority",
    },
    "node": {
        "tested_version": "v22.22.3",
        "requirement": ">=18 (Buffer.from, crypto.createHash, require of ES5 module)",
    },
}

SIG_MISSING_VENV = "TOOLING_MISSING_VENV"
SIG_MISSING_RFC8785 = "TOOLING_MISSING_RFC8785"
SIG_RFC8785_IDENTITY_MISMATCH = "TOOLING_IDENTITY_MISMATCH_RFC8785"
SIG_MISSING_CANONICALIZER = "TOOLING_MISSING_CANONICALIZER"
SIG_CANONICALIZER_HASH_MISMATCH = "TOOLING_HASH_MISMATCH_CANONICALIZER"
SIG_MISSING_NODE = "TOOLING_MISSING_NODE"
SIG_MISSING_MANIFEST = "TOOLING_MANIFEST_MISSING"
# A5-CP01-R1 (R04): bounded installed-identity signatures. Module identity and
# distribution identity are verified SEPARATELY so a module-only defect can
# never mask a distribution-only defect (or vice versa), and both are bound to
# the SELECTED installation (resolved containment + metadata ownership).
SIG_RFC8785_LOCATION_MISMATCH = "TOOLING_IDENTITY_MISMATCH_RFC8785_LOCATION"
SIG_MISSING_DISTRIBUTION = "TOOLING_MISSING_DISTRIBUTION_RFC8785"
SIG_DIST_VERSION_MISMATCH = "TOOLING_IDENTITY_MISMATCH_RFC8785_DIST"
SIG_DIST_LOCATION_MISMATCH = "TOOLING_IDENTITY_MISMATCH_RFC8785_DIST_LOCATION"
SIG_MANIFEST_IDENTITY_MISMATCH = "TOOLING_MANIFEST_IDENTITY_MISMATCH"
SIG_CANONICALIZER_SMOKE_FAIL = "TOOLING_CANONICALIZER_SMOKE_FAIL"
# A5-CP01: explicit provisioning/network separation signature
SIG_NETWORK_FORBIDDEN = "TOOLING_PROVISION_NETWORK_FORBIDDEN"

# A5-CP01: every network-capable step increments this counter. Conformance
# code asserts it stays 0 (see check_tooling_controls T17) — provisioning is
# the ONLY place in this package allowed to open a socket.
NETWORK_ATTEMPTS = 0


def _network_guard(allow_network: bool, what: str) -> None:
    """Fail closed BEFORE the socket is opened when network use is not
    explicitly authorized for this invocation."""
    global NETWORK_ATTEMPTS
    if not allow_network:
        raise RuntimeError(
            f"{SIG_NETWORK_FORBIDDEN}: {what} requires explicit network authorization "
            "(provision() allow_network=True / --allow-network); post-provisioning "
            "conformance must reuse an already verified local tooling root")
    NETWORK_ATTEMPTS += 1


def _sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def venv_python(root: Path) -> Path:
    return root / "venv" / "bin" / "python"


def canonicalizer_path(root: Path) -> Path:
    return root / "reference" / "node-es6" / "canonicalize.js"


def provision(root: Path, force: bool = False, allow_network: bool = False) -> int:
    """Provision the pinned tooling into `root`.

    A5-CP01 separation of concerns:
      * the NON-EMPTY-ROOT REFUSAL is evaluated FIRST — the provisioner refuses
        a non-empty root before ANY network-dependent work, so the refusal
        control genuinely exercises its rejection path offline;
      * network access requires the explicit `allow_network=True` opt-in;
        without it the provisioner fails closed with
        TOOLING_PROVISION_NETWORK_FORBIDDEN and opens no socket. The
        post-provisioning conformance path never passes this flag."""
    root = Path(root)
    if root.exists() and any(root.iterdir()) and not force:
        print(f"REFUSED: tooling root exists and is non-empty: {root} (use --force)", file=sys.stderr)
        return 2
    if not allow_network:
        # Pre-flight refusal: no venv, no downloads, no partial root.
        print(f"REFUSED: {SIG_NETWORK_FORBIDDEN}: provisioning performs network "
              "downloads (PyPI metadata + pinned wheel + pinned canonicalizer) and "
              "requires explicit --allow-network authorization; post-provisioning "
              "conformance must reuse an already verified local tooling root",
              file=sys.stderr)
        return 3
    root.mkdir(parents=True, exist_ok=True)
    cache = root / "cache"
    cache.mkdir(exist_ok=True)
    record: dict = {"provisioned_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    "spec": TOOLING_SPEC, "steps": []}

    def step(name: str, fn):
        try:
            detail = fn()
            record["steps"].append({"step": name, "status": "ok", "detail": detail})
            print(f"  [ok] {name}: {detail}")
        except Exception as exc:  # fail-closed: record and abort
            record["steps"].append({"step": name, "status": "failed", "detail": str(exc)})
            print(f"  [FAILED] {name}: {exc}", file=sys.stderr)
            (root / "tooling-manifest.json").write_text(json.dumps(record, indent=2) + "\n")
            return 1
        return 0

    # 1. venv
    def make_venv():
        p = subprocess.run([sys.executable, "-m", "venv", str(root / "venv")],
                           capture_output=True, text=True)
        if p.returncode != 0:
            raise RuntimeError(f"venv exit={p.returncode}: {p.stderr[:200]}")
        v = subprocess.run([str(venv_python(root)), "--version"], capture_output=True, text=True)
        return v.stdout.strip()

    if step("venv creation", make_venv):
        return 1

    # 2. pinned wheel download + hash verification + offline install
    def install_rfc8785():
        spec = TOOLING_SPEC["rfc8785"]
        _network_guard(allow_network, "rfc8785 pinned wheel download")
        with urllib.request.urlopen(spec["pypi_json"], timeout=60) as r:
            meta = json.load(r)
        wheel_url = next(u["url"] for u in meta["urls"] if u["filename"] == spec["wheel"]["filename"])
        dest = cache / spec["wheel"]["filename"]
        with urllib.request.urlopen(wheel_url, timeout=120) as r:
            data = r.read()
        dest.write_bytes(data)
        h = hashlib.sha256(data).hexdigest()
        if h != spec["wheel"]["sha256"] or len(data) != spec["wheel"]["bytes"]:
            raise RuntimeError(f"wheel hash/size mismatch: {h[:16]} {len(data)}B (pinned {spec['wheel']['sha256'][:16]} {spec['wheel']['bytes']}B)")
        p = subprocess.run([str(venv_python(root)), "-m", "pip", "install", "--no-index",
                            str(dest)], capture_output=True, text=True)
        if p.returncode != 0:
            raise RuntimeError(f"pip install exit={p.returncode}: {p.stderr[:200]}")
        v = subprocess.run([str(venv_python(root)), "-c",
                            "import rfc8785; print(rfc8785.__version__)"],
                           capture_output=True, text=True)
        got = v.stdout.strip()
        if got != spec["expected_module_version"]:
            raise RuntimeError(f"installed rfc8785 version {got!r} != pinned {spec['expected_module_version']!r}")
        return f"rfc8785=={got} installed offline from pinned wheel sha256={h[:16]}..."

    if step("rfc8785 pinned install", install_rfc8785):
        return 1

    # 3. canonicalizer download + extract + hash verification
    def install_canonicalizer():
        spec = TOOLING_SPEC["canonicalizer"]
        _network_guard(allow_network, "canonicalizer pinned codeload fetch")
        tar_path = cache / "canonicalization.tar.gz"
        with urllib.request.urlopen(spec["codeload_url"], timeout=120) as r:
            tar_path.write_bytes(r.read())
        with tarfile.open(tar_path, "r:gz") as tf:
            member = next((m for m in tf.getmembers()
                           if m.name.endswith("/" + spec["file"]) or m.name == spec["file"]), None)
            if member is None:
                raise RuntimeError(f"{spec['file']} not found in codeload tarball")
            target = canonicalizer_path(root)
            target.parent.mkdir(parents=True, exist_ok=True)
            with tf.extractfile(member) as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst)
        h = _sha256(target)
        if h != spec["sha256"] or target.stat().st_size != spec["bytes"]:
            target.unlink(missing_ok=True)
            raise RuntimeError(f"canonicalize.js hash/size mismatch: {h[:16]} {target.stat().st_size if target.exists() else 0}B")
        return f"canonicalize.js @ {spec['commit'][:12]} sha256={h[:16]}..."

    if step("canonicalizer pinned fetch", install_canonicalizer):
        return 1

    # 4. node presence + version
    def check_node():
        node = shutil.which("node")
        if not node:
            raise RuntimeError("node executable not found on PATH")
        v = subprocess.run([node, "--version"], capture_output=True, text=True)
        return v.stdout.strip()

    if step("node presence", check_node):
        return 1

    # 5. canonicalizer smoke test against a known JCS vector
    def smoke():
        node = shutil.which("node")
        script = ("const c=require(process.argv[1]);"
                  "const s=c({b:1,a:2,\"z\":null,\"y\":[3,1.5,\"\\u00e9\"]});"
                  "if(s!=='{\"a\":2,\"b\":1,\"y\":[3,1.5,\"é\"],\"z\":null}')throw new Error('smoke mismatch: '+s);"
                  "console.log('smoke OK');")
        p = subprocess.run([node, "-e", script, str(canonicalizer_path(root))],
                           capture_output=True, text=True)
        if p.returncode != 0:
            raise RuntimeError(f"smoke failed: {p.stderr[:200]}")
        return p.stdout.strip()

    if step("canonicalizer smoke", smoke):
        return 1

    ident = installed_identity(root)
    record["resolved"] = {
        "python": subprocess.run([str(venv_python(root)), "--version"], capture_output=True, text=True).stdout.strip(),
        "rfc8785": TOOLING_SPEC["rfc8785"]["expected_module_version"],
        "rfc8785_module_file": ident.get("module_file"),
        "rfc8785_module_version": ident.get("module_version"),
        "rfc8785_distribution_version": ident.get("dist_version"),
        "rfc8785_distribution_root": ident.get("dist_root"),
        "rfc8785_module_contained": ident.get("module_contained"),
        "rfc8785_distribution_contained": ident.get("dist_contained"),
        "canonicalize_sha256": _sha256(canonicalizer_path(root)),
        "node": subprocess.run([shutil.which("node"), "--version"], capture_output=True, text=True).stdout.strip(),
    }
    record["provision_exit"] = 0
    (root / "tooling-manifest.json").write_text(json.dumps(record, indent=2) + "\n")
    print(f"PROVISIONED {root}")
    return 0


# The selected interpreter runs this probe with a SANITIZED environment (no
# PYTHONPATH / PYTHONHOME / user-site / cwd substitution), so what it reports is
# what the installation itself resolves. It returns resolved paths, not values
# supplied by the caller.
_IDENTITY_PROBE = r"""
import json, os, sys, importlib.metadata as md
root = os.path.realpath(sys.argv[1])
out = {"prefix": os.path.realpath(sys.prefix), "executable": os.path.realpath(sys.executable),
       "path": [os.path.realpath(p) for p in sys.path], "flags": {"no_user_site": bool(sys.flags.no_user_site),
       "isolated": bool(sys.flags.isolated), "ignore_environment": bool(sys.flags.ignore_environment)}}
try:
    import rfc8785
    out["module_file"] = os.path.realpath(rfc8785.__file__)
    out["module_version"] = getattr(rfc8785, "__version__", None)
except Exception as exc:
    out["module_error"] = f"{type(exc).__name__}: {exc}"
try:
    d = md.distribution("rfc8785")
    out["dist_version"] = d.version
    out["dist_root"] = os.path.realpath(str(d._path))
    files = sorted(str(f) for f in (d.files or []))
    out["dist_file_count"] = len(files)
except Exception as exc:
    out["dist_error"] = f"{type(exc).__name__}: {exc}"
print(json.dumps(out))
"""


def _selected_env() -> dict:
    """Environment sanitation: nothing ambient may redirect the import or the
    metadata search of the SELECTED installation."""
    env = {k: v for k, v in os.environ.items()
           if k not in ("PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP", "PYTHONUSERBASE",
                        "VIRTUAL_ENV", "PIP_TARGET", "PIP_PREFIX", "__PYVENV_LAUNCHER__")}
    env["PYTHONNOUSERSITE"] = "1"
    return env


def installed_identity(root: Path, timeout: int = 300) -> dict:
    """A5-CP01-R1 (R04): measure the SELECTED installation's actual identity.

    Returns a dict with the probe results and the derived containment facts.
    Raises nothing for a broken install — callers turn the facts into bounded
    causal signatures."""
    root = Path(root)
    py = venv_python(root)
    facts: dict = {"root": str(root), "interpreter": str(py)}
    if not py.is_file():
        facts["fatal"] = f"interpreter absent: {py}"
        return facts
    p = subprocess.run([str(py), "-I", "-c", _IDENTITY_PROBE, str(root)],
                       capture_output=True, text=True, env=_selected_env(), timeout=timeout,
                       cwd=str(root.parent))
    facts["probe_exit"] = p.returncode
    if p.returncode != 0:
        facts["fatal"] = f"identity probe exit={p.returncode}: {p.stderr.strip()[:240]}"
        return facts
    try:
        import json as _json
        facts.update(_json.loads(p.stdout.strip().splitlines()[-1]))
    except Exception as exc:
        facts["fatal"] = f"identity probe output unparsable: {exc}"
        return facts
    # derived containment (resolved, not string-compared against caller input)
    root_real = os.path.realpath(root)
    def contained(key: str) -> bool | None:
        v = facts.get(key)
        if not isinstance(v, str):
            return None
        return os.path.commonpath([v, root_real]) == root_real
    facts["module_contained"] = contained("module_file")
    facts["dist_contained"] = contained("dist_root")
    facts["prefix_contained"] = contained("prefix")
    return facts


def verify_tooling(root: Path, strict: bool = False, node_bin: str | None = None) -> tuple[bool, list[str]]:
    """Verify the tooling root identities. Returns (ok, issues) where ok is
    simply (no issues). `strict` is accepted for caller symmetry: strict
    callers MUST treat ANY issue as failure (this function never softens an
    issue). Issues always carry stable causal signatures."""
    root = Path(root)
    issues: list[str] = []
    spec = TOOLING_SPEC

    expected_version = spec["rfc8785"]["expected_module_version"]
    if not venv_python(root).is_file():
        issues.append(f"{SIG_MISSING_VENV}: {venv_python(root)} absent")
    else:
        facts = installed_identity(root)
        if facts.get("fatal"):
            issues.append(f"{SIG_MISSING_RFC8785}: {facts['fatal']}")
        else:
            # (A) module identity — version
            if facts.get("module_error"):
                issues.append(f"{SIG_MISSING_RFC8785}: import failed: {facts['module_error']}")
            elif facts.get("module_version") != expected_version:
                issues.append(f"{SIG_RFC8785_IDENTITY_MISMATCH}: imported rfc8785 module "
                              f"version {facts.get('module_version')!r} != pinned {expected_version!r}")
            # (B) module identity — SELECTED-INSTALLATION binding
            elif facts.get("module_contained") is not True:
                issues.append(f"{SIG_RFC8785_LOCATION_MISMATCH}: imported module "
                              f"{facts.get('module_file')} resolves OUTSIDE the selected tooling "
                              f"installation {facts.get('root')}")
            # (C) distribution identity — presence, version, ownership
            if facts.get("dist_error"):
                issues.append(f"{SIG_MISSING_DISTRIBUTION}: installed distribution metadata "
                              f"unavailable: {facts['dist_error']} (module identity alone is "
                              "never sufficient)")
            else:
                if facts.get("dist_version") != expected_version:
                    issues.append(f"{SIG_DIST_VERSION_MISMATCH}: installed rfc8785 distribution "
                                  f"version {facts.get('dist_version')!r} != pinned {expected_version!r}")
                elif facts.get("dist_contained") is not True:
                    issues.append(f"{SIG_DIST_LOCATION_MISMATCH}: distribution metadata "
                                  f"{facts.get('dist_root')} does not belong to the selected "
                                  f"tooling installation {facts.get('root')}")
            # (D) interpreter/environment identity of the SELECTED installation
            if facts.get("prefix_contained") is not True:
                issues.append(f"{SIG_MISSING_VENV}: interpreter sys.prefix "
                              f"{facts.get('prefix')!r} is not the selected installation")
            flags = facts.get("flags") or {}
            if not (flags.get("isolated") and flags.get("no_user_site")):
                issues.append(f"{SIG_MISSING_VENV}: identity probe was not run isolated "
                              f"(flags={flags!r}); ambient substitution cannot be excluded")

    cpath = canonicalizer_path(root)
    if not cpath.is_file():
        issues.append(f"{SIG_MISSING_CANONICALIZER}: {cpath} absent")
    else:
        h = _sha256(cpath)
        if h != spec["canonicalizer"]["sha256"] or cpath.stat().st_size != spec["canonicalizer"]["bytes"]:
            issues.append(f"{SIG_CANONICALIZER_HASH_MISMATCH}: {cpath} sha256={h[:16]}... != pinned {spec['canonicalizer']['sha256'][:16]}...")

    node = node_bin if node_bin is not None else shutil.which("node")
    if not node:
        issues.append(f"{SIG_MISSING_NODE}: node executable not found")

    man = root / "tooling-manifest.json"
    if not man.is_file():
        issues.append(f"{SIG_MISSING_MANIFEST}: {man} absent (run provisioning first)")
    else:
        try:
            m = json.loads(man.read_text())
            if m.get("spec", {}).get("rfc8785", {}).get("version") != spec["rfc8785"]["version"]:
                issues.append(f"{SIG_MANIFEST_IDENTITY_MISMATCH}: manifest rfc8785 version != pinned")
            if m.get("spec", {}).get("canonicalizer", {}).get("sha256") != spec["canonicalizer"]["sha256"]:
                issues.append(f"{SIG_MANIFEST_IDENTITY_MISMATCH}: manifest canonicalizer sha256 != pinned")
        except Exception as exc:
            issues.append(f"{SIG_MISSING_MANIFEST}: manifest unparsable: {exc}")

    return (not issues), issues


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--tooling-root", default=os.environ.get("A4_TOOLING_ROOT"))
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--allow-network", action="store_true",
                    help="explicitly authorize the one-time pinned provisioning downloads "
                         "(A5-CP01: post-provisioning conformance never passes this)")
    ap.add_argument("--verify-only", action="store_true")
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--print-spec", action="store_true")
    args = ap.parse_args(argv[1:])
    if args.print_spec:
        print(json.dumps(TOOLING_SPEC, indent=2))
        return 0
    if not args.tooling_root:
        ap.error("--tooling-root (or $A4_TOOLING_ROOT) is required — the root is configurable; nothing hardcodes /tmp")
    root = Path(args.tooling_root)
    if args.verify_only:
        ok, issues = verify_tooling(root, strict=args.strict)
        for i in issues:
            print(f"  ISSUE: {i}")
        print(f"TOOLING {'OK' if ok else 'PROBLEMS'}: {len(issues)} issue(s)" + (" [strict]" if args.strict else ""))
        return 0 if ok else (1 if args.strict else 0)
    return provision(root, force=args.force, allow_network=args.allow_network)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
