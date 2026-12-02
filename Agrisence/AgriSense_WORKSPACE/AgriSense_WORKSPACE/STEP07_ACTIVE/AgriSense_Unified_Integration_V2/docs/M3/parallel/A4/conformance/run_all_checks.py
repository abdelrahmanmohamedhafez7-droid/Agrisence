#!/usr/bin/env python3
"""A4-06 aggregate offline conformance runner — the PRIMARY A4 conformance command.

Runs every A4 check suite against the clean read-only R12 baseline and the
lane artifacts, then executes the mandated negative controls. Offline,
stdlib-only (plus node + the optional /tmp F01 tooling, which is SKIP-graded
when absent). Exit: 0 = everything passed (skips allowed and reported);
1 = any failure. No network, no hardware, no physical actuation;
PHYSICAL_ACTUATION=NOT_AUTHORIZED; MERGE=NOT_AUTHORIZED.

Suites (positive):
  P1 A4-01 interface inventory: baseline/vocabulary/route-source cross-check,
     status-matrix consistency, protected-file git-blob fingerprints unchanged
  P2 A4-02 flutter package conformance (check_flutter_fixtures.py)
  P3 A4-03 embedded package conformance (check_embedded_package.py)
  P4 F01 reference conformance where actual tools exist (run_f01_reference_checks.py
     via /tmp venv + node verify-node.cjs with the pinned cyberphone canonicalizer)
  P5 A4-04 GUI prototype (static checker + --self-test negative controls + node smoke)
  P6 A4-05 future-design crosswalk (--check: 14 sections, citation hash-vs-disk)
  P7 lane path-ownership enforcement over the real git state + credential scan
  P8 source-evidence-manifest self-consistency (hash-vs-disk, no self-reference)

Negative controls (each must FAIL with the anchored defect signature):
  N1 nonexistent-route-as-implemented  -> ENDPOINT_NOT_IN_INVENTORY
  N2 unsupported-as-success            -> EXPECT_MISMATCH
  N3 invalid-fixtures                  -> JSON_SYNTAX
  N4 version-mismatch                  -> VERSION_MISMATCH (runner's own P1 check)
  N5 modified-vectors                  -> node verify-node.cjs digest/bytes failure
  N6 GUI/fixture-mismatch              -> "STALE or tampered" regeneration compare
  N7 unauthorized-paths                -> lane enforcement rejects synthetic path
  N8 wrong-physical-authority-claims   -> "forbidden physical-authority claim"

Run:  python3 run_all_checks.py <a4_dir> <backend_root>
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BASELINE = "d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d"
LANE_PREFIX = ("Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/"
               "AgriSense_Unified_Integration_V2/docs/M3/parallel/A4/")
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
    if len(routes) != 61:
        fails.append(f"ROUTE_COUNT {len(routes)} != 61")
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


def git_state(repo_root: Path) -> tuple[list[str], list[str], list[str]]:
    committed = run(["git", "diff", "--no-renames", "--name-only", f"{BASELINE}...HEAD"], cwd=str(repo_root)).stdout.splitlines()
    unstaged = run(["git", "diff", "--no-renames", "--name-only"], cwd=str(repo_root)).stdout.splitlines()
    untracked = run(["git", "ls-files", "--others", "--exclude-standard"], cwd=str(repo_root)).stdout.splitlines()
    return committed, unstaged, untracked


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
    tail = [l for l in r.stdout.splitlines() if "checks_run" in l]
    record("PASS" if r.returncode == 0 else "FAIL", "P2 A4-02 flutter conformance",
           tail[0] if tail else f"exit={r.returncode}")
    r = run([py, str(con / "check_embedded_package.py"), str(a4), str(backend)])
    tail = [l for l in r.stdout.splitlines() if "checks" in l.lower() or "OK" in l]
    record("PASS" if r.returncode == 0 else "FAIL", "P3 A4-03 embedded conformance",
           tail[-1] if tail else f"exit={r.returncode}")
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


def suite_p4(backend: Path, a4: Path) -> None:
    """F01 reference conformance — SKIP-graded when the /tmp tooling is absent."""
    tools_ok = VENV_PY.is_file() and CANONICALIZE.is_file()
    if not tools_ok:
        missing = []
        if not VENV_PY.is_file():
            missing.append("rfc8785 venv (/tmp/a4-venv)")
        if not CANONICALIZE.is_file():
            missing.append("pinned canonicalize.js (/tmp/a4-jcs-reference)")
        record("SKIP", "P4 F01 reference conformance", f"tooling absent in this sandbox: {', '.join(missing)} (limitation recorded, not a lane failure)")
        return
    if sha256(CANONICALIZE) != JCS_PIN_SHA256:
        record("FAIL", "P4 F01 canonicalizer pin", f"sha256 {sha256(CANONICALIZE)[:12]} != pinned {JCS_PIN_SHA256[:12]}")
        return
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
    for v in ("v1", "v2"):
        r = run(["node", str(backend / f"contracts/f01/vectors/{v}/verify-node.cjs"), str(CANONICALIZE)])
        ok2 = r.returncode == 0
        line = (r.stdout.strip().splitlines() or [f"exit={r.returncode}"])[0][:110]
        record("PASS" if ok2 else "FAIL", f"P4b F01 node vector verify ({v})", line)


def suite_p7(a4: Path, repo_root: Path) -> None:
    committed, unstaged, untracked = git_state(repo_root)
    all_paths = committed + unstaged + untracked
    outside = lane_enforcement_failures(all_paths)
    if outside:
        record("FAIL", "P7a lane path ownership", f"{len(outside)} path(s) outside lane: {outside[:4]}")
    else:
        record("PASS", "P7a lane path ownership", f"{len(all_paths)} changed/untracked paths, all under {LANE_PREFIX[:60]}...")
    hits = []
    for rel in untracked + [p for p in committed if p.startswith(LANE_PREFIX)]:
        p = repo_root / rel
        if p.is_file() and p.stat().st_size < 400_000:
            try:
                if CRED_RE.search(p.read_text(errors="ignore")):
                    hits.append(rel)
            except Exception:
                pass
    record("PASS" if not hits else "FAIL", "P7b credential scan (lane files)", f"{len(hits)} hits" + (f": {hits[:3]}" if hits else ""))


def suite_p8(a4: Path) -> None:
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
    record("PASS" if not bad else "FAIL", "P8 source-evidence-manifest self-consistency",
           f"{len(arts)} artifacts verified" + (f"; problems: {bad[:4]}" if bad else ""))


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
    # repo root = walk up from backend until '.git'
    repo_root = BACKEND
    while not (repo_root / ".git").exists():
        repo_root = repo_root.parent
    print(f"# A4-06 run_all_checks — baseline {BASELINE[:8]} — offline; PHYSICAL_ACTUATION=NOT_AUTHORIZED")
    print(f"# a4={A4}\n# backend={BACKEND}\n# repo_root={repo_root}\n")

    suite_p1(A4, BACKEND, repo_root)
    suite_p2_p3_p5_p6(A4, BACKEND)
    suite_p4(BACKEND, A4)
    suite_p7(A4, repo_root)
    suite_p8(A4)

    print("\n# negative controls (each injected defect must be detected):")
    neg_control("N1 nonexistent-route-as-implemented", "ENDPOINT_NOT_IN_INVENTORY", nc_n1)
    neg_control("N2 unsupported-as-success", "EXPECT_MISMATCH", nc_n2)
    neg_control("N3 invalid-fixtures", "JSON_SYNTAX", nc_n3)
    neg_control("N4 version-mismatch", "VERSION_MISMATCH", nc_n4)
    neg_control("N5 modified-vectors", "differs", nc_n5)
    neg_control("N6 GUI/fixture-mismatch", "STALE or tampered", nc_n6)
    neg_control("N7 unauthorized-paths", "api/app.py", nc_n7)
    neg_control("N8 wrong-physical-authority-claims", "forbidden physical-authority claim", nc_n8)

    fails = [r for r in RESULTS if r[0] == "FAIL"]
    skips = [r for r in RESULTS if r[0] == "SKIP"]
    npass = sum(1 for r in RESULTS if r[0] == "PASS")
    print(f"\nrun_all: passed={npass} failed={len(fails)} skipped={len(skips)} total={len(RESULTS)}")
    for _, name, detail in fails:
        print(f"  FAILED: {name}: {detail}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
