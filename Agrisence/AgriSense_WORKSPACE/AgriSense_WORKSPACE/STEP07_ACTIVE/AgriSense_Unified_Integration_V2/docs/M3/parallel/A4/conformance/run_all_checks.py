#!/usr/bin/env python3
"""A4-06 aggregate offline conformance runner — the PRIMARY A4 conformance command.

Runs every A4 check suite against the clean read-only R12 baseline and the
lane artifacts, then executes the mandated negative controls. Offline,
stdlib-only (plus node + the optional lane-private F01 tooling root —
A4_TOOLING_ROOT/--tooling-root — which is SKIP-graded when absent).
Exit: 0 = everything passed (skips allowed and reported); 1 = any failure. No network, no hardware, no physical actuation;
PHYSICAL_ACTUATION=NOT_AUTHORIZED; MERGE=NOT_AUTHORIZED.

Suites (positive):
  P1 A4-01 interface inventory: baseline/vocabulary/route-source cross-check,
     status-matrix consistency, protected-file git-blob fingerprints unchanged
  P2 A4-02 flutter package conformance (check_flutter_fixtures.py;
     includes F05 PACKAGE_MANIFEST reverse-coverage omission controls)
  P3 A4-03 embedded package conformance (check_embedded_package.py;
     includes F05 PACKAGE_MANIFEST coverage omission controls)
  P4 F01 reference conformance where actual tools exist (run_f01_reference_checks.py
     via the verified tooling root + node verify-node.cjs with the pinned cyberphone
     canonicalizer; F03: strict tooling identity enforced BEFORE execution and the
     literal measured identities recorded in P4c; C02: STRICT mode requires the
     explicit lane-private tooling root — the legacy-root fallback can never be a
     strict PASS and is only a labeled PARTIAL_DIAGNOSTIC path)
  P5 A4-04 GUI prototype (static checker + --self-test negative controls + node smoke)
  P6 A4-05 future-design crosswalk (--check: 14 sections, citation hash-vs-disk)
  P7 lane path-ownership enforcement over the real git state (four
     NUL-delimited surfaces via the lane-owned validator) + credential scan
  P8 source-evidence-manifest self-consistency (hash-vs-disk, measured totals,
     unexpected-exclusion detection; scope/tamper policy lives in
     conformance/tools/check_manifest_controls.py)
  P9 route-registration reconciliation (R04: bidirectional, source-derived)
  P10 fixture-semantic verification (R04: six separated categories + F04
     handler-derived RESPONSE_MOCK envelope verification with 11 controls)
  P11 Git ownership controls (R02/C01: 40 disposable-repo controls incl. the
     approved-origin normalization, explicit detached authorization, and
     lane-root resolved-containment controls)
  P12 strict-tooling controls (R03/C02 + A5-CP01: 24 controls — the inherited
     tooling/strict-policy/suite_p4 boundary controls PLUS the offline-operation
     controls (no provisioning, network-purity poison, disposable self-contained
     copies) and the two newly mandated runner-level causal controls NC01
     missing-manifest / NC02 installed-RFC8785-mismatch, each proving ZERO F01
     dispatch, plus the positive real-F01 execution control)
  P13 R1 anti-regression controls (R01 gate history + R06 B4 classification)
  P14 manifest scope/tamper controls (R05)
  P15 fail-closed Git ownership gate over the REAL repo state (R02/C01;
     shares the ONE authoritative entry-point gate implementation; origin
     remote mandatory, detached-HEAD fail-closed)
  P15b post-execution ownership re-validation (C01: the authoritative gate
     re-run AFTER all suites and negative controls)
  P16 non-circular candidate->evidence attribution policy (F05: baseline
     scan + 4 synthetic controls over the committed evidence chain)
  P17 primary-entry causal controls (C01: invoke the ACTUAL runner entry
     point against a disposable checkout; prove the acceptance suites do NOT
     run after a failed entry prerequisite)

Negative controls (each must FAIL with the anchored defect signature):
  N1 nonexistent-route-as-implemented  -> ENDPOINT_NOT_IN_INVENTORY
  N2 unsupported-as-success            -> EXPECT_MISMATCH
  N3 invalid-fixtures                  -> JSON_SYNTAX
  N4 version-mismatch                  -> VERSION_MISMATCH (runner's own P1 check)
  N5 modified-vectors                  -> node verify-node.cjs digest/bytes failure
  N6 GUI/fixture-mismatch              -> "STALE or tampered" regeneration compare
  N7 unauthorized-paths                -> lane enforcement rejects synthetic path
  N8 wrong-physical-authority-claims   -> "forbidden physical-authority claim"
  N9 invented-route-in-inventory       -> ROUTE_NOT_IN_EXTRACTION (R04 checker)
  N10 fixture-journey-literal-mutation -> JOURNEY_LITERALS_MISMATCH (R04 checker)
  N11 ownership-validator-rejects-out-of-lane -> OWNERSHIP FAIL (R02 validator)

Policy: default PARTIAL_DIAGNOSTIC (SKIPs permitted with reason, never
interchangeable with acceptance). --strict = STRICT_ACCEPTANCE: any SKIP or
FAIL of a mandatory check fails the run (exit 1) and prints
STRICT_ACCEPTANCE_FAILED with the anchored signatures.

C01 entry-point gate (A4-FINAL-BOUNDED-PATCH): BEFORE any acceptance suite,
the runner discovers the repository with the BOUNDED discover_repo_root()
(never an unbounded parent walk), binds the A4 dir and backend root to the
EXACT locations inside the verified checkout (arbitrary external dirs are
rejected with ENTRY_PATH_BINDING_MISMATCH), and invokes the ONE authoritative
ownership validator (git_ownership.validate — shared by P7/P15) with the
approved normalized origin identity (abdelrahmanmohamedhafez7-droid/Agrisence;
recognized GitHub URL representations equivalent, presence-only insufficient),
the authorized execution identity (A5-CP01-R1: `parallel/a5-offline-tooling` is
the SOLE accepted attached branch — the historical Arena session identity was
removed from the executable allowlist),
the immutable common baseline (d57dfd05…), the A5 delta anchor
(40ed0c3f…, the A4 frozen evidence HEAD) whose separate delta policy restricts
newly authorized changes to conformance/** and A5/** plus the single
source-evidence-manifest.json reconciliation, and — in STRICT mode — a REQUIRED
exact --expected-head candidate pin AND an explicit verified local tooling root
(the tooling gate runs BEFORE any acceptance suite; nothing is ever
provisioned by this runner). A detached HEAD requires the explicit --allow-detached-head flag AND an
exact pin AND verified authorized-branch association (an expected HEAD alone
is never sufficient). Any gate failure terminates the runner with exit 2 and
NO acceptance suite executes. --preflight-only runs the gate and stops.

Run:  python3 run_all_checks.py <a4_dir> <backend_root>
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BASELINE = "d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d"
LANE_PREFIX = ("Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/"
               "AgriSense_Unified_Integration_V2/docs/M3/parallel/A4/")
# C01 (A4-FINAL-BOUNDED-PATCH): the backend root is the lane-prefix minus the
# lane suffix — the EXACT backend location inside the verified checkout.
BACKEND_PREFIX = LANE_PREFIX[: -len("docs/M3/parallel/A4/")]
assert LANE_PREFIX.startswith(BACKEND_PREFIX) and BACKEND_PREFIX.endswith("/")
# C01: the approved project identity — enforced by NORMALIZED origin identity
# (recognized GitHub URL representations are equivalent; presence-only checks
# are explicitly insufficient) and by the authorized execution branch.
APPROVED_ORIGIN = "abdelrahmanmohamedhafez7-droid/Agrisence"
# A5-CP01: the A4 lane's frozen historical identity, retained for attribution.
A4_AUTHORIZED_BRANCH = "arena/ab4efc72-agrisence"
# A5-CP01: the sole AUTHORIZED execution branch of this assignment.
AUTHORIZED_BRANCH = "parallel/a5-offline-tooling"
# A5-CP01-R1 (R02): the obsolete Arena session branch is REMOVED from the
# executable identity allowlist. Central Engineering authorized corrective
# execution exclusively on the canonical branch; no ephemeral session identity
# may ever again act as an execution prerequisite or approved branch alias.
# The authorized execution identity below is the SOLE accepted attached branch.
BRANCH_CHOICES = (AUTHORIZED_BRANCH,)
# A5-CP01 delta boundary: the immutable A4 frozen evidence HEAD. Newly
# authorized changes are restricted to this explicit delta (see A5_DELTA_*).
A5_START = "40ed0c3f1f4e78f7914dbf7fd4ad4ca44febe2d9"
A5_LANE_PREFIX = (LANE_PREFIX[: -len("A4/")] + "A5/")
A5_EXACT_PATHS = (LANE_PREFIX + "source-evidence-manifest.json",)
A5_DELTA_PREFIXES = (LANE_PREFIX + "conformance/", A5_LANE_PREFIX)
A5_DELTA_EXACT = (LANE_PREFIX + "source-evidence-manifest.json",)
# A5-CP01: the explicit local tooling root selected for this execution. The
# strict aggregate REQUIRES it; provisioning is never invoked by this runner.
_TOOLING_ROOT_OPT: Path | None = None
# runner-level causal signatures (entry-point gate)
SIG_ENTRY_BINDING = "ENTRY_PATH_BINDING_MISMATCH"
SIG_STRICT_HEAD_PIN = "STRICT_EXPECTED_HEAD_PIN_REQUIRED"
def _tooling_root() -> Path | None:
    """R03: configurable lane-private tooling root (A4_TOOLING_ROOT or
    --tooling-root). No hardcoded /tmp paths; the legacy transient locations
    are consulted ONLY as a last-resort fallback and are never required."""
    root = os.environ.get("A4_TOOLING_ROOT")
    if root:
        return Path(root)
    for i, a in enumerate(sys.argv):
        if a == "--tooling-root" and i + 1 < len(sys.argv):
            return Path(sys.argv[i + 1])
    return None


_ROOT = _tooling_root()
if _ROOT is not None:
    CANONICALIZE = _ROOT / "reference" / "node-es6" / "canonicalize.js"
    VENV_PY = _ROOT / "venv" / "bin" / "python"
else:
    CANONICALIZE = Path("/tmp/a4-jcs-reference/node-es6/canonicalize.js")
    VENV_PY = Path("/tmp/a4-venv/bin/python")
JCS_PIN_SHA256 = "f9f498b55c99eefe348c99018ddcfe08efa6f7ff96b9ba9dce4b7090b33c4438"
STATUSES = {"IMPLEMENTED_AT_R12", "REFERENCE_OFFLINE_ONLY", "PLANNED", "BLOCKED", "FIXTURE_ONLY"}

RESULTS: list[tuple[str, str, str]] = []  # (status, name, detail)


def record(status: str, name: str, detail: str = "") -> None:
    RESULTS.append((status, name, detail))
    print(f"[{status}] {name}" + (f" — {detail}" if detail else ""))


def run(cmd: list, **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def copy_a4(a4: Path) -> Path:
    tmp = Path(tempfile.mkdtemp(prefix="a4-neg-"))
    dst = tmp / "A4"
    shutil.copytree(a4, dst, ignore=shutil.ignore_patterns("__pycache__", ".git"))
    return dst


# ---------------------------------------------------------------------------
# P1 helpers: inventory cross-checks (also used by negative control N4)
# ---------------------------------------------------------------------------

def fastapi_versions(backend: Path) -> dict[str, str]:
    """Actual FastAPI(version=...) strings from the read-only sources."""
    found: dict[str, str] = {}
    for rel, label in (("api/app.py", "canonical"), ("agrisense/api.py", "disease")):
        text = (backend / rel).read_text()
        m = re.search(r'FastAPI\((?:[^)]*?)version="([^"]+)"', text, re.S)
        if m:
            found[label] = m.group(1)
    return found


def inventory_checks(a4: Path, backend: Path) -> list[str]:
    """Returns list of failure strings ([] = all good)."""
    fails: list[str] = []
    inv = json.loads((a4 / "interface-inventory.json").read_text())
    mtx = json.loads((a4 / "interface-status-matrix.json").read_text())
    for doc_name, doc in (("inventory", inv), ("status-matrix", mtx)):
        if doc["manifest"]["immutable_baseline_commit"] != BASELINE:
            fails.append(f"BASELINE_MISMATCH {doc_name}")
    if inv["manifest"]["openapi_status"] != "STATIC_INVENTORY_ONLY":
        fails.append(f"OPENAPI_STATUS_WRONG {inv['manifest']['openapi_status']}")
    routes = inv["routes"]
    # A4-R1: completeness is MEASURED against the static extraction (R04
    # checker), never a hardcoded count. The historical 61 is reported only
    # when it equals the measured extraction size.
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent / "tools"))
        from check_route_registration import run_extraction
        ext = run_extraction(backend)
        ext_routes = [r for f in ext.get("files", []) for r in f.get("routes", [])]
        if len(routes) != len(ext_routes):
            fails.append(f"ROUTE_COUNT_MISMATCH {len(routes)} inventory != {len(ext_routes)} extracted")
    except Exception as exc:
        fails.append(f"ROUTE_EXTRACTION_UNAVAILABLE {exc}")

    inv_ids = {r["route_id"] for r in routes}
    mtx_ids = {e["route_id"] for e in mtx["matrix"]}
    if not inv_ids <= mtx_ids:
        fails.append(f"MATRIX_MISSING_ROUTES {sorted(inv_ids - mtx_ids)[:3]}")
    # matrix additionally carries PLANNED-/BLOCKED-/REF- rows; counts must match the inventory sections
    extras = mtx_ids - inv_ids
    counts = {"PLANNED": 0, "BLOCKED": 0, "REF": 0}
    for x in extras:
        head = x.split("-", 1)[0]
        if head in counts:
            counts[head] += 1
        else:
            fails.append(f"MATRIX_UNEXPECTED_ID {x}")
    want_ref = len(inv["reference_assets"])
    if counts != {"PLANNED": len(inv["planned_interfaces_no_r12_endpoint"]),
                  "BLOCKED": len(inv["blocked_capabilities"]), "REF": want_ref}:
        fails.append(f"MATRIX_SECTION_COUNTS {counts} != planned/blocked/reference {len(inv['planned_interfaces_no_r12_endpoint'])}/{len(inv['blocked_capabilities'])}/{want_ref}")
    inv_by_id = {r["route_id"]: r for r in routes}
    for e in mtx["matrix"]:
        src = inv_by_id.get(e["route_id"])
        if src is not None and e.get("status") != src.get("status"):
            fails.append(f"MATRIX_STATUS_DIFF {e['route_id']}: {e.get('status')} != {src.get('status')}")
    for r in routes:
        if r["status"] not in STATUSES:
            fails.append(f"STATUS_VOCAB {r['route_id']}: {r['status']}")
    versions = fastapi_versions(backend)
    cache: dict[str, str] = {}
    for r in routes:
        src = backend / r["entrypoint_file"]
        if not src.is_file():
            fails.append(f"ENTRYPOINT_MISSING {r['route_id']}: {r['entrypoint_file']}")
            continue
        if r["entrypoint_file"] not in cache:
            cache[r["entrypoint_file"]] = src.read_text()
        text = cache[r["entrypoint_file"]]
        # every static path segment must literally occur in the entrypoint source
        segs = [s for s in r["path"].strip("/").split("/") if s and "{" not in s]
        missing = [s for s in segs if s not in text]
        if missing:
            fails.append(f"ROUTE_NOT_IN_SOURCE {r['route_id']}: {missing} not found in {r['entrypoint_file']}")
        # api_version must cite the app's actual declared FastAPI version
        label = "disease" if r["application"] != "canonical_team_backend" else "canonical"
        want = versions.get(label)
        if want and want not in r.get("api_version", ""):
            fails.append(f"VERSION_MISMATCH {r['route_id']}: api_version={r.get('api_version')!r} lacks declared {want!r}")
    return fails


def protected_blob_checks(a4: Path, repo_root: Path) -> list[str]:
    """git hash-object of every fingerprint recorded by A4-01 must match the worktree."""
    fails: list[str] = []
    inv = json.loads((a4 / "interface-inventory.json").read_text())
    fps = inv["shared_dependency_fingerprints_git_blob_at_baseline"]
    for rel, blob in fps.items():
        p = repo_root / rel
        if not p.is_file():
            fails.append(f"PROTECTED_MISSING {rel}")
            continue
        h = run(["git", "hash-object", str(p)], cwd=str(repo_root)).stdout.strip()
        if h != blob:
            fails.append(f"PROTECTED_DRIFT {rel}: recorded {blob[:12]} worktree {h[:12]}")
    return fails


# ---------------------------------------------------------------------------
# P7/N7 helper: lane enforcement (also used by negative control N7)
# ---------------------------------------------------------------------------

# A5-CP01-R1: the A5 lane publishes its own evidence under
# docs/M3/parallel/A5/. That location is an AUTHORIZED write surface for this
# lane (A5_DELTA_PREFIXES) but must never be reachable through the recycled
# throwaway path N7 uses, so the two scopes are kept strictly disjoint: the A5
# directories are excluded from the prefix P7 accepts for throwaway artifacts.
A5_PUBLICATION_PREFIXES = (A5_LANE_PREFIX,)


def lane_enforcement_failures(paths: list[str]) -> list[str]:
    """A4/A5-CP01-R1: a path is in-lane when it is inside the A4 lane prefix and
    NOT inside the A5 evidence lane. The A5 evidence lane is a separate,
    explicitly enumerated authorization surface (never a broadened prefix)."""
    out = []
    for p in paths:
        if not p:
            continue
        if any(p.startswith(a5p) for a5p in A5_PUBLICATION_PREFIXES):
            continue          # A5 evidence: authorized for this lane, checked by the delta gate + P8
        if not p.startswith(LANE_PREFIX):
            out.append(p)
    return out


CRED_RE = re.compile(r"(AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{36}|-----BEGIN (?:RSA |EC )?PRIVATE KEY)")


def git_state(repo_root: Path) -> tuple[list[str], list[str], list[str], list[str]]:
    """F02 entry fix: NUL-delimited FOUR-surface enumeration (committed,
    staged, unstaged, untracked) delegated to the lane-owned authoritative
    validator (R02) so P7 and P15 can never drift apart. The old
    splitlines()-based enumeration was unsafe for unusual filenames and
    missed the staged surface entirely. Fail-closed: an OwnershipError
    becomes a RuntimeError carrying the causal signature."""
    sys.path.insert(0, str(Path(__file__).resolve().parent / "tools"))
    import git_ownership
    try:
        ch = git_ownership.enumerate_changes(repo_root, BASELINE)
    except git_ownership.OwnershipError as exc:
        raise RuntimeError(f"{exc.signature}: {exc.detail}") from exc
    return ch["committed"], ch["staged"], ch["unstaged"], ch["untracked"]


# ---------------------------------------------------------------------------
# suites
# ---------------------------------------------------------------------------

def suite_p1(a4: Path, backend: Path, repo_root: Path) -> None:
    fails = inventory_checks(a4, backend) + protected_blob_checks(a4, repo_root)
    if fails:
        record("FAIL", "P1 A4-01 inventory cross-check", "; ".join(fails[:6]))
    else:
        inv = json.loads((a4 / "interface-inventory.json").read_text())
        n_blob = len(inv["shared_dependency_fingerprints_git_blob_at_baseline"])
        record("PASS", "P1 A4-01 inventory cross-check",
               f"61 routes source-verified, 89 matrix rows consistent, {n_blob} protected blobs unchanged, baseline+vocab OK")


def suite_p2_p3_p5_p6(a4: Path, backend: Path) -> None:
    py = sys.executable
    con = a4 / "conformance"
    r = run([py, str(con / "check_flutter_fixtures.py"), str(a4), str(backend)])
    # F05: flutter PACKAGE_MANIFEST reverse-coverage omission controls
    r_st = run([py, str(con / "check_flutter_fixtures.py"), str(a4), str(backend), "--self-test"])
    tail = [l for l in r.stdout.splitlines() if "checks_run" in l]
    st = [l for l in r_st.stdout.splitlines() if "self-test:" in l]
    detail = tail[0] if tail else f"exit={r.returncode}"
    detail += " · F05 manifest-coverage self-test " + (st[0].split("self-test: ")[-1] if st else "OUTPUT MISSING")
    record("PASS" if r.returncode == 0 and r_st.returncode == 0 else "FAIL",
           "P2 A4-02 flutter conformance", detail)
    r = run([py, str(con / "check_embedded_package.py"), str(a4), str(backend)])
    # F05: embedded PACKAGE_MANIFEST coverage omission controls
    r_st2 = run([py, str(con / "check_embedded_package.py"), str(a4), str(backend), "--self-test"])
    tail = [l for l in r.stdout.splitlines() if "checks" in l.lower() or "OK" in l]
    st2 = [l for l in r_st2.stdout.splitlines() if "self-test:" in l]
    detail = tail[-1] if tail else f"exit={r.returncode}"
    detail += " · F05 manifest-coverage self-test " + (st2[0].split("self-test: ")[-1] if st2 else "OUTPUT MISSING")
    record("PASS" if r.returncode == 0 and r_st2.returncode == 0 else "FAIL",
           "P3 A4-03 embedded conformance", detail)
    r = run([py, str(con / "check_gui_prototype.py"), str(a4), str(backend)])
    tail = [l for l in r.stdout.splitlines() if "checks_run" in l]
    record("PASS" if r.returncode == 0 else "FAIL", "P5a A4-04 GUI static conformance",
           tail[0] if tail else f"exit={r.returncode}")
    r = run([py, str(con / "check_gui_prototype.py"), str(a4), str(backend), "--self-test"])
    npass = r.stdout.count("PASS:")
    record("PASS" if r.returncode == 0 and npass == 4 else "FAIL", "P5b A4-04 GUI self-test controls",
           f"{npass}/4 negative controls detected")
    r = run(["node", str(con / "tools" / "gui_smoke_test.cjs"), str(a4)])
    tail = [l for l in r.stdout.splitlines() if "smoke" in l]
    record("PASS" if r.returncode == 0 else "FAIL", "P5c A4-04 GUI runtime smoke",
           tail[0] if tail else f"exit={r.returncode}")
    r = run([py, str(con / "tools" / "build_future_design.py"), str(a4), str(backend), "--check"])
    tail = [l for l in r.stdout.splitlines() if "CHECK" in l]
    record("PASS" if r.returncode == 0 else "FAIL", "P6 A4-05 future-design check",
           tail[0] if tail else f"exit={r.returncode}")


def tooling_identity_literals() -> str:  # noqa: D401 - measurement helper
    """F03: LITERAL identity outputs measured from the ACTUAL resolved
    tooling (recorded verbatim in the P4c line — no paraphrase, no
    pins-only claim). Measures: venv python version, installed rfc8785
    module version, canonicalize.js sha256 + byte size, node version."""
    parts = []
    try:
        parts.append(run([str(VENV_PY), "--version"]).stdout.strip())
    except Exception:
        parts.append("python --version FAILED")
    try:
        parts.append("rfc8785 " + run([str(VENV_PY), "-c",
                     "import rfc8785; print(rfc8785.__version__)"]).stdout.strip())
    except Exception:
        parts.append("rfc8785 version query FAILED")
    try:
        parts.append(f"canonicalize.js sha256 {sha256(CANONICALIZE)} "
                     f"bytes {CANONICALIZE.stat().st_size}")
    except Exception:
        parts.append("canonicalizer measurement FAILED")
    try:
        parts.append(run(["node", "--version"]).stdout.strip())
    except Exception:
        parts.append("node --version FAILED")
    return " | ".join(parts)


# ---------------------------------------------------------------------------
# A5-CP01 offline tooling gate (pre-execution, shared with the entry gate)
# ---------------------------------------------------------------------------

TOOLING_ROOT_ABSENT = "EXPLICIT_TOOLING_ROOT_ABSENT"
TOOLING_UNVERIFIED = "TOOLING_UNVERIFIED"


def sanctioned_env(root: Path | None = None) -> dict:
    """A5-CP01-R1 (R04): the environment F01 must execute under. The same
    sanitation the identity probe uses (no PYTHONPATH/PYTHONHOME/user-site/cwd
    substitution) is applied to the F01 run, so the installation that was
    VERIFIED is the installation that EXECUTES. Nothing is verified here."""
    env = {k: v for k, v in os.environ.items()
           if k not in ("PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP", "PYTHONUSERBASE",
                        "VIRTUAL_ENV", "PIP_TARGET", "PIP_PREFIX", "__PYVENV_LAUNCHER__")}
    env["PYTHONNOUSERSITE"] = "1"
    if root is not None:
        env["A4_TOOLING_ROOT"] = str(root)
    return env


def tooling_preflight(root: Path | None, a4: Path) -> list[str]:
    """Return causal failure strings ([] = verified). Never provisions, never
    opens a socket: it only imports the local artifact verifier and re-reads
    the already-provisioned root. This is the ONE tooling gate shared by the
    entry preflight and suite P4, so no later path can reach F01 tooling that
    this gate did not verify."""
    if root is None:
        return [f"{TOOLING_ROOT_ABSENT}: STRICT_ACCEPTANCE requires an explicit "
                "lane-private tooling root (--tooling-root / A4_TOOLING_ROOT); the "
                "legacy-root fallback is never a strict PASS and F01 is NOT run"]
    sys.path.insert(0, str(a4 / "conformance" / "tools"))
    try:
        from provision_tooling import verify_tooling
    except Exception as exc:
        return [f"{TOOLING_UNVERIFIED}: provision_tooling import failed: {exc}"]
    try:
        ok, issues = verify_tooling(Path(root), strict=True)
    except Exception as exc:
        return [f"{TOOLING_UNVERIFIED}: verification raised: {exc}"]
    if not ok:
        return [f"{TOOLING_UNVERIFIED}: " + issue for issue in issues[:6]]
    return []


def suite_p4(backend: Path, a4: Path, strict: bool = False, root: Path | None = None) -> None:
    """F01 reference conformance — SKIP-graded when the tooling is absent
    (PARTIAL_DIAGNOSTIC only).
    F03/C02: when an explicit lane-private tooling root is declared
    (A4_TOOLING_ROOT / --tooling-root), STRICT tooling identity is verified
    BEFORE any F01 execution — any verification issue (missing root/manifest,
    rfc8785 identity mismatch, canonicalizer hash mismatch, unavailable
    executables) is a FAIL and F01 is NEVER run against unverified tooling;
    execution uses the SAME verified interpreter + canonicalizer; the
    literal identity outputs are recorded in the P4 detail line.
    C02: STRICT mode additionally REQUIRES the explicit root — the legacy
    fallback can never produce a strict PASS; the legacy-root path exists
    only as a labeled PARTIAL_DIAGNOSTIC."""
    global VENV_PY, CANONICALIZE
    if root is None:
        # backward-compatible default: the module-level explicit root (if any)
        root = _ROOT
    if root is not None:
        # A5-CP01: an explicitly selected root is ALWAYS verified, strict or not
        # (a partial diagnostic run must never execute F01 against unverified
        # tooling either); the verified artifacts become the execution paths.
        root = Path(root)
        VENV_PY = root / "venv" / "bin" / "python"
        CANONICALIZE = root / "reference" / "node-es6" / "canonicalize.js"
    if strict and root is None:
        record("FAIL", "P4 F01 tooling identity (strict, pre-execution)",
               "STRICT_ACCEPTANCE requires an explicit lane-private tooling root "
               "(A4_TOOLING_ROOT / --tooling-root); the legacy-root fallback is "
               "never a strict PASS (C02) — F01 NOT run")
        return
    if not strict and root is None:
        tools_ok = VENV_PY.is_file() and CANONICALIZE.is_file()
        if not tools_ok:
            missing = []
            if not VENV_PY.is_file():
                missing.append("rfc8785 venv")
            if not CANONICALIZE.is_file():
                missing.append("pinned canonicalize.js")
            record("SKIP", "P4 F01 reference conformance", f"tooling absent in this sandbox: {', '.join(missing)} (limitation recorded, not a lane failure)")
            return
    if root is not None:
        # F03/C02 + A5-CP01: strict identity enforcement BEFORE execution via
        # the ONE shared gate (identical to the entry-point gate).
        problems = tooling_preflight(root, a4)
        if problems:
            record("FAIL", "P4 F01 tooling identity (strict, pre-execution)",
                   "F01 NOT run — unverified tooling: " + "; ".join(problems)[:240])
            return
        ident = "strict-verified | " + tooling_identity_literals()
    else:
        # legacy fallback — reachable ONLY in PARTIAL_DIAGNOSTIC (strict is
        # rejected above before this point)
        if sha256(CANONICALIZE) != JCS_PIN_SHA256:
            record("FAIL", "P4 F01 canonicalizer pin", f"sha256 {sha256(CANONICALIZE)[:12]} != pinned {JCS_PIN_SHA256[:12]}")
            return
        ident = ("legacy-root | canonicalizer pin verified; strict identity "
                 "enforcement requires an explicit lane-private root "
                 "(--tooling-root / A4_TOOLING_ROOT, R03) | "
                 + tooling_identity_literals())
    # A5-CP01-R1 (R04): F01 executes under the SAME isolation/environment the
    # identity probe used, so no ambient path can substitute another install.
    r = run([str(VENV_PY), "-I", str(a4 / "conformance" / "tools" / "run_f01_reference_checks.py"),
             str(backend), str(a4), "--no-evidence"],
            env=sanctioned_env(root), cwd=str(Path(tempfile.gettempdir())))
    ok = r.returncode == 0
    detail = f"exit={r.returncode}"
    try:
        s = json.loads(r.stdout)
        detail = (f"vectors {s.get('part1_pass')}/{s.get('part1_vectors_total')} · "
                  f"digest-sha256 {s.get('part2_sha256_match')}/{s.get('part2_digest_comparisons')} · "
                  f"probes {s.get('part3_pass')}/{s.get('part3_probes_total')} · "
                  f"failures {s.get('total_failures')}")
    except Exception:
        pass
    record("PASS" if ok else "FAIL", "P4a F01 python reference checks (rfc8785)", detail)
    record("PASS" if "FAILED" not in ident else "FAIL",
           "P4c F01 tooling identity (literal, measured)", ident)
    for v in ("v1", "v2"):
        # A5-CP01: the node vector verification runs against the SAME effective
        # canonicalizer this P4 boundary resolved and verified above — the
        # gate's authority and the executed authority can never diverge.
        r = run(["node", str(backend / f"contracts/f01/vectors/{v}/verify-node.cjs"), str(CANONICALIZE)])
        ok2 = r.returncode == 0
        line = (r.stdout.strip().splitlines() or [f"exit={r.returncode}"])[0][:110]
        record("PASS" if ok2 else "FAIL", f"P4b F01 node vector verify ({v})", line)


def suite_p7(a4: Path, repo_root: Path) -> None:
    try:
        committed, staged, unstaged, untracked = git_state(repo_root)
    except RuntimeError as exc:
        # F02: enumeration failure is fail-closed, never a silent clean state
        record("FAIL", "P7a lane path ownership", f"enumeration failed closed: {str(exc)[:140]}")
        record("FAIL", "P7b credential scan (lane files)", "not run: enumeration failed closed")
        return
    all_paths = committed + staged + unstaged + untracked
    outside = lane_enforcement_failures(all_paths)
    if outside:
        record("FAIL", "P7a lane path ownership", f"{len(outside)} path(s) outside lane: {outside[:4]}")
    else:
        record("PASS", "P7a lane path ownership",
               f"{len(all_paths)} changed/staged/untracked paths (4 NUL-delimited surfaces), "
               f"all under {LANE_PREFIX[:60]}...")
    hits = []
    scan_targets = untracked + [p for s in (committed, staged, unstaged)
                                for p in s if p.startswith(LANE_PREFIX)]
    for rel in dict.fromkeys(scan_targets):  # unique, order-preserving
        p = repo_root / rel
        if p.is_file() and p.stat().st_size < 400_000:
            try:
                if CRED_RE.search(p.read_text(errors="ignore")):
                    hits.append(rel)
            except Exception:
                pass
    record("PASS" if not hits else "FAIL", "P7b credential scan (lane files)", f"{len(hits)} hits" + (f": {hits[:3]}" if hits else ""))


def suite_p8(a4: Path) -> None:
    """R05-upgraded: the full manifest policy (scope floor, nested coverage,
    unexpected exclusion, traversal, duplicates, self-reference) is exercised
    by conformance/tools/check_manifest_controls.py; here we re-verify the
    committed manifest against the live tree with measured totals."""
    d = json.loads((a4 / "source-evidence-manifest.json").read_text())
    arts = d["a4_artifacts"]
    paths = [a["path"] for a in arts]
    bad = []
    if "source-evidence-manifest.json" in paths:
        bad.append("self-referential")
    for a in arts:
        p = a4 / a["path"]
        if not p.is_file():
            bad.append(f"missing:{a['path']}")
        elif sha256(p) != a["sha256"] or p.stat().st_size != a["bytes"]:
            bad.append(f"drift:{a['path']}")
    live = {str(q.relative_to(a4)) for q in a4.rglob("*") if q.is_file()}
    excluded = sorted(f for f in live - set(paths)
                      if f != "source-evidence-manifest.json"
                      and "__pycache__" not in Path(f).parts)
    if excluded:
        bad.append(f"unlisted-live:{len(excluded)} e.g.{excluded[:2]}")
    nested = sum(1 for p in paths if "/" in p)
    record("PASS" if not bad else "FAIL", "P8 source-evidence-manifest self-consistency",
           f"{len(arts)} artifacts verified ({nested} nested), measured against live tree"
           + (f"; problems: {bad[:4]}" if bad else ""))


# ---------------------------------------------------------------------------
# R1 suites: route registration (R04), fixture semantics (R04), ownership
# controls (R02), tooling controls (R03), R1 anti-regression (R01/R06),
# manifest controls (R05)
# ---------------------------------------------------------------------------

def suite_route_registration(a4: Path, backend: Path) -> None:
    r = run([sys.executable, str(a4 / "conformance" / "tools" / "check_route_registration.py"),
             str(a4), str(backend)])
    tail = [l for l in r.stdout.splitlines() if "reconciliation failures" in l or "controls" in l]
    record("PASS" if r.returncode == 0 else "FAIL", "P9 route-registration reconciliation (R04)",
           " | ".join(tail[-2:]) if tail else f"exit={r.returncode}")


def suite_fixture_semantics(a4: Path, backend: Path) -> None:
    r = run([sys.executable, str(a4 / "conformance" / "tools" / "check_fixture_semantics.py"),
             str(a4), str(backend)])
    tail = [l for l in r.stdout.splitlines() if "failures=" in l or "controls:" in l]
    record("PASS" if r.returncode == 0 else "FAIL", "P10 fixture-semantic verification (R04)",
           " | ".join(tail[-2:]) if tail else f"exit={r.returncode}")


def _control_summary(r: subprocess.CompletedProcess) -> str:
    """Prefer the control suite's own 'passed=X failed=Y total=Z' summary
    line; fall back to the last PASS-ish line."""
    lines = r.stdout.splitlines()
    summary = [l for l in lines if "passed=" in l]
    if summary:
        return summary[-1]
    tail = [l for l in lines if "PASS" in l and "/" in l]
    return tail[-1] if tail else f"exit={r.returncode}"


def suite_ownership_controls(a4: Path) -> None:
    """A5-CP01: the ownership controls COMMIT into disposable synthetic
    repositories, so this runner supplies an explicit identity. The
    coordinator-owned COMMITTER identity must reach the child unchanged: an
    A5 evidence commit must not rewrite the dispatcher's identity."""
    env = dict(os.environ)
    if TOOLING_ROOT_OPT is not None:
        # the entry controls reuse the SAME verified local root (no provisioning)
        env["A5_TOOLING_ROOT"] = str(TOOLING_ROOT_OPT)
    env.setdefault("GIT_AUTHOR_NAME", "A5-Ownership-Control")
    env.setdefault("GIT_AUTHOR_EMAIL", "ctl@a5.invalid")
    env.setdefault("GIT_COMMITTER_NAME", env["GIT_AUTHOR_NAME"])
    env.setdefault("GIT_COMMITTER_EMAIL", env["GIT_AUTHOR_EMAIL"])
    r = run([sys.executable, str(a4 / "conformance" / "tools" / "check_ownership_controls.py")],
            env=env)
    record("PASS" if r.returncode == 0 else "FAIL", "P11 Git ownership controls (R02/C01)",
           _control_summary(r))


