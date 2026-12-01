"""A2 R05 protected-integrity verifier (read-only; lane-local).

Usage (from the backend root, under the A2 runtime launcher):

    python tests_disease/parallel_s4/protected_integrity_check.py --phase before|after

Verifies, without modifying anything:
  1. All 26 scientific artifacts vs docs/M3/evidence/cp06-1/scientific-artifacts.sha256
  2. The SIX registered component artifacts vs component_registry.json pinned
     digests, plus active and rollback (previous_active) artifact identities
  3. Disease model registry identity (weights/detector/class_names/implementation)
  4. Component registry + core registry file identities
  5. Frozen Rule5 + guidance (active and rollback entries)
  6. Downstream Rule2, owner inventory V2, frozen V3, committed V4
  7. Shared feature matrix + feature_compatibility + canonical generator
     (--check read-only mode; never overwrites the shared artifact)
  8. Repository default database absence

Prints one INTEGRITY_JSON line per phase with all expected/observed digests.
Exit 0 on full PASS, 1 on any failure.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(
    "/home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/"
    "STEP07_ACTIVE/AgriSense_Unified_Integration_V2"
)

EXPECTED = {
    # Frozen V3/V4 + core identities (CP01-recorded / central instruction)
    "docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V3.md":
        "46d4a1d43b287cdccc4666c593e61b896f5786874a1e6f1297a25e4a8cec3cdc",
    "docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md":
        "61d2ec028e679c510829ae94fa23d1e3908950b1aa62ece0f74900b754b1309d",
    "config/core_component_registry.json":
        "f3e2ebe7ea5e1e6d58ebfa6b4df7a07373480fc124594815f32f9635026c891b",
    "rules/rule2_comprehensive.py":
        "594dbeba6ebc4591616bb15a271072e49c38e413b2cf907fbfba7219f78c565b",
    "docs/M3/OWNER_HARDWARE_INVENTORY_V2.json":
        "8c6f3c2cca60fcd2dd66f3256aa98483d47b589431913b806a5c55bcc997adbf",
    # Shared compatibility surfaces (CP01-recorded full digests)
    "preprocessing/feature_compatibility.py":
        "fa1b1704f0dcaf10aed1d92ff73ebf8f69b64fb6bcd2605aaaa63c1c5bef069d",
    "config/f02_b3_2_feature_contracts.json":
        "2c9a9bd2326cd257a182c3eb9c7285e941e7a3798414b02e03032b6e6293fe49",
    "scripts/generate_f02_b3_2_partial_matrix.py": None,  # recorded, not pinned here
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", required=True, choices=("before", "after"))
    args = ap.parse_args()
    failures: list[str] = []
    records: list[dict] = []

    def check(rel: str, expected: str | None, category: str) -> None:
        path = ROOT / rel
        if not path.is_file():
            records.append({"category": category, "path": rel, "result": "MISSING"})
            failures.append(f"missing {rel}")
            return
        observed = sha256(path)
        if expected is None:
            result = "RECORDED"
        else:
            result = "MATCH" if observed == expected else "MISMATCH"
            if result != "MATCH":
                failures.append(f"{rel}: expected {expected} observed {observed}")
        records.append({
            "category": category, "path": rel, "expected": expected,
            "observed": observed, "result": result,
        })

    # 1. Scientific manifest (26 artifacts)
    manifest = ROOT / "docs/M3/evidence/cp06-1/scientific-artifacts.sha256"
    sci_ok = 0
    sci_fail = 0
    for line in manifest.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        want, rel = line.split(None, 1)
        rel = rel.lstrip("*")
        path = ROOT / rel
        if path.is_file() and sha256(path) == want:
            sci_ok += 1
        else:
            sci_fail += 1
            failures.append(f"scientific {rel}")
    records.append({"category": "scientific_26", "ok": sci_ok, "fail": sci_fail,
                    "result": "PASS" if sci_fail == 0 and sci_ok == 26 else "FAIL"})

    # 2. Six registered component artifacts + active/rollback identities
    comp = json.loads((ROOT / "component_registry.json").read_text(encoding="utf-8"))
    for cid in ("rule1", "rule2", "rule3", "rule4", "rule5_guidance", "rule5"):
        active_key = comp["active"][cid]
        entry = comp["components"][cid][active_key]
        check(entry["artifact"], entry["artifact_sha256"], f"component_active:{cid}")
        records.append({
            "category": "component_selection", "component_id": cid,
            "registry_entry": active_key,
            "active_version": entry.get("version"),
            "rollback_version": (comp["previous_active"].get(cid) or "none"),
        })
        prev_key = comp["previous_active"].get(cid)
        if prev_key:
            pentry = comp["components"][cid][prev_key]
            check(pentry["artifact"], pentry["artifact_sha256"], f"component_rollback:{cid}")

    # 3. Disease model registry artifacts (classifier + ancillary)
    reg = json.loads((ROOT / "model_registry.json").read_text(encoding="utf-8"))
    for crop in ("tomato", "cucumber"):
        key = reg["active"][crop]
        entry = reg["models"][crop][key]
        for field in ("weights", "detector", "class_names", "implementation"):
            if field in entry:
                check(entry[field], entry.get(field + "_sha256"),
                      f"disease_artifact:{crop}/{key}/{field}")
        records.append({
            "category": "disease_registry_selection", "crop": crop,
            "active_key": key, "public_version": entry.get("version"),
            "release_status": entry.get("release_status"),
            "adapter_type": entry.get("adapter_type"),
        })

    # 4/5/6/7 pinned singles
    for rel, want in EXPECTED.items():
        check(rel, want, "pinned_identity")

    # Frozen Rule5 + guidance already covered via component entries; also pin
    # the frozen v1_5 file explicitly (rollback identity of rule5).
    check("agrisense/rule5_guidance_v1_5_frozen.py",
          "0ae9bf19a899c8d5fe6e4791d2a243a33dcc5b2c6f3123de52d99fc156a1fec0",
          "rule5_frozen")
    check("agrisense/guidance_v1_4.json",
          "dd9889d313729ea353c846327077ace3ad2d8f54efa2a70418dbb6b36896780a",
          "guidance_rollback")

    # 8. Canonical generator read-only --check (never overwrites)
    gen = ROOT / "scripts/generate_f02_b3_2_partial_matrix.py"
    proc = subprocess.run(
        [sys.executable, str(gen), "--check"],
        cwd=ROOT, capture_output=True, text=True, timeout=300,
    )
    gen_result = "MATCH" if proc.returncode == 0 else "MISMATCH"
    if proc.returncode != 0:
        failures.append(
            "generator --check failed: "
            + (proc.stderr or proc.stdout).strip()[:400]
        )
    records.append({
        "category": "canonical_generator", "mode": "--check (read-only)",
        "returncode": proc.returncode, "result": gen_result,
        "stderr_tail": (proc.stderr or "")[-300:],
    })

    # 9. Default DB absence
    for suffix in ("", "-wal", "-shm", "-journal"):
        p = Path(str(ROOT / "data/agrisense_state.sqlite3") + suffix)
        if p.exists():
            failures.append(f"default db present: {p.name}")
    records.append({"category": "default_db_absence",
                    "result": "PASS" if not any(
                        "default db present" in f for f in failures) else "FAIL"})

    out = {
        "phase": args.phase,
        "status": "PASS" if not failures else "FAIL",
        "scientific_26_ok": sci_ok,
        "scientific_26_fail": sci_fail,
        "failures": failures,
        "records": records,
    }
    print("INTEGRITY_JSON=" + json.dumps(out, sort_keys=True), flush=True)
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
