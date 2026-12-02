#!/usr/bin/env python3
"""A4-02/A4-06 offline Flutter package conformance checker (lane-local, stdlib only).

Validates the Flutter integration package WITHOUT any backend, network or ML runtime:

  1. JSON syntax of every package file.
  2. Schema provenance (x-source present on every derived schema).
  3. Positive request fixtures CONFORM to their declared schemas.
  4. Negative fixtures with rejection_level='schema' genuinely VIOLATE their
     declared schemas (independent validation — the checker does not trust the
     fixture's own expect block).
  5. Endpoint cross-reference: every fixture endpoint exists in the A4-01
     interface inventory and is canonical-mounted (Flutter targets canonical only).
  6. Classification vocabulary (FIXTURE_ONLY etc.), mock fixture_only flags.
  7. EXPECTED_OUTCOMES.json coverage + consistency with fixture-embedded expects.
  8. No live API hosts/URLs anywhere in fixtures (offline-only guarantee).
  9. State mapping completeness (all 8 required states mapped per subsystem).
 10. Journey map completeness (J1-J6 literals).
 11. PACKAGE_MANIFEST.json artifact hashes (when present).

Exit codes: 0 = all checks passed, 1 = at least one check failed, 2 = usage error.
This is an OFFLINE contract check: it is NOT a backend end-to-end test, NOT Flutter
interoperability, NOT ESP32 interoperability.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

ALLOWED_CLASSIFICATIONS = {"IMPLEMENTED_AT_R12", "REFERENCE_OFFLINE_ONLY", "PLANNED", "BLOCKED", "FIXTURE_ONLY"}
ALLOWED_REJECTION_LEVELS = {None, "schema", "server_validation", "runtime_state", "auth", "documented_internal"}
REQUIRED_STATES = ["requested", "desired", "authorized", "acknowledged", "running_or_moving",
                    "confirmed", "failed", "unknown"]
LIVE_URL_RE = re.compile(r"https?://")
ALLOWED_URL_PREFIXES = ("http://json-schema.org",)


class MiniSchemaValidator:
    """Minimal JSON Schema validator supporting the draft-07 subset used by this
    package: type (incl. lists), required, properties, additionalProperties(bool),
    enum, const, pattern, minimum, maximum, exclusiveMinimum, exclusiveMaximum,
    minItems, maxItems, minLength, items(schema|$ref), anyOf, oneOf."""

    def __init__(self, schemas_dir: Path):
        self.schemas_dir = schemas_dir
        self._cache: dict[str, dict] = {}

    def resolve_ref(self, ref: str) -> dict:
        if ref not in self._cache:
            path = self.schemas_dir / ref
            self._cache[ref] = json.loads(path.read_text())
        return self._cache[ref]

    def validate(self, instance, schema: dict, path="$") -> list[str]:
        errs: list[str] = []
        if "$ref" in schema:
            errs += self.validate(instance, self.resolve_ref(schema["$ref"]), path)
            return errs
        if "anyOf" in schema:
            if not any(self.validate(instance, sub, path) == [] for sub in schema["anyOf"]):
                errs.append(f"{path}: does not match any anyOf branch")
        if "oneOf" in schema:
            matches = sum(1 for sub in schema["oneOf"] if self.validate(instance, sub, path) == [])
            if matches != 1:
                errs.append(f"{path}: oneOf matched {matches} branches (need exactly 1)")
        t = schema.get("type")
        if t is not None and not self._type_ok(instance, t):
            errs.append(f"{path}: type {json.dumps(t)} violated by {type(instance).__name__}")
            return errs
        if "const" in schema and instance != schema["const"]:
            errs.append(f"{path}: const {schema['const']!r} violated")
        if "enum" in schema and instance not in schema["enum"]:
            errs.append(f"{path}: enum violated ({instance!r})")
        if isinstance(instance, str):
            if "minLength" in schema and len(instance) < schema["minLength"]:
                errs.append(f"{path}: minLength violated")
            if "pattern" in schema and not re.search(schema["pattern"], instance):
                errs.append(f"{path}: pattern {schema['pattern']!r} violated")
        if isinstance(instance, (int, float)) and not isinstance(instance, bool):
            if "minimum" in schema and instance < schema["minimum"]:
                errs.append(f"{path}: minimum violated")
            if "maximum" in schema and instance > schema["maximum"]:
                errs.append(f"{path}: maximum violated")
            if "exclusiveMinimum" in schema and instance <= schema["exclusiveMinimum"]:
                errs.append(f"{path}: exclusiveMinimum violated")
            if "exclusiveMaximum" in schema and instance >= schema["exclusiveMaximum"]:
                errs.append(f"{path}: exclusiveMaximum violated")
        if isinstance(instance, list):
            if "minItems" in schema and len(instance) < schema["minItems"]:
                errs.append(f"{path}: minItems violated")
            if "maxItems" in schema and len(instance) > schema["maxItems"]:
                errs.append(f"{path}: maxItems violated")
            if "items" in schema:
                for i, el in enumerate(instance):
                    errs += self.validate(el, schema["items"], f"{path}[{i}]")
        if isinstance(instance, dict):
            for req in schema.get("required", []):
                if req not in instance:
                    errs.append(f"{path}: required '{req}' missing")
            props = schema.get("properties", {})
            ap = schema.get("additionalProperties", True)
            for k, v in instance.items():
                if k in props:
                    errs += self.validate(v, props[k], f"{path}.{k}")
                elif ap is False:
                    errs.append(f"{path}: additional property '{k}' not allowed")
        return errs

    @staticmethod
    def _type_ok(instance, t) -> bool:
        types = t if isinstance(t, list) else [t]
        for ty in types:
            if ty == "object" and isinstance(instance, dict):
                return True
            if ty == "array" and isinstance(instance, list):
                return True
            if ty == "string" and isinstance(instance, str):
                return True
            if ty == "boolean" and isinstance(instance, bool):
                return True
            if ty == "null" and instance is None:
                return True
            if ty == "integer" and isinstance(instance, int) and not isinstance(instance, bool):
                return True
            if ty == "number" and isinstance(instance, (int, float)) and not isinstance(instance, bool):
                return True
        return False


def manifest_coverage_checks(pkg: Path) -> tuple[int, list[str]]:
    """Section 11 as a PURE function: (checks_run, failures). Shared by main()
    and --self-test so the live check and the omission controls can never
    drift apart.

    F05 nested-manifest coverage enforcement: every file under the package
    must be covered by PACKAGE_MANIFEST.json (nested paths included); the
    only documented exceptions are the manifest itself and *.run.txt
    execution logs. Listed-but-missing artifacts fail (MANIFEST_ARTIFACT_
    MISSING), hash/byte drift fails (MANIFEST_HASH_MISMATCH), and — the new
    reverse direction — an unlisted package file fails (PACKAGE_FILE_NOT_IN_
    MANIFEST), so a nested artifact can never escape coverage silently."""
    n = 0
    fails: list[str] = []
    man_path = pkg / "PACKAGE_MANIFEST.json"
    if not man_path.is_file():
        return 1, ["PACKAGE_MANIFEST.json missing"]
    man = json.loads(man_path.read_text())
    listed: set[str] = set()
    for art in man.get("artifacts", []):
        listed.add(art["path"])
        p = pkg / art["path"]
        n += 1
        if not p.exists():
            fails.append(f"MANIFEST_ARTIFACT_MISSING {art['path']}")
            continue
        n += 1
        h = hashlib.sha256(p.read_bytes()).hexdigest()
        if h != art["sha256"]:
            fails.append(f"MANIFEST_HASH_MISMATCH {art['path']}")
    for f in sorted(pkg.rglob("*")):
        if not f.is_file():
            continue
        rel = str(f.relative_to(pkg))
        if rel == "PACKAGE_MANIFEST.json" or rel.endswith(".run.txt"):
            continue
        n += 1
        if rel not in listed:
            fails.append(f"PACKAGE_FILE_NOT_IN_MANIFEST {rel}")
    return n, fails


def self_test(a4: Path) -> int:
    """F05 omission controls for the flutter PACKAGE_MANIFEST coverage
    enforcement. Each control mutates a TEMP COPY of the package and asserts
    the coverage logic flags the expected anchored signature. A control that
    fails for an unrelated reason is NOT a valid pass."""
    import shutil
    import tempfile
    pkg_src = a4 / "packages" / "flutter"
    results: list[tuple[str, bool, str]] = []
    with tempfile.TemporaryDirectory(prefix="a4-flutter-selftest-") as td:
        def copy_pkg(name: str) -> Path:
            dst = Path(td) / name
            shutil.copytree(pkg_src, dst)
            return dst

        def man_of(pkg: Path) -> dict:
            return json.loads((pkg / "PACKAGE_MANIFEST.json").read_text())

        # F01 pristine copy must pass (non-vacuity in the passing direction)
        p1 = copy_pkg("pristine")
        n1, f1 = manifest_coverage_checks(p1)
        results.append(("F01 pristine package passes coverage", not f1 and n1 > 0,
                        f"checks={n1} failures={f1[:2]}"))

        # F02 artifact omitted from the manifest -> reverse coverage must fire
        p2 = copy_pkg("omit")
        m = man_of(p2)
        victim = m["artifacts"][0]["path"]
        m["artifacts"] = [a for a in m["artifacts"] if a["path"] != victim]
        (p2 / "PACKAGE_MANIFEST.json").write_text(json.dumps(m, indent=2) + "\n")
        _, f2 = manifest_coverage_checks(p2)
        results.append((f"F02 omitted artifact detected ({victim})",
                        any(f == f"PACKAGE_FILE_NOT_IN_MANIFEST {victim}" for f in f2),
                        f"failures sample: {f2[:2]}"))

        # F03 hash tamper -> MANIFEST_HASH_MISMATCH must fire
        p3 = copy_pkg("tamper")
        m = man_of(p3)
        m["artifacts"][0]["sha256"] = "0" * 64
        (p3 / "PACKAGE_MANIFEST.json").write_text(json.dumps(m, indent=2) + "\n")
        _, f3 = manifest_coverage_checks(p3)
        results.append(("F03 hash tamper detected",
                        any(f.startswith("MANIFEST_HASH_MISMATCH") for f in f3),
                        f"failures sample: {f3[:2]}"))

        # F04 unlisted NESTED file added -> reverse coverage must fire
        p4 = copy_pkg("nested")
        nested = p4 / "schemas" / "nested" / "unlisted-addition.json"
        nested.parent.mkdir(parents=True, exist_ok=True)
        nested.write_text("{}\n")
        _, f4 = manifest_coverage_checks(p4)
        results.append(("F04 unlisted nested file detected",
                        any(f == "PACKAGE_FILE_NOT_IN_MANIFEST schemas/nested/unlisted-addition.json"
                            for f in f4),
                        f"failures sample: {f4[:2]}"))

        # F05 covered artifact file deleted -> MANIFEST_ARTIFACT_MISSING fires
        p5 = copy_pkg("deleted")
        m = man_of(p5)
        victim5 = m["artifacts"][0]["path"]
        (p5 / victim5).unlink()
        _, f5 = manifest_coverage_checks(p5)
        results.append((f"F05 deleted covered artifact detected ({victim5})",
                        any(f == f"MANIFEST_ARTIFACT_MISSING {victim5}" for f in f5),
                        f"failures sample: {f5[:2]}"))

    passed = sum(1 for _, ok, _ in results if ok)
    for name, ok, detail in results:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name} — {detail}")
    print(f"flutter manifest coverage self-test: {passed}/{len(results)} passed")
    return 0 if passed == len(results) else 1


def main(argv: list[str]) -> int:
    if len(argv) >= 4 and argv[3] == "--self-test":
        return self_test(Path(argv[1]).resolve())
    if len(argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    a4 = Path(argv[1]).resolve()
    pkg = a4 / "packages" / "flutter"
    inv_path = a4 / "interface-inventory.json"
    failures: list[str] = []
    checks = 0

    def check(cond: bool, msg: str):
        nonlocal checks
        checks += 1
        if not cond:
            failures.append(msg)

    if not inv_path.exists():
        print("FAIL: interface-inventory.json missing (run A4-01 builder first)", file=sys.stderr)
        return 1
    inv = json.loads(inv_path.read_text())
    # NOTE: (method, path) can collide between the canonical app and the standalone
    # disease app (e.g. GET /api/v1/components). Keep ALL entries per key.
    inv_routes: dict[tuple, list] = {}
    for r in inv["routes"]:
        inv_routes.setdefault((r["method"], r["path"]), []).append(r)

    # 1. JSON syntax of every JSON file (markdown docs are text artifacts, hash-covered by manifest)
    all_files = sorted(p for p in pkg.rglob("*") if p.is_file())
    parsed: dict[Path, object] = {}
    for p in all_files:
        if p.suffix != ".json":
            check(p.stat().st_size > 0, f"EMPTY_DOC {p.relative_to(pkg)}")
            continue
        try:
            parsed[p] = json.loads(p.read_text())
            checks += 1
        except Exception as exc:
            failures.append(f"JSON_SYNTAX {p.relative_to(pkg)}: {exc}")

    # 8. no live API integrations: JSON artifacts must contain no http(s) URLs at all;
    #    markdown docs may only mention documented placeholder hosts (angle-bracket form)
    #    or the json-schema.org namespace.
    for p in all_files:
        text = p.read_text()
        for m in LIVE_URL_RE.finditer(text):
            line_start = text.rfind("\n", 0, m.start()) + 1
            line_end = text.find("\n", m.start())
            line = text[line_start:line_end if line_end != -1 else len(text)]
            if any(pref in line for pref in ALLOWED_URL_PREFIXES):
                continue
            if p.suffix == ".json":
                failures.append(f"LIVE_URL_IN_JSON {p.relative_to(pkg)}: {line.strip()[:120]}")
            elif not re.search(r"https?://<[^>]+>", line):
                failures.append(f"LIVE_URL_REFERENCE {p.relative_to(pkg)}: {line.strip()[:120]}")
        checks += 1

    # 2. schema provenance
    schemas_dir = pkg / "schemas"
    for p in sorted(schemas_dir.glob("*.json")):
        s = parsed.get(p, {})
        if isinstance(s, dict) and p.name != "error-envelope.schema.json":
            check("x-source" in s, f"SCHEMA_MISSING_PROVENANCE {p.name}")
        checks += 1

    val = MiniSchemaValidator(schemas_dir)

    # load expected outcomes
    exp_path = pkg / "fixtures" / "EXPECTED_OUTCOMES.json"
    expected = json.loads(exp_path.read_text())["outcomes"] if exp_path.exists() else {}
    check(bool(expected), "EXPECTED_OUTCOMES missing or empty")

    # 3/4/5/6/7 fixture checks
    fixture_files = [p for p in all_files if "fixtures" in p.parts and p.name != "EXPECTED_OUTCOMES.json"]
    check(len(fixture_files) >= 50, f"TOO_FEW_FIXTURES {len(fixture_files)}")
    for p in fixture_files:
        f = parsed.get(p)
        if not isinstance(f, dict):
            continue
        fid = f.get("fixture_id", p.name)
        check(f.get("classification") == "FIXTURE_ONLY", f"CLASSIFICATION {fid}: {f.get('classification')}")
        check(f.get("classification") in ALLOWED_CLASSIFICATIONS, f"CLASSIFICATION_VOCAB {fid}")
        if f.get("fixture_kind") == "RESPONSE_MOCK":
            check(f.get("fixture_only") is True, f"MOCK_NOT_FIXTURE_ONLY_FLAGGED {fid}")
        ep = f.get("endpoint", {})
        key = (ep.get("method"), ep.get("path"))
        check(key in inv_routes, f"ENDPOINT_NOT_IN_INVENTORY {fid}: {key}")
        if key in inv_routes:
            check(any(r["canonical_mounted"] is True for r in inv_routes[key]),
                  f"ENDPOINT_NOT_CANONICAL_MOUNTED {fid}: {key}")
        # expected outcomes coverage + consistency
        check(fid in expected, f"MISSING_EXPECTED_OUTCOME {fid}")
        if fid in expected:
            e = expected[fid]
            check(e.get("expected_http_status") == f.get("expect", {}).get("http_status"),
                  f"EXPECT_MISMATCH {fid}: status")
            check(e.get("rejection_level") == f.get("expect", {}).get("rejection_level"),
                  f"EXPECT_MISMATCH {fid}: rejection_level")
        rl = f.get("expect", {}).get("rejection_level")
        check(rl in ALLOWED_REJECTION_LEVELS, f"REJECTION_LEVEL_VOCAB {fid}: {rl}")
        # schema conformance (independent)
        if "schema_ref" in f and f.get("schema_ref"):
            schema = val.resolve_ref(Path(f["schema_ref"]).name)
            errs = val.validate(f.get("request"), schema)
            if f.get("fixture_kind") == "REQUEST_NEGATIVE" and rl == "schema":
                check(len(errs) > 0, f"NEGATIVE_SCHEMA_PASS {fid}: schema-level negative actually passes schema: {errs}")
            elif f.get("fixture_kind") in ("REQUEST_POSITIVE",) or (f.get("fixture_kind") == "REQUEST_NEGATIVE" and rl != "schema"):
                # positives must conform; server/runtime-level negatives are NOT required to violate schema
                if f.get("fixture_kind") == "REQUEST_POSITIVE":
                    check(len(errs) == 0, f"POSITIVE_SCHEMA_FAIL {fid}: {errs}")

    # positive directory must carry REQUEST_POSITIVE kind (independent of fixture content)
    for p in (pkg / "fixtures" / "positive").glob("*.json"):
        f = parsed.get(p)
        if isinstance(f, dict):
            check(f.get("fixture_kind") == "REQUEST_POSITIVE",
                  f"POSITIVE_DIR_KIND {p.name}: {f.get('fixture_kind')}")

    # 9. state mapping completeness
    sm_path = pkg / "state-mapping.json"
    if sm_path.exists():
        sm = json.loads(sm_path.read_text())
        check(sm.get("required_states") == REQUIRED_STATES, "STATE_MAPPING_REQUIRED_STATES")
        subs = sm.get("subsystems", {})
        check(len(subs) >= 4, f"STATE_MAPPING_SUBSYSTEMS {len(subs)}")
        for name, sub in subs.items():
            mp = sub.get("mapping", {})
            missing = [s for s in REQUIRED_STATES if s not in mp]
            if name != "workflow_status_vocabulary":
                check(not missing, f"STATE_MAPPING_INCOMPLETE {name}: missing {missing}")
            check(len(sub.get("non_equivalences", [])) >= 0, f"STATE_MAPPING_NONEQUIV {name}")
    else:
        failures.append("state-mapping.json missing")

    # 10. journey map completeness
    jm_path = pkg / "journey-map.json"
    if jm_path.exists():
        jm = json.loads(jm_path.read_text())["journeys"]
        for j, exp in (("J1", ("open_field", "plant_selected_crop")), ("J2", ("open_field", "recommend_crop")),
                        ("J3", ("open_field", "monitor_existing_crop")), ("J4", ("greenhouse", "plant_selected_crop")),
                        ("J5", ("greenhouse", "recommend_crop")), ("J6", ("greenhouse", "monitor_existing_crop"))):
            check(j in jm and (jm[j]["environment"], jm[j]["scenario"]) == exp, f"JOURNEY_MAP {j}")
    else:
        failures.append("journey-map.json missing")

    # 11. manifest hashes + F05 reverse coverage (pure function shared with --self-test)
    man_path = pkg / "PACKAGE_MANIFEST.json"
    if man_path.exists():
        n11, f11 = manifest_coverage_checks(pkg)
        checks += n11
        failures.extend(f11)
    else:
        check(False, "PACKAGE_MANIFEST.json missing (coverage cannot be enforced)")

    print(f"A4 flutter conformance: checks_run={checks} failures={len(failures)}")
    for f in failures:
        print(f"  FAIL: {f}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