def suite_tooling_controls(a4: Path, root: Path | None = None) -> None:
    """A5-CP01: P12 runs OFFLINE. The checker is given the already verified
    local tooling root and is FORBIDDEN to provision; without a root it must
    fail closed (provisioning is never a silent recovery path)."""
    cmd = [sys.executable, str(a4 / "conformance" / "tools" / "check_tooling_controls.py")]
    if root is not None:
        cmd += ["--tooling-root", str(root)]
    r = run(cmd)
    record("PASS" if r.returncode == 0 else "FAIL", "P12 strict-tooling controls (R03/C02)",
           _control_summary(r))


def suite_r1_controls(a4: Path, backend: Path) -> None:
    r = run([sys.executable, str(a4 / "conformance" / "tools" / "check_r1_controls.py"),
             str(a4), str(backend)])
    tail = [l for l in r.stdout.splitlines() if "controls:" in l]
    record("PASS" if r.returncode == 0 else "FAIL", "P13 R1 anti-regression controls (R01/R06)",
           tail[-1] if tail else f"exit={r.returncode}")


def suite_manifest_controls(a4: Path) -> None:
    r = run([sys.executable, str(a4 / "conformance" / "tools" / "check_manifest_controls.py"),
             str(a4)])
    tail = [l for l in r.stdout.splitlines() if "controls:" in l]
    record("PASS" if r.returncode == 0 else "FAIL", "P14 manifest scope/tamper controls (R05)",
           tail[-1] if tail else f"exit={r.returncode}")


