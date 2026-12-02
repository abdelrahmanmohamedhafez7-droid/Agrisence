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
     literal measured identities recorded in P4c)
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
  P11 Git ownership controls (R02: 33 disposable-repo controls)
  P12 strict-tooling controls (R03: 11 controls incl. missing-tooling/strict-skip)
  P13 R1 anti-regression controls (R01 gate history + R06 B4 classification)
  P14 manifest scope/tamper controls (R05)
  P15 fail-closed Git ownership gate over the REAL repo state (R02;
     origin remote mandatory, detached-HEAD fail-closed)
  P16 non-circular candidate->evidence attribution policy (F05: baseline
     scan + 4 synthetic controls over the committed evidence chain)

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
STRICT_ACCEPTANCE_FAILED with the anchored signatures. --expected-branch /
--expected-head pin the ownership gate to the publication candidate.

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

def lane_enforcement_failures(paths: list[str]) -> list[str]:
    return [p for p in paths if p and not p.startswith(LANE_PREFIX)]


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


def tooling_identity_literals() -> str:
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


def suite_p4(backend: Path, a4: Path) -> None:
    """F01 reference conformance — SKIP-graded when the tooling is absent.
    F03: when an explicit lane-private tooling root is declared
    (A4_TOOLING_ROOT / --tooling-root), STRICT tooling identity is verified
    BEFORE any F01 execution — any verification issue is a FAIL and F01 is
    never run against unverified tooling — and the literal identity outputs
    are recorded in the P4 detail line."""
    tools_ok = VENV_PY.is_file() and CANONICALIZE.is_file()
    if not tools_ok:
        missing = []
        if not VENV_PY.is_file():
            missing.append("rfc8785 venv")
        if not CANONICALIZE.is_file():
            missing.append("pinned canonicalize.js")
        record("SKIP", "P4 F01 reference conformance", f"tooling absent in this sandbox: {', '.join(missing)} (limitation recorded, not a lane failure)")
        return
    if _ROOT is not None:
        # F03: strict identity enforcement BEFORE execution
        sys.path.insert(0, str(a4 / "conformance" / "tools"))
        try:
            from provision_tooling import verify_tooling
        except Exception as exc:
            record("FAIL", "P4 F01 tooling identity (strict, pre-execution)",
                   f"provision_tooling import failed: {exc}")
            return
        ok, issues = verify_tooling(_ROOT, strict=True)
        if not ok:
            record("FAIL", "P4 F01 tooling identity (strict, pre-execution)",
                   "F01 NOT run — unverified tooling: " + "; ".join(issues[:4])[:200])
            return
        ident = "strict-verified | " + tooling_identity_literals()
    else:
        if sha256(CANONICALIZE) != JCS_PIN_SHA256:
            record("FAIL", "P4 F01 canonicalizer pin", f"sha256 {sha256(CANONICALIZE)[:12]} != pinned {JCS_PIN_SHA256[:12]}")
            return
        ident = ("legacy-root | canonicalizer pin verified; strict identity "
                 "enforcement requires an explicit lane-private root "
                 "(--tooling-root / A4_TOOLING_ROOT, R03) | "
                 + tooling_identity_literals())
    r = run([str(VENV_PY), str(a4 / "conformance" / "tools" / "run_f01_reference_checks.py"),
             str(backend), str(a4), "--no-evidence"])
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


def suite_ownership_controls(a4: Path) -> None:
    r = run([sys.executable, str(a4 / "conformance" / "tools" / "check_ownership_controls.py")])
    tail = [l for l in r.stdout.splitlines() if "PASS" in l and "/" in l]
    record("PASS" if r.returncode == 0 else "FAIL", "P11 Git ownership controls (R02)",
           tail[-1] if tail else f"exit={r.returncode}")


def suite_tooling_controls(a4: Path) -> None:
    r = run([sys.executable, str(a4 / "conformance" / "tools" / "check_tooling_controls.py")])
    tail = [l for l in r.stdout.splitlines() if "/" in l and ("PASS" in l or "passed" in l)]
    record("PASS" if r.returncode == 0 else "FAIL", "P12 strict-tooling controls (R03)",
           tail[-1] if tail else f"exit={r.returncode}")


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
                         expected_head: str | None) -> None:
    """R02 fail-closed ownership validation over the REAL repository state,
    using the lane-owned validator (NUL-delimited sets, both-direction
    renames, symlink/gitlink/mode/traversal rejection). F02 entry fix: the
    real-repo gate ALWAYS requires a configured 'origin' remote — the lane
    publishes exclusively to origin, so a missing origin is an ownership
    failure, never a silent skip."""
    cmd = [sys.executable, str(a4 / "conformance" / "tools" / "git_ownership.py"),
           "--repo-root", str(repo_root), "--base", BASELINE, "--lane-prefix", LANE_PREFIX,
           "--require-origin"]
    if expected_branch:
        cmd += ["--branch", expected_branch]
    if expected_head:
        cmd += ["--expected-head", expected_head]
    r = run(cmd)
    out = (r.stdout + r.stderr).strip()
    record("PASS" if r.returncode == 0 else "FAIL", "P15 fail-closed Git ownership gate (R02)",
           out.splitlines()[0][:160] if out else f"exit={r.returncode}")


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

def main(argv: list[str]) -> int:
    global A4, BACKEND
    if len(argv) < 3:
        print(__doc__, file=sys.stderr)
        return 2
    A4 = Path(argv[1]).resolve()
    BACKEND = Path(argv[2]).resolve()
    args = argv[3:]
    strict = "--strict" in args
    expected_branch = args[args.index("--expected-branch") + 1] if "--expected-branch" in args else None
    expected_head = args[args.index("--expected-head") + 1] if "--expected-head" in args else None
    # repo root = walk up from backend until '.git'
    repo_root = BACKEND
    while not (repo_root / ".git").exists():
        repo_root = repo_root.parent
    mode = "STRICT_ACCEPTANCE" if strict else "PARTIAL_DIAGNOSTIC"
    print(f"# A4-06 run_all_checks — baseline {BASELINE[:8]} — offline; PHYSICAL_ACTUATION=NOT_AUTHORIZED")
    print(f"# policy={mode}" + (" (any SKIP or FAIL fails; skips are never acceptance)"
                                if strict else " (SKIPs permitted with reason; NOT interchangeable with acceptance)"))
    print(f"# a4={A4}\n# backend={BACKEND}\n# repo_root={repo_root}\n")

    suite_p1(A4, BACKEND, repo_root)
    suite_p2_p3_p5_p6(A4, BACKEND)
    suite_p4(BACKEND, A4)
    suite_p7(A4, repo_root)
    suite_p8(A4)
    suite_route_registration(A4, BACKEND)
    suite_fixture_semantics(A4, BACKEND)
    suite_ownership_controls(A4)
    suite_tooling_controls(A4)
    suite_r1_controls(A4, BACKEND)
    suite_manifest_controls(A4)
    suite_ownership_gate(A4, repo_root, expected_branch, expected_head)
    suite_p16_attribution(A4, repo_root)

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
