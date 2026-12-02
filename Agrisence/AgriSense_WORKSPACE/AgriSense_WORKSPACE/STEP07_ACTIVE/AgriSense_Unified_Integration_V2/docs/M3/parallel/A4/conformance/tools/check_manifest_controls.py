#!/usr/bin/env python3
"""
A4-R1 artifact-manifest scope + tamper controls (R05).

Validates the manifest checker POLICY on lane-private temp copies of
source-evidence-manifest.json (the real manifest is only ever read):

  scope      — every manifest entry must exist on disk inside the lane;
               required lane artifact classes the manifest omits FAIL it
               (measured totals, never hardcoded counts); the manifest must
               NOT contain a self-referential entry; the historical
               '37 artifacts verified' log line is PRESERVED evidence and is
               explicitly reconciled (the live count is measured, not forced).
  tamper     — missing required file, unlisted required artifact, missing
               nested entry, invalid hash, invalid size, duplicate identity,
               unsafe traversal (../ escape), unexpected exclusion.

Each control mutates a temp copy, runs the SAME validation function the
controls exercise, and asserts the expected failure signature is raised
(or, for the compliant-baseline control, that nothing is raised).

Run:  python3 check_manifest_controls.py <a4_dir>
Exit: 0 = all controls PASS; 1 = any control fails.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

SIG_MISSING = "MANIFEST_ENTRY_MISSING_ON_DISK"
SIG_OMITTED = "MANIFEST_REQUIRED_ARTIFACT_OMITTED"
SIG_NESTED = "MANIFEST_NESTED_ENTRY_MISSING"
SIG_HASH = "MANIFEST_HASH_INVALID"
SIG_SIZE = "MANIFEST_SIZE_INVALID"
SIG_DUP = "MANIFEST_DUPLICATE_IDENTITY"
SIG_TRAVERSAL = "MANIFEST_UNSAFE_TRAVERSAL"
SIG_EXCLUSION = "MANIFEST_UNEXPECTED_EXCLUSION"
SIG_SELFREF = "MANIFEST_SELF_REFERENTIAL"

MANIFEST_NAME = "source-evidence-manifest.json"

# Lane artifact classes that MUST appear in the manifest (scope floor).
# Nested paths count: a class is covered when at least one manifest entry
# lives under its top-level directory.
REQUIRED_CLASSES = {
    "inventory": "interface-inventory.json",
    "matrix": "interface-status-matrix.json",
    "flutter": "packages/flutter",
    "embedded": "packages/embedded",
    "gui": "gui-prototype",
    "future_design": "future-design",
    "conformance": "conformance",
    "evidence": "evidence",
    "report": "INTEGRATION_PREPARATION_REPORT.md",
    "packet": "COORDINATION_PACKET.txt",
}


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def validate_manifest(a4: Path, manifest: dict) -> list[str]:
    """The single validation function every control exercises.

    Returns a list of failure strings with anchored signatures.
    """
    fails: list[str] = []
    arts = manifest.get("a4_artifacts", [])
    seen: set[str] = set()
    listed: set[str] = set()

    for a in arts:
        rel = a.get("path", "")
        listed.add(rel)
        if rel in seen:
            fails.append(f"{SIG_DUP}: duplicate entry {rel!r}")
        seen.add(rel)
        p = Path(rel)
        if rel.startswith("/") or ".." in p.parts or p.is_absolute():
            fails.append(f"{SIG_TRAVERSAL}: unsafe path {rel!r}")
            continue
        if rel == MANIFEST_NAME:
            fails.append(f"{SIG_SELFREF}: manifest lists itself ({rel})")
        full = a4 / rel
        if not full.is_file():
            fails.append(f"{SIG_MISSING}: listed entry missing on disk: {rel}")
            continue
        if sha256(full) != a.get("sha256"):
            fails.append(f"{SIG_HASH}: hash mismatch: {rel}")
        if full.stat().st_size != a.get("bytes"):
            fails.append(f"{SIG_SIZE}: size mismatch: {rel}")

    live = {str(q.relative_to(a4)) for q in a4.rglob("*") if q.is_file()}

    for cls, needle in REQUIRED_CLASSES.items():
        if not any(rel == needle or rel.startswith(needle + "/") for rel in listed):
            fails.append(f"{SIG_OMITTED}: required class {cls!r} ({needle}) omitted from manifest")

    excluded = sorted(f for f in live - listed
                      if f != MANIFEST_NAME and "__pycache__" not in Path(f).parts)
    if excluded:
        fails.append(f"{SIG_EXCLUSION}: {len(excluded)} live lane file(s) not listed, "
                     f"e.g. {excluded[:3]}")

    if not any("/" in rel for rel in listed):
        fails.append(f"{SIG_NESTED}: manifest has no nested entries at all "
                     "(flat-only manifests cannot cover lane directories)")
    return fails


def load(a4: Path) -> dict:
    return json.loads((a4 / MANIFEST_NAME).read_text(encoding="utf-8"))


def make_copy(base: Path, tmp: Path, mut, tag: str = "A4") -> Path:
    """Copy the lane into tmp/<tag>, apply mut(manifest_dict) if given, return path."""
    a4 = tmp / tag
    shutil.copytree(base, a4)
    if mut is not None:
        m = load(a4)
        mut(m)
        (a4 / MANIFEST_NAME).write_text(json.dumps(m, indent=2) + "\n", encoding="utf-8")
    return a4


def expect(fails: list[str], sig: str, label: str) -> None:
    if not any(f.startswith(sig) for f in fails):
        raise AssertionError(f"{label}: {sig} NOT raised "
                             f"(got {len(fails)} failure(s): {fails[:3]})")


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    a4 = Path(argv[1]).resolve()

    def c00(tmp: Path) -> None:
        fails = validate_manifest(a4, load(a4))
        if fails:
            raise AssertionError(f"baseline failures: {fails[:5]}")

    def c01(tmp: Path) -> None:
        copy = make_copy(a4, tmp, lambda m: None)
        victim = next(e["path"] for e in load(copy)["a4_artifacts"]
                      if e["path"].startswith("evidence/"))
        (copy / victim).unlink()
        expect(validate_manifest(copy, load(copy)), SIG_MISSING, "C01")

    def c02(tmp: Path) -> None:
        # unlisted required artifact: add a live lane file the manifest omits
        copy = make_copy(a4, tmp, lambda m: None)
        extra = copy / "packages" / "flutter" / "a4-r1-unlisted-probe.txt"
        extra.write_text("probe\n", encoding="utf-8")
        expect(validate_manifest(copy, load(copy)), SIG_EXCLUSION, "C02")

    def c03(tmp: Path) -> None:
        # missing nested entries: drop a nested class's manifest entries, keep
        # the files on disk — the unlisted live files must FAIL as exclusions
        def mut(m):
            m["a4_artifacts"] = [e for e in m["a4_artifacts"]
                                 if not e["path"].startswith("packages/flutter/schemas/")]
        copy = make_copy(a4, tmp, mut)
        fails = validate_manifest(copy, load(copy))
        expect(fails, SIG_EXCLUSION, "C03")  # schema files now unlisted
        # dropping an ENTIRE required class (gui-prototype) must fail the scope floor
        def mut2(m):
            m["a4_artifacts"] = [e for e in m["a4_artifacts"]
                                 if not e["path"].startswith("gui-prototype/")]
        copy2 = make_copy(a4, tmp, mut2, tag="A4b")
        expect(validate_manifest(copy2, load(copy2)), SIG_OMITTED, "C03b")

    def c04(tmp: Path) -> None:
        def mut(m):
            for e in m["a4_artifacts"]:
                if e["path"].endswith(".json"):
                    e["sha256"] = "0" * 64
                    return
        copy = make_copy(a4, tmp, mut)
        expect(validate_manifest(copy, load(copy)), SIG_HASH, "C04")

    def c05(tmp: Path) -> None:
        def mut(m):
            for e in m["a4_artifacts"]:
                if e["path"].endswith(".md"):
                    e["bytes"] = int(e["bytes"]) + 1
                    return
        copy = make_copy(a4, tmp, mut)
        expect(validate_manifest(copy, load(copy)), SIG_SIZE, "C05")

    def c06(tmp: Path) -> None:
        def mut(m):
            if m["a4_artifacts"]:
                m["a4_artifacts"].append(dict(m["a4_artifacts"][0]))
        copy = make_copy(a4, tmp, mut)
        expect(validate_manifest(copy, load(copy)), SIG_DUP, "C06")

    def c07(tmp: Path) -> None:
        def mut(m):
            m["a4_artifacts"].append({"path": "../escape.txt", "sha256": "0" * 64, "bytes": 1})
        copy = make_copy(a4, tmp, mut)
        expect(validate_manifest(copy, load(copy)), SIG_TRAVERSAL, "C07")

    def c08(tmp: Path) -> None:
        def mut(m):
            m["a4_artifacts"].append({"path": MANIFEST_NAME, "sha256": "0" * 64, "bytes": 1})
        copy = make_copy(a4, tmp, mut)
        expect(validate_manifest(copy, load(copy)), SIG_SELFREF, "C08")

    def c09(tmp: Path) -> None:
        # flat-only manifest: no nested entries at all
        def mut(m):
            m["a4_artifacts"] = [e for e in m["a4_artifacts"] if "/" not in e["path"]]
        copy = make_copy(a4, tmp, mut)
        fails = validate_manifest(copy, load(copy))
        expect(fails, SIG_NESTED, "C09")
        expect(fails, SIG_OMITTED, "C09")

    def c10(tmp: Path) -> None:
        # measured totals: the live entry count is MEASURED and reconciled
        # against the preserved historical log line (never forced to match).
        m = load(a4)
        measured = len(m["a4_artifacts"])
        if measured < 1:
            raise AssertionError("C10: measured entry count is zero")
        log = a4 / "evidence" / "a4-06" / "run-all-checks-run.txt"
        if not log.is_file():
            raise AssertionError("C10: historical run log missing (must be preserved)")
        text = log.read_text(encoding="utf-8", errors="replace")
        if "37 artifacts verified" not in text:
            raise AssertionError("C10: historical '37 artifacts verified' log line "
                                 "must be PRESERVED unchanged")
        if str(measured) in text and f"{measured} artifacts verified" in text:
            # the historical log must NOT have been silently updated to the
            # new count — reconciliation happens in the report/packet only.
            raise AssertionError("C10: historical log appears rewritten with the "
                                 "measured count — evidence must stay preserved")

    controls = [
        ("C00 compliant baseline passes validation", c00),
        ("C01 missing required file on disk fails", c01),
        ("C02 unlisted live artifact fails (unexpected exclusion)", c02),
        ("C03 missing nested entries fail (class + exclusion)", c03),
        ("C04 invalid hash fails", c04),
        ("C05 invalid size fails", c05),
        ("C06 duplicate identity fails", c06),
        ("C07 unsafe traversal fails", c07),
        ("C08 self-referential inclusion fails", c08),
        ("C09 flat-only manifest fails (nested coverage)", c09),
        ("C10 measured totals + preserved historical log", c10),
    ]

    passed = 0
    for name, fn in controls:
        try:
            with tempfile.TemporaryDirectory(prefix="a4-r1-manifest-") as tmp:
                fn(Path(tmp))
            passed += 1
            print(f"  [PASS] {name}")
        except AssertionError as e:
            print(f"  [FAIL] {name} — {e}")
    total = len(controls)
    m = load(a4)
    print(f"manifest controls: {passed}/{total} passed; "
          f"measured entries={len(m['a4_artifacts'])} (historical log '37 artifacts verified' preserved)")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))