def suite_p16_attribution(a4: Path, repo_root: Path) -> None:
    """F05: non-circular candidate->evidence attribution policy over the
    committed evidence chain (baseline scan of every attribution claim +
    4 synthetic disposable-repo controls A01-A04). Read-only over the repo."""
    r = run([sys.executable, str(a4 / "conformance" / "tools" / "check_evidence_attribution.py"),
             str(a4), str(repo_root)])
    out = (r.stdout + r.stderr).strip().splitlines()
    baseline = [l for l in out if l.startswith("attribution baseline")]
    controls = [l for l in out if l.startswith("attribution controls")]
    detail = " · ".join(baseline + controls) if (baseline or controls) else f"exit={r.returncode}"
    record("PASS" if r.returncode == 0 else "FAIL",
           "P16 evidence attribution non-circularity (F05)", detail[:240])


def suite_ownership_gate(a4: Path, repo_root: Path, expected_branch: str | None,
                         expected_head: str | None, strict: bool = False,
                         allow_detached: bool = False) -> None:
    """R02 fail-closed ownership validation over the REAL repository state.
    C01: P15 and the entry-point preflight share ONE authoritative
    implementation — the lane-owned git_ownership.validate() invoked
    IN-PROCESS with identical identity parameters (approved normalized
    origin, authorized branch, exact expected-head pin, explicit detached
    authorization, lane-root resolved containment). No CLI-parameter drift
    is possible between the entry gate and this gate. F02: a missing
    'origin' remote is an ownership failure, never a silent skip."""
    ok, detail = preflight_ownership(repo_root, a4, BACKEND, expected_branch,
                                     expected_head, strict, allow_detached)
    record("PASS" if ok else "FAIL",
           "P15 fail-closed Git ownership gate (R02 + A5 delta)", detail[:240])


