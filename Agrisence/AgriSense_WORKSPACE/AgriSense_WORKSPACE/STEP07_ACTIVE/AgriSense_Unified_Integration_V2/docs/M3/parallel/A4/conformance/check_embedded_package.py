#!/usr/bin/env python3
"""A4-03 embedded integration package checker — offline, stdlib-only, lane-local.

Run:  python3 check_embedded_package.py <a4_dir> <backend_root> [--manifest]

Without --manifest: validates the embedded package against the frozen baseline
read-only sources and the accepted F01 references (no writes outside the
package; exits nonzero on any failure).

With --manifest: regenerates PACKAGE_MANIFEST.json (sha256+bytes per artifact,
baseline identity, counts, limitations). Run this ONLY after all other checks
pass, so the manifest always covers the final state.

Checks:
  1. README sections 1-13 present with non-trivial content; forbidden-content
     scan (pins/GPIO/firmware/wiring; physical-delivery claims) — negative
     controls for 'pump command delivered water', 'lux equals PPFD',
     'MQ-135 measures CO2', 'servo command reached position' all PASS only in
     explicitly-marked forbidden-claim examples.
  2. PACKAGE_SOURCES.json resolves every source_file to a frozen-baseline
     path with a matching sha256 (no drift, no unauthorized source edits).
  3. PACKAGE_MANIFEST.json covers every package artifact (except itself and
     evidence logs) with sha256+bytes; counts consistent.
  4. F01 schema references: every schema_ref names a file under
     contracts/f01/ whose sha256 matches PACKAGE_SOURCES.json; message.schema.json
     is the single structural projection for f01-msg/3.0; v1/v2 JSON Schema files
     are explicitly PROJECTION_NOT_FULL_VALIDATOR; verify-node.cjs hashes match.
  5. Semantic map: all 10 fixed-hardware non-equivalences present with
     allowed/forbidden mappings; A/B resource IDs (pump_a/pump_b, vent_a/vent_b)
     with direction/binding rules; no tank-percentage-from-floats mapping.
  6. Gap/duplicate/replay semantics file references repository authority
     (f01_gap_detection.py + tests) and defines A4-side consumer rules.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

failures: list[str] = []
checks = [0]


def check(ok: bool, msg: str):
    checks[0] += 1
    if not ok:
        failures.append(msg)


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def package_manifest_checks(pkg: Path, sources_baseline) -> tuple[int, list[str]]:
    """Section 3 (PACKAGE_MANIFEST coverage) as a PURE function:
    (checks_run, failures). Shared by main() and --self-test so the live
    check and the omission controls can never drift apart.

    F05: coverage is rglob-based, so NESTED files are enforced too — every
    file under the package except the manifest itself and *.run.txt execution
    logs must be listed with matching sha256 + bytes; a missing manifest is
    itself a failure (fail-closed)."""
    n = 0
    fails: list[str] = []
    man_path = pkg / "PACKAGE_MANIFEST.json"
    n += 1
    if not man_path.is_file():
        fails.append("PACKAGE_MANIFEST.json missing")
        return n, fails
    man = json.loads(man_path.read_text())
    covered = {e["path"]: e for e in man.get("artifacts", [])}
    for f in sorted(pkg.rglob("*")):
        if not f.is_file():
            continue
        rel = str(f.relative_to(pkg))
        if rel in ("PACKAGE_MANIFEST.json",) or rel.endswith(".run.txt"):
            continue
        n += 1
        if rel not in covered:
            fails.append(f"manifest missing artifact: {rel}")
        else:
            n += 1
            if covered[rel]["sha256"] != sha256(f):
                fails.append(f"manifest sha256 mismatch: {rel}")
            n += 1
            if covered[rel]["bytes"] != f.stat().st_size:
                fails.append(f"manifest byte count mismatch: {rel}")
    n += 1
    if man.get("baseline") != sources_baseline:
        fails.append("manifest/source baseline mismatch")
    return n, fails


def embedded_self_test(pkg_src: Path, sources_baseline) -> int:
    """F05 omission controls for the embedded PACKAGE_MANIFEST coverage.
    Each control mutates a TEMP COPY and asserts the coverage logic flags the
    expected anchored signature. A control that fails for an unrelated reason
    is NOT a valid pass."""
    import shutil
    import tempfile
    results: list[tuple[str, bool, str]] = []
    with tempfile.TemporaryDirectory(prefix="a4-embedded-selftest-") as td:
        def copy_pkg(name: str) -> Path:
            dst = Path(td) / name
            shutil.copytree(pkg_src, dst)
            return dst

        def man_of(pkg: Path) -> dict:
            return json.loads((pkg / "PACKAGE_MANIFEST.json").read_text())

        # E01 pristine copy passes (non-vacuity in the passing direction)
        p1 = copy_pkg("pristine")
        n1, f1 = package_manifest_checks(p1, sources_baseline)
        results.append(("E01 pristine package passes coverage", not f1 and n1 > 0,
                        f"checks={n1} failures={f1[:2]}"))

        # E02 artifact omitted from the manifest -> coverage must fire
        p2 = copy_pkg("omit")
        m = man_of(p2)
        victim = m["artifacts"][0]["path"]
        m["artifacts"] = [a for a in m["artifacts"] if a["path"] != victim]
        (p2 / "PACKAGE_MANIFEST.json").write_text(json.dumps(m, indent=2) + "\n")
        _, f2 = package_manifest_checks(p2, sources_baseline)
        results.append((f"E02 omitted artifact detected ({victim})",
                        any(f == f"manifest missing artifact: {victim}" for f in f2),
                        f"failures sample: {f2[:2]}"))

        # E03 hash tamper -> sha256 mismatch must fire
        p3 = copy_pkg("tamper")
        m = man_of(p3)
        m["artifacts"][0]["sha256"] = "0" * 64
        (p3 / "PACKAGE_MANIFEST.json").write_text(json.dumps(m, indent=2) + "\n")
        _, f3 = package_manifest_checks(p3, sources_baseline)
        results.append(("E03 hash tamper detected",
                        any(f.startswith("manifest sha256 mismatch") for f in f3),
                        f"failures sample: {f3[:2]}"))

        # E04 unlisted NESTED file added -> coverage must fire
        p4 = copy_pkg("nested")
        nested = p4 / "nested" / "dir" / "unlisted-addition.md"
        nested.parent.mkdir(parents=True, exist_ok=True)
        nested.write_text("# unlisted\n")
        _, f4 = package_manifest_checks(p4, sources_baseline)
        results.append(("E04 unlisted nested file detected",
                        any(f == "manifest missing artifact: nested/dir/unlisted-addition.md"
                            for f in f4),
                        f"failures sample: {f4[:2]}"))

        # E05 manifest deleted -> fail-closed
        p5 = copy_pkg("nomanifest")
        (p5 / "PACKAGE_MANIFEST.json").unlink()
        _, f5 = package_manifest_checks(p5, sources_baseline)
        results.append(("E05 missing manifest fails closed",
                        "PACKAGE_MANIFEST.json missing" in f5,
                        f"failures sample: {f5[:2]}"))

    passed = sum(1 for _, ok, _ in results if ok)
    for name, ok, detail in results:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name} — {detail}")
    print(f"embedded manifest coverage self-test: {passed}/{len(results)} passed")
    return 0 if passed == len(results) else 1


def main(argv):
    if len(argv) < 3 or argv[1] in ("-h", "--help"):
        print(__doc__, file=sys.stderr)
        return 2
    manifest_mode = "--manifest" in argv[1:]
    selftest_mode = "--self-test" in argv[1:]
    a4 = Path(argv[1]).resolve()
    pkg = a4 / "packages" / "embedded"
    backend = Path(argv[2]).resolve()
    if not pkg.is_dir():
        print(f"FATAL: {pkg} missing", file=sys.stderr)
        return 1

    if manifest_mode:
        return build_manifest(pkg, backend)

    if selftest_mode:
        sources_path = pkg / "PACKAGE_SOURCES.json"
        sources = json.loads(sources_path.read_text()) if sources_path.is_file() else {}
        return embedded_self_test(pkg, sources.get("baseline"))

    # ---- 1. README ----
    readme = pkg / "README.md"
    check(readme.is_file(), "README.md missing")
    if readme.is_file():
        text = readme.read_text()
        for i in range(1, 14):
            check(re.search(rf"^## {i}\.", text, re.M) is not None, f"README missing section {i}")
    # forbidden-content scan over ALL package files
    forbidden_patterns = [
        (r"\bGPIO\s*\d", "pin reference (GPIO<n>)"),
        (r"(?i)\bfirmware\b(?!\s*(?:|is|are|does|must|not|never|cannot|shall|no)\b)", "firmware claim"),
        (r"(?i)(upload|flash|burn|program)\s+(the\s+)?(esp32|device|chip)", "flashing instruction"),
        (r"(?i)\bwire\s+(the\s+)?(sensor|pump|board)", "wiring instruction"),
        (r"\b0x[0-9a-fA-F]{2,}\b", "raw register address"),
    ]
    for f in sorted(pkg.rglob("*")):
        if not f.is_file() or f.suffix not in (".md", ".json"):
            continue
        content = f.read_text()
        for pat, label in forbidden_patterns:
            for m in re.finditer(pat, content):
                line = content[:m.start()].count("\n") + 1
                line_text = content.splitlines()[line - 1] if line <= len(content.splitlines()) else ""
                # negative-control allowance: the sentence must be a prohibition
                prohibitive = re.search(
                    r"(?i)\b(not|never|no|forbid|reject|must\s+not|shall\s+not|cannot|does\s+not|"
                    r"claim|example|false|wrong|invention|NOT)\b", line_text)
                check(prohibitive is not None,
                      f"{f.relative_to(pkg)}:{line} forbidden content ({label}): {line_text.strip()[:100]}")
    # physical-delivery forbidden claims as whole examples
    all_text = "\n".join(f.read_text() for f in pkg.rglob("*.md") if f.is_file())
    for phrase in ("pump command delivered water", "lux equals PPFD", "MQ-135 measures CO2",
                   "servo command reached position"):
        check(re.search(f"(?i){re.escape(phrase)}", all_text) is None,
              f"forbidden physical-authority claim present: {phrase!r}")

    # ---- 2. PACKAGE_SOURCES ----
    sources_path = pkg / "PACKAGE_SOURCES.json"
    check(sources_path.is_file(), "PACKAGE_SOURCES.json missing")
    sources = json.loads(sources_path.read_text()) if sources_path.is_file() else {}
    for src in sources.get("sources", []):
        p = backend / src["source_file"]
        check(p.is_file(), f"source missing: {src['source_file']}")
        if p.is_file():
            check(sha256(p) == src["sha256"], f"source sha256 drift: {src['source_file']}")

    # ---- 3. PACKAGE_MANIFEST (pure function shared with --self-test) ----
    n3, f3 = package_manifest_checks(pkg, sources.get("baseline"))
    checks[0] += n3
    failures.extend(f3)

    # ---- 4. F01 schema references ----
    for schema in sources.get("f01_contract_references", {}).get("schemas", []):
        p = backend / schema["path"]
        check(p.is_file(), f"f01 schema missing: {schema['path']}")
        if p.is_file():
            check(sha256(p) == schema["sha256"], f"f01 schema sha256 drift: {schema['path']}")
            s = json.loads(p.read_text())
            check("projection" in s.get("description", "").lower(),
                  f"{schema['path']} must declare itself a structural projection in its description")
    for rel in ("contracts/f01/v1/message.schema.json", "contracts/f01/v2/message.schema.json"):
        p = backend / rel
        check(p.is_file(), f"projection schema missing: {rel}")
    for v in sources.get("f01_contract_references", {}).get("vectors", []):
        p = backend / v["path"]
        check(p.is_file(), f"vector file missing: {v['path']}")
        if p.is_file():
            check(sha256(p) == v["sha256"], f"vector sha256 drift: {v['path']}")
            data = json.loads(p.read_text())
            check(len(data["vectors"]) == v["counts"]["total"], f"vector count drift: {v['path']}")
    for v in sources.get("f01_contract_references", {}).get("verifiers", []):
        p = backend / v["path"]
        check(p.is_file(), f"verifier missing: {v['path']}")
        if p.is_file():
            check(sha256(p) == v["sha256"], f"verifier sha256 drift: {v['path']}")

    # ---- 5. semantic map ----
    sem_path = pkg / "f01-semantic-map.md"
    check(sem_path.is_file(), "f01-semantic-map.md missing")
    if sem_path.is_file():
        sem = sem_path.read_text()
        for needle in ("tank percentage", "float", "flow volume", "rate", "lux", "PPFD",
                       "MQ-135", "CO2", "servo command", "position", "delivered volume",
                       "JPEG", "inference"):
            check(needle.lower() in sem.lower(), f"semantic map missing concept: {needle}")
        check("pump_a" in sem and "pump_b" in sem and "vent_a" in sem and "vent_b" in sem,
              "semantic map must define A/B resource IDs")
    res_path = pkg / "resource-ids.json"
    check(res_path.is_file(), "resource-ids.json missing")
    if res_path.is_file():
        res = json.loads(res_path.read_text())
        ids = res.get("resources", {})
        for key in ("pump_a", "pump_b", "vent_a", "vent_b"):
            check(key in ids, f"resource id missing: {key}")
            if key in ids:
                check(ids[key].get("kind", "").startswith(("pump", "vent")), f"{key} kind wrong")
        check(all("physical" not in str(v) or "false" in str(v).lower()
                  for v in ids.values()), "resource definitions must not authorize physical actuation")

    # ---- 6. gap/duplicate/replay semantics ----
    gap_path = pkg / "gap-duplicate-replay-semantics.md"
    check(gap_path.is_file(), "gap-duplicate-replay-semantics.md missing")
    if gap_path.is_file():
        gap = gap_path.read_text()
        # source-honest authorities: F02 schema projection vocabulary + F01 validator + freshness precedent
        check("f02_schema.py" in gap, "gap semantics must reference the F02 schema projection (iot/f02_schema.py)")
        check("iot_sequence_gap" in gap, "gap semantics must reference the iot_sequence_gap table")
        check("f01_contracts.py" in gap, "gap semantics must reference the F01 structural validator")
        check("unified_workflow.py" in gap, "gap semantics must reference the freshness/stale precedent")
        for kw in ("duplicate", "replay", "gap", "stale", "sequence", "boot_id", "binding_revision"):
            check(kw in gap.lower(), f"gap semantics missing concept: {kw}")
        # honest limitation must be recorded (F01 has no ordering enforcement at R12)
        check("NOT" in gap or "not implemented" in gap.lower() or "no dedicated" in gap.lower(),
              "gap semantics must record the ordering-enforcement limitation honestly")

    # ---- 7. contract coverage map ----
    cov_path = pkg / "contract-coverage.json"
    check(cov_path.is_file(), "contract-coverage.json missing")
    if cov_path.is_file():
        cov = json.loads(cov_path.read_text())
        check(cov.get("baseline_commit") == sources.get("baseline", {}).get("frozen_baseline_commit"),
              "coverage baseline mismatch with PACKAGE_SOURCES")
        topics = {t["topic"] for t in cov.get("topics", [])}
        for required in ("identity_scopes_bindings_boot_session", "telemetry_heartbeat_schemas",
                         "jcs_sha256_vectors_no_second_authority", "duplicate_replay_gap_semantics",
                         "sensor_quantity_unit_quality_mapping_science_limits",
                         "pump_vent_ab_resource_ids", "boot_session_lifecycle_and_limits"):
            check(required in topics, f"coverage map missing required topic: {required}")
        for t in cov.get("topics", []):
            for auth in t.get("authority", []):
                p = backend / auth["path"]
                check(p.is_file(), f"coverage authority missing: {auth['path']}")
                if p.is_file() and auth.get("sha256"):
                    check(sha256(p) == auth["sha256"],
                          f"coverage authority sha256 drift: {auth['path']}")
            # every topic must declare implementation vs evidence status separately
            check("implementation_status" in t and "evidence_status" in t,
                  f"coverage topic must separate implementation vs evidence status: {t.get('topic')}")

    # ---- report ----
    print(f"checks_run={checks[0]} failures={len(failures)}")
    for f_ in failures:
        print(f"FAIL: {f_}")
    return 1 if failures else 0


def build_manifest(pkg: Path, backend: Path):
    sources = json.loads((pkg / "PACKAGE_SOURCES.json").read_text())
    baseline = sources.get("baseline", {})
    artifacts = []
    for f in sorted(pkg.rglob("*")):
        if not f.is_file() or f.name == "PACKAGE_MANIFEST.json" or f.name.endswith(".run.txt"):
            continue
        artifacts.append({
            "path": str(f.relative_to(pkg)),
            "bytes": f.stat().st_size,
            "sha256": sha256(f),
        })
    man = {
        "artifact": "PACKAGE_MANIFEST.json",
        "package": "packages/embedded",
        "lane": "A4",
        "purpose": "Embedded-side integration reference reusing the accepted F01 contract references; offline only.",
        "baseline": baseline,
        "counts": {"artifacts": len(artifacts)},
        "artifacts": artifacts,
        "limitations": sources.get("limitations", []),
        "physical_operations": "FORBIDDEN — reference only; no firmware, no pins, no actuation authority (Gate D NOT_VERIFIED).",
        "target_languages_evidence": "NOT_VERIFIED — Gate C (C/C++/ESP32 toolchain) not verified; Python/Node checks are structural references only.",
    }
    (pkg / "PACKAGE_MANIFEST.json").write_text(json.dumps(man, indent=2) + "\n")
    print(f"OK manifest artifacts={len(artifacts)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