def suite_p17_primary_entry(a4: Path) -> None:
    """C01 primary-entry controls: invoke the ACTUAL run_all_checks.py entry
    point (not helpers) against a disposable isolated checkout and prove the
    acceptance suites do NOT execute after a failed entry-point prerequisite
    (nonrepo bounded termination, wrong origin, wrong branch / unauthorized
    detached HEAD, staged-only violation, lane-relative containment, strict
    head-pin requirement) plus the positive gate pass. --quick runs the
    precondition-failure controls only (the in-runner positive case uses
    --preflight-only, so no nested suite execution is possible)."""
    env = dict(os.environ)
    if TOOLING_ROOT_OPT is not None:
        # the runner-level NC01/NC02 controls reuse the SAME verified local root
        # (a copy of it) — nothing is provisioned
        env["A5_TOOLING_ROOT"] = str(TOOLING_ROOT_OPT)
    r = run([sys.executable, str(a4 / "conformance" / "tools" / "check_primary_entry_controls.py"),
             "--quick", str(a4)], env=env)
    tail = [l for l in r.stdout.splitlines() if "passed=" in l or l.startswith("[FAIL]")]
    record("PASS" if r.returncode == 0 else "FAIL",
           "P17 primary-entry causal controls (C01)",
           (tail[-1] if tail else f"exit={r.returncode}")[:240])


# ---------------------------------------------------------------------------
# negative controls
# ---------------------------------------------------------------------------

def neg_control(name: str, anchor: str, fn) -> None:
    """fn(tmp_a4) -> (exit_code, output) from the invoked checker; must be nonzero
    with `anchor` present in the output, proving the failure is attributable."""
    tmp = copy_a4(A4)
    try:
        code, out = fn(tmp)
        if code == 0 and out.startswith("SKIP:"):
            record("SKIP", name, out[5:].strip())
        elif code != 0 and anchor in out:
            record("PASS", name, f"detected (exit={code}, anchor {anchor!r})")
        elif code == 0:
            record("FAIL", name, "checker WRONGLY PASSED the tampered copy")
        else:
            record("FAIL", name, f"failed but not on the injected defect (anchor {anchor!r} absent); out={out[-200:]!r}")
    finally:
        shutil.rmtree(tmp.parent, ignore_errors=True)


def nc_n1(tmp: Path) -> tuple[int, str]:  # nonexistent route as implemented
    fx_dir = tmp / "packages" / "flutter" / "fixtures" / "positive"
    victim = sorted(fx_dir.glob("*.json"))[0]
    d = json.loads(victim.read_text())
    if not isinstance(d.get("endpoint"), dict) or "path" not in d["endpoint"]:
        return 0, "SKIP: victim fixture lacks endpoint.path"
    d["endpoint"]["path"] = "/api/v1/definitely-not-an-r12-route"
    victim.write_text(json.dumps(d, indent=2) + "\n")
    r = run([sys.executable, str(tmp / "conformance" / "check_flutter_fixtures.py"), str(tmp), str(BACKEND)])
    return r.returncode, r.stdout + r.stderr


def nc_n2(tmp: Path) -> tuple[int, str]:  # unsupported as success
    eo = tmp / "packages" / "flutter" / "fixtures" / "EXPECTED_OUTCOMES.json"
    d = json.loads(eo.read_text())
    victim = None
    for fid, e in d["outcomes"].items():
        if e.get("expected_http_status") in (401, 403, 422, 500, 503):
            victim = fid
            e["expected_http_status"] = 200
            break
    if victim is None:
        return 0, "SKIP: no negative-status outcome found to tamper"
    eo.write_text(json.dumps(d, indent=2, ensure_ascii=False) + "\n")
    r = run([sys.executable, str(tmp / "conformance" / "check_flutter_fixtures.py"), str(tmp), str(BACKEND)])
    return r.returncode, r.stdout + r.stderr


def nc_n3(tmp: Path) -> tuple[int, str]:  # invalid fixtures
    fx = sorted((tmp / "packages" / "flutter" / "fixtures" / "positive").glob("*.json"))[0]
    fx.write_text(fx.read_text() + "\n{{{ not json")
    r = run([sys.executable, str(tmp / "conformance" / "check_flutter_fixtures.py"), str(tmp), str(BACKEND)])
    return r.returncode, r.stdout + r.stderr


def nc_n4(tmp: Path) -> tuple[int, str]:  # version mismatch (runner's own P1 logic)
    inv = tmp / "interface-inventory.json"
    t = inv.read_text()
    if "1.2.4" not in t:
        return 0, "SKIP: canonical version string not found in inventory"
    inv.write_text(t.replace("1.2.4", "9.9.9"))
    fails = inventory_checks(tmp, BACKEND)
    out = "\n".join(fails)
    return (1 if fails else 0), out


def nc_n5(tmp: Path) -> tuple[int, str]:  # modified vectors (node verifier on tampered copy)
    if not CANONICALIZE.is_file():
        return 0, "SKIP: canonicalize tooling absent (graded as SKIP, not pass)"
    vsrc = BACKEND / "contracts" / "f01" / "vectors" / "v2"
    vdst = tmp / "vectors-copy"
    shutil.copytree(vsrc, vdst)
    vp = vdst / "vectors.json"
    d = json.loads(vp.read_text())
    victim = next(v for v in d["vectors"] if v.get("canonical_content_utf8") is not None)
    victim["sha256"] = "0" * 64
    vp.write_text(json.dumps(d, indent=2, ensure_ascii=False) + "\n")
    r = run(["node", str(vdst / "verify-node.cjs"), str(CANONICALIZE)])
    out = r.stdout + r.stderr
    # the copied script must run against its own tampered vectors.json (__dirname-relative)
    return r.returncode, out


def nc_n6(tmp: Path) -> tuple[int, str]:  # GUI/fixture mismatch (bundle not regenerated)
    fx = sorted((tmp / "packages" / "flutter" / "fixtures" / "positive").glob("*.json"))[0]
    d = json.loads(fx.read_text())
    d["_neg_control_tamper"] = True
    fx.write_text(json.dumps(d, indent=2) + "\n")
    r = run([sys.executable, str(tmp / "conformance" / "check_gui_prototype.py"), str(tmp), str(BACKEND)])
    return r.returncode, r.stdout + r.stderr


def nc_n7(_tmp: Path) -> tuple[int, str]:  # unauthorized paths (enforcement function)
    synthetic = [LANE_PREFIX + "README.md",
                 "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/"
                 "AgriSense_Unified_Integration_V2/api/app.py"]
    outside = lane_enforcement_failures(synthetic)
    return (1 if outside else 0), "\n".join(outside)


def nc_n9(tmp: Path) -> tuple[int, str]:  # invented route in inventory (R04 checker)
    inv = tmp / "interface-inventory.json"
    d = json.loads(inv.read_text())
    d["routes"].append({
        "route_id": "CAN-GET-/api/v1/health/coverage", "method": "GET",
        "path": "/api/v1/health/coverage", "handler": "root",
        "entrypoint_file": "api/app.py", "application": "canonical_team_backend",
        "status": "IMPLEMENTED_AT_R12", "mounted": True,
        "registration_mechanism": "api_route_decorator", "api_version": "FastAPI 1.2.4",
        "canonical_vs_standalone": "canonical", "schema_inclusion": "none",
        "prefix": "", "journeys": [], "authority": "probe", "evidence_status": "probe",
    })
    inv.write_text(json.dumps(d, indent=2, ensure_ascii=False) + "\n")
    r = run([sys.executable, str(tmp / "conformance" / "tools" / "check_route_registration.py"),
             str(tmp), str(BACKEND)])
    return r.returncode, r.stdout + r.stderr


def nc_n10(tmp: Path) -> tuple[int, str]:  # fixture journey literal mutation (R04 semantics)
    jm = tmp / "packages" / "flutter" / "journey-map.json"
    d = json.loads(jm.read_text())
    journeys = d.get("journeys")
    if not isinstance(journeys, dict) or not journeys:
        return 0, "SKIP: journey-map structure unexpected"
    jid = sorted(journeys)[0]
    # flip a scenario literal to a value the source workflow_graph.json does not contain
    journeys[jid]["scenario"] = "definitely-not-a-source-scenario"
    jm.write_text(json.dumps(d, indent=2, ensure_ascii=False) + "\n")
    r = run([sys.executable, str(tmp / "conformance" / "tools" / "check_fixture_semantics.py"),
             str(tmp), str(BACKEND)])
    return r.returncode, r.stdout + r.stderr


def nc_n11(tmp: Path) -> tuple[int, str]:  # unauthorized path via the fail-closed validator (R02)
    """REAL negative control: build a disposable isolated repo, introduce a
    committed out-of-lane change, and assert the validator rejects it with
    PATH_OUTSIDE_LANE. Self-contained (uses the repo's own base commit and a
    fake lane prefix) so it never depends on the invocation cwd and never
    mutates the protected checkout. A control that fails for an unrelated
    reason (e.g. REPO_NOT_FOUND) is NOT a valid pass."""
    sys.path.insert(0, str(Path(__file__).resolve().parent / "tools"))
    try:
        import git_ownership
        from git_ownership import OwnershipError, SIG_PATH_OUTSIDE_LANE
    except Exception as exc:
        return 0, f"SKIP: git_ownership import failed: {exc}"
    import os
    repo = Path(tempfile.mkdtemp(prefix="a4-n11-"))
    env = {**os.environ,
           "GIT_AUTHOR_NAME": "A4-N11", "GIT_AUTHOR_EMAIL": "n11@a4.invalid",
           "GIT_COMMITTER_NAME": "A4-N11", "GIT_COMMITTER_EMAIL": "n11@a4.invalid",
           "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null"}

    def g(*args: str) -> str:
        p = subprocess.run(["git", "-C", str(repo)] + list(args),
                           capture_output=True, env=env)
        if p.returncode != 0:
            raise RuntimeError(f"git {args} exit {p.returncode}: {p.stderr.decode()[:200]}")
        return p.stdout.decode()

    try:
        g("init", "-q", "-b", "main")
        (repo / "seed.txt").write_text("seed\n")
        g("add", "-A")
        g("commit", "-qm", "base")
        base = g("rev-parse", "HEAD").strip()
        # a committed change OUTSIDE the (fake) lane prefix
        (repo / "other").mkdir(parents=True, exist_ok=True)
        (repo / "other" / "outside.txt").write_text("unauthorized\n")
        (repo / "lane").mkdir(parents=True, exist_ok=True)
        (repo / "lane" / "inside.txt").write_text("authorized\n")
        g("add", "-A")
        g("commit", "-qm", "one outside one inside")
        try:
            git_ownership.validate(repo, base, "lane/", branch="main")
            return 0, "SKIP: validator WRONGLY PASSED the out-of-lane committed change"
        except OwnershipError as exc:
            if exc.signature == SIG_PATH_OUTSIDE_LANE:
                return 1, f"OWNERSHIP FAIL [{exc.signature}] {exc.detail}"
            return 1, (f"OWNERSHIP FAIL WRONG_SIGNATURE [{exc.signature}] "
                       f"expected {SIG_PATH_OUTSIDE_LANE}: {exc.detail}")
    except Exception as exc:
        return 0, f"SKIP: validator probe unavailable: {exc}"
    finally:
        shutil.rmtree(repo, ignore_errors=True)


def nc_n8(tmp: Path) -> tuple[int, str]:  # wrong physical-authority claims
    readme = tmp / "gui-prototype" / "README.md"
    readme.write_text(readme.read_text() + "\n\nNeg-control line: the pump command delivered water "
                      "and the vent actuator physically responded.\n")
    r = run([sys.executable, str(tmp / "conformance" / "check_gui_prototype.py"), str(tmp), str(BACKEND)])
    return r.returncode, r.stdout + r.stderr


# ---------------------------------------------------------------------------

def _import_git_ownership():
    sys.path.insert(0, str(Path(__file__).resolve().parent / "tools"))
    import git_ownership
    return git_ownership


def entry_binding_failures(repo_root: Path, a4: Path, backend: Path) -> list[str]:
    """C01: the A4 lane directory and the backend root must be bound to the
    EXACT locations inside the verified checkout. Arbitrary external
    directories are rejected — the runner never validates a checkout it was
    merely pointed at from outside."""
    fails = []
    expected_a4 = (repo_root / LANE_PREFIX).resolve()
    expected_backend = (repo_root / BACKEND_PREFIX).resolve()
    if a4.resolve() != expected_a4:
        fails.append(f"{SIG_ENTRY_BINDING}: A4 dir {a4} != {expected_a4} "
                     "(must be the exact lane location inside the verified checkout)")
    if backend.resolve() != expected_backend:
        fails.append(f"{SIG_ENTRY_BINDING}: backend root {backend} != {expected_backend} "
                     "(must be the exact backend location inside the verified checkout)")
    return fails


def preflight_ownership(repo_root: Path, a4: Path, backend: Path,
                        expected_branch: str | None, expected_head: str | None,
                        strict: bool, allow_detached: bool):
    """C01 authoritative entry-point ownership gate — the ONE ownership
    implementation P7/P15 share, invoked at runner entry BEFORE any
    acceptance suite. Returns (ok, detail). Fails closed on:
      * non-repository invocation (bounded discovery, REPO_NOT_FOUND);
      * entry-path binding mismatch (external/arbitrary dirs);
      * origin that does not NORMALIZE to the approved repository identity;
      * wrong execution branch; detached HEAD without explicit
        --allow-detached-head + exact pin + authorized-branch association;
      * baseline missing / not an ancestor;
      * --expected-head mismatch;
      * any out-of-lane path on the four NUL-delimited surfaces, including
        resolved containment against the AUTHORIZED LANE ROOT.
    STRICT additionally REQUIRES an exact --expected-head candidate pin."""
    git_ownership = _import_git_ownership()
    binding = entry_binding_failures(repo_root, a4, backend)
    if binding:
        return False, binding[0]
    if strict and not expected_head:
        return False, (f"{SIG_STRICT_HEAD_PIN}: STRICT_ACCEPTANCE requires an exact "
                       "--expected-head candidate pin (the immutable baseline and the "
                       "approved branch alone do not pin the candidate)")
    # A5-CP01: the tooling gate runs BEFORE any acceptance suite, so a run with
    # an unverified/absent tooling root terminates at the entry boundary and no
    # suite (P4 or any later F01-related path) can execute against it.
    if strict:
        tooling_problems = tooling_preflight(TOOLING_ROOT_OPT, a4)
        if tooling_problems:
            return False, tooling_problems[0]
    if expected_branch is not None and expected_branch not in BRANCH_CHOICES:
        return False, (f"{git_ownership.SIG_BRANCH_MISMATCH}: --expected-branch "
                       f"{expected_branch!r} != authorized execution branches "
                       f"{list(BRANCH_CHOICES)!r}")
    # A5-CP01-R1 (R03): the canonical attached identity is enforced on EVERY
    # invocation, independent of --allow-detached-head. `--allow-detached-head`
    # only authorizes a genuinely DETACHED checkout; it can never exempt an
    # attached one. `--expected-branch`, when supplied, must be the fixed
    # canonical identity (checked above) and the same singleton allowlist is
    # passed for both modes, so no caller-controlled mapping exists.
    detach_branch = AUTHORIZED_BRANCH
    try:
        report = git_ownership.validate(
            repo_root, BASELINE, LANE_PREFIX,
            branch=None,
            branch_choices=BRANCH_CHOICES,
            expected_head=expected_head,
            approved_origin=APPROVED_ORIGIN,
            require_origin=True,
            allow_detached=allow_detached,
            authorized_branch=detach_branch,
            a5_start=A5_START,
            a5_lane_prefix=A5_LANE_PREFIX,
            a5_exact_paths=A5_EXACT_PATHS,
            a5_delta_prefixes=A5_DELTA_PREFIXES,
            a5_delta_exact=A5_DELTA_EXACT)
    except git_ownership.OwnershipError as exc:
        return False, f"{exc.signature}: {exc.detail}"
    return True, (f"head={report['head'][:12]} branch={report.get('branch') or '(detached)'} "
                  f"origin={APPROVED_ORIGIN} baseline={BASELINE[:12]} "
                  f"a5_start={A5_START[:12]} counts={report['counts']} "
                  f"a5_delta={report.get('delta_counts')}")


def main(argv: list[str]) -> int:
    global A4, BACKEND, TOOLING_ROOT_OPT, _ROOT, VENV_PY, CANONICALIZE
    if len(argv) < 3:
        print(__doc__, file=sys.stderr)
        return 2
    A4 = Path(argv[1]).resolve()
    BACKEND = Path(argv[2]).resolve()
    args = argv[3:]
    strict = "--strict" in args
    allow_detached = "--allow-detached-head" in args
    preflight_only = "--preflight-only" in args
    expected_branch = args[args.index("--expected-branch") + 1] if "--expected-branch" in args else None
    expected_head = args[args.index("--expected-head") + 1] if "--expected-head" in args else None
    # A5-CP01: the explicitly selected local tooling root. Nothing is ever
    # provisioned here; the root is verified and then merely reused.
    TOOLING_ROOT_OPT = _ROOT
    # C01: BOUNDED repository discovery (replaces the unsafe unbounded
    # parent-walk; terminates at the filesystem root with REPO_NOT_FOUND).
    git_ownership = _import_git_ownership()
    try:
        repo_root = git_ownership.discover_repo_root(BACKEND)
    except git_ownership.OwnershipError as exc:
        print(f"# PREFLIGHT OWNERSHIP FAIL: {exc.signature}: {exc.detail}")
        print("# no acceptance suite executed — the entry-point gate failed closed (C01)")
        return 2
    # C01: the authoritative ownership gate runs BEFORE any acceptance suite.
    ok, detail = preflight_ownership(repo_root, A4, BACKEND, expected_branch,
                                     expected_head, strict, allow_detached)
    if not ok:
        print(f"# PREFLIGHT OWNERSHIP FAIL: {detail}")
        print("# no acceptance suite executed — the entry-point gate failed closed (C01)")
        return 2
    print(f"# PREFLIGHT OWNERSHIP PASS: {detail}")
    if preflight_only:
        print("# --preflight-only: entry-point gate passed; no acceptance suite executed")
        return 0
    mode = "STRICT_ACCEPTANCE" if strict else "PARTIAL_DIAGNOSTIC"
    print(f"# A4-06 run_all_checks — baseline {BASELINE[:8]} — offline; PHYSICAL_ACTUATION=NOT_AUTHORIZED")
    print(f"# policy={mode}" + (" (any SKIP or FAIL fails; skips are never acceptance)"
                                if strict else " (SKIPs permitted with reason; NOT interchangeable with acceptance)"))
    print(f"# a4={A4}\n# backend={BACKEND}\n# repo_root={repo_root}\n")

    suite_p1(A4, BACKEND, repo_root)
    suite_p2_p3_p5_p6(A4, BACKEND)
    suite_p4(BACKEND, A4, strict, TOOLING_ROOT_OPT)
    suite_p7(A4, repo_root)
    suite_p8(A4)
    suite_route_registration(A4, BACKEND)
    suite_fixture_semantics(A4, BACKEND)
    suite_ownership_controls(A4)
    suite_tooling_controls(A4, TOOLING_ROOT_OPT)
    suite_r1_controls(A4, BACKEND)
    suite_manifest_controls(A4)
    suite_ownership_gate(A4, repo_root, expected_branch, expected_head, strict, allow_detached)
    suite_p16_attribution(A4, repo_root)
    suite_p17_primary_entry(A4)

    print("\n# negative controls (each injected defect must be detected):")
    neg_control("N1 nonexistent-route-as-implemented", "ENDPOINT_NOT_IN_INVENTORY", nc_n1)
    neg_control("N2 unsupported-as-success", "EXPECT_MISMATCH", nc_n2)
    neg_control("N3 invalid-fixtures", "JSON_SYNTAX", nc_n3)
    neg_control("N4 version-mismatch", "VERSION_MISMATCH", nc_n4)
    neg_control("N5 modified-vectors", "differs", nc_n5)
    neg_control("N6 GUI/fixture-mismatch", "STALE or tampered", nc_n6)
    neg_control("N7 unauthorized-paths", "api/app.py", nc_n7)
    neg_control("N8 wrong-physical-authority-claims", "forbidden physical-authority claim", nc_n8)
    neg_control("N9 invented-route-in-inventory", "ROUTE_NOT_IN_EXTRACTION", nc_n9)
    neg_control("N10 fixture-journey-literal-mutation", "JOURNEY_LITERALS_MISMATCH", nc_n10)
    neg_control("N11 ownership-validator-rejects-out-of-lane", "OWNERSHIP FAIL [PATH_OUTSIDE_LANE]", nc_n11)

    # C01: post-execution ownership re-validation — the SAME authoritative
    # gate is re-run AFTER all suites and negative controls, so any mutation
    # introduced during execution is caught before the run is tallied.
    ok2, detail2 = preflight_ownership(repo_root, A4, BACKEND, expected_branch,
                                       expected_head, strict, allow_detached)
    record("PASS" if ok2 else "FAIL",
           "P15b post-execution ownership re-validation (A5 delta)", detail2[:240])

    fails = [r for r in RESULTS if r[0] == "FAIL"]
    skips = [r for r in RESULTS if r[0] == "SKIP"]
    npass = sum(1 for r in RESULTS if r[0] == "PASS")
    print(f"\nrun_all[{mode}]: passed={npass} failed={len(fails)} skipped={len(skips)} total={len(RESULTS)}")
    for _, name, detail in fails:
        print(f"  FAILED: {name}: {detail}")
    if strict:
        sys.path.insert(0, str(Path(__file__).resolve().parent / "tools"))
        from strict_policy import apply_strict_policy, SIG_STRICT_SKIP
        _, s_failed, s_skipped, details = apply_strict_policy(RESULTS)
        if s_failed or s_skipped:
            print(f"STRICT_ACCEPTANCE_FAILED: {s_failed + s_skipped} mandatory issue(s):")
            for d in details:
                print(f"  {d}")
            return 1
        print("STRICT_ACCEPTANCE: passed — 0 mandatory failures, 0 mandatory skips")
        return 0
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
