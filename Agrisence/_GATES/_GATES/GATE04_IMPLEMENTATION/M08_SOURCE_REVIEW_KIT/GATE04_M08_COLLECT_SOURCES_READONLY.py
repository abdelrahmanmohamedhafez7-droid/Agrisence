#!/usr/bin/env python3
"""AgriSense Gate04 M08 read-only source collector (Python stdlib only).

Creates a new evidence directory under STEP07_ACTIVE/_GATES; never writes to
AgriSense_Unified_Integration_V2 or its protected Step06 reference.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys
from datetime import datetime, timezone
from uuid import uuid4
from zipfile import ZipFile, ZIP_DEFLATED, ZipInfo

EXPECTED_M07 = {
    "api/scoped_v2.py": "2ab82e2cb640a40e2a720632385634e3af4eccb42da093df2fc0d5557f1723ff",
    "services/scoped_coordination.py": "6aed4fc40d13b2b6492bf0e60b416fb5c9f20f82cd0c702e857e36d59735cda7",
    "tests/test_gate04_scoped_coordination_m07.py": "ff6c819cb9f124fe5656732434ecb305ebad31d950ee6167ad68dbacde3bee2b",
}
REQUIRED = {
    "api/app.py", "api/unified_workflow.py", "api/scoped_v2.py",
    "services/scoped_coordination.py", "services/scoped_readings.py",
    "services/scoped_climate.py", "services/scoped_rule3.py",
    "services/decision_fusion.py", "services/weather_context.py",
    "rules/rule4_dynamic.py", "rules/common.py",
    "config/profiles_dynamic_draft.json",
    "tests/test_gate04_scoped_coordination_m07.py",
    "tests/test_gate04_scoped_rule3_m06.py",
    "tests/test_gate04_scoped_inference_m05.py",
}
CODE_FOLDERS = ("api", "services", "rules", "iot", "controllers", "tests", "config", "models")
SINGLE_FILES = ("main.py", "config/workflow_graph.json", "config/profiles_dynamic_draft.json",
                "vendor/rules/weather_openmeteo.py")
MAX_SINGLE_BYTES = 1024 * 1024
MAX_TOTAL_BYTES = 15 * 1024 * 1024
MAX_FILES = 1200
# Avoid packaging obvious embedded credentials; environment variable references do not trigger.
SECRET_MARKERS = (
    re.compile(rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    re.compile(rb"\b(?:sk-[A-Za-z0-9_-]{25,}|ghp_[A-Za-z0-9_]{28,}|github_pat_[A-Za-z0-9_]{28,})\b"),
    re.compile(rb"(?im)^\s*(?:api_key|password|secret_key|access_token)\s*=\s*['\"][^'\"\r\n]{10,}['\"]\s*(?:#.*)?$"),
)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_json(path: Path) -> dict:
    obj = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(obj, dict):
        raise ValueError(f"Expected JSON object: {path.name}")
    return obj


def safe_file(project: Path, rel: str) -> Path:
    path = project / Path(rel)
    if path.is_symlink() or not path.is_file():
        raise RuntimeError(f"Missing or symlink source file: {rel}")
    if not path.resolve().is_relative_to(project.resolve()):
        raise RuntimeError(f"Source escapes project root: {rel}")
    return path


def check_m07(evidence: dict, real: dict) -> None:
    if evidence.get("gate") != "GATE04_IMPLEMENTATION" or evidence.get("result") != "PASS":
        raise RuntimeError("M07 regression evidence is not PASS")
    if evidence.get("slice") != "M07_SCOPED_RULE3_RULE4_COORDINATION_PREVIEW":
        raise RuntimeError("Unexpected M07 regression evidence slice")
    if evidence.get("static_passed") is not True or evidence.get("full_test_exit_code") != 0:
        raise RuntimeError("M07 test run not fully passing")
    if evidence.get("pytest_passed", 0) < 489:
        raise RuntimeError("M07 result has fewer than the accepted 489 passing tests")
    if evidence.get("physical_actuation_enabled") is not False:
        raise RuntimeError("Physical actuation must be disabled")
    if real.get("slice") != "M07_REAL_MODELS_SCOPED_COORDINATION" or real.get("result") != "PASS":
        raise RuntimeError("M07 real-model evidence is not PASS")
    if real.get("hardware_used") is not False or real.get("real_model_artifacts") is not True:
        raise RuntimeError("Real smoke evidence is incomplete or hardware state unsafe")
    for crop in ("cucumber", "tomato"):
        x = real.get("results", {}).get(crop, {})
        if x.get("status") != "PASS" or x.get("physical_command_sent") is not False:
            raise RuntimeError(f"Real model smoke or physical safety failed: {crop}")
        if x.get("rule4_decision") != "blocked_unverified_threshold":
            raise RuntimeError(f"Expected Rule4 protection not witnessed: {crop}")


def collect(project: Path) -> tuple[dict[str, bytes], list[str]]:
    candidates: set[str] = set(REQUIRED) | set(SINGLE_FILES)
    for dirname in CODE_FOLDERS:
        directory = project / dirname
        if directory.is_symlink():
            raise RuntimeError(f"Symlink top-level source dir is not allowed: {dirname}")
        if directory.is_dir():
            for file in directory.rglob("*.py"):
                if file.is_file() and not file.is_symlink():
                    candidates.add(file.relative_to(project).as_posix())
    if len(candidates) > MAX_FILES:
        raise RuntimeError("Too many candidates; review the source tree manually")

    output: dict[str, bytes] = {}
    notices: list[str] = []
    size = 0
    for rel in sorted(candidates):
        try:
            path = safe_file(project, rel)
        except RuntimeError:
            if rel in REQUIRED:
                raise
            notices.append(f"OPTIONAL_NOT_FOUND_OR_UNSAFE: {rel}")
            continue
        if path.suffix != ".py" and rel not in SINGLE_FILES and rel not in REQUIRED:
            continue
        if path.stat().st_size > MAX_SINGLE_BYTES:
            if rel in REQUIRED:
                raise RuntimeError(f"Required source file too large, inspect manually: {rel}")
            notices.append(f"SKIPPED_OVERSIZE: {rel}")
            continue
        data = path.read_bytes()
        if any(expr.search(data) for expr in SECRET_MARKERS):
            if rel in REQUIRED:
                raise RuntimeError(f"Potential secret in required file; do NOT upload before manual review: {rel}")
            notices.append(f"SKIPPED_POTENTIAL_SECRET: {rel}")
            continue
        size += len(data)
        if size > MAX_TOTAL_BYTES:
            raise RuntimeError("Source-only archive exceeds maximum allowed size")
        output[rel] = data
    missing = REQUIRED - output.keys()
    if missing:
        raise RuntimeError("Required source files missing: " + ", ".join(sorted(missing)))
    for rel, expected in EXPECTED_M07.items():
        if sha256(output[rel]) != expected:
            raise RuntimeError(f"M07 source SHA-256 mismatch: {rel}; STOP before M08")
    return output, notices


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only source-only M08 handoff collector")
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--m07-evidence", type=Path, required=True)
    parser.add_argument("--m07-real-evidence", type=Path, required=True)
    args = parser.parse_args()
    project = args.project.resolve(strict=True)
    if project.name != "AgriSense_Unified_Integration_V2" or project.parent.name != "STEP07_ACTIVE":
        raise RuntimeError("Expected STEP07_ACTIVE\\AgriSense_Unified_Integration_V2, not another baseline")
    gates = project.parent / "_GATES"
    if not gates.is_dir() or gates.is_symlink():
        raise RuntimeError("Expected existing STEP07_ACTIVE\\_GATES directory")
    m07dir = gates / "GATE04_IMPLEMENTATION" / "M07_COORDINATION_PREVIEW"
    for label, file, name in (("regression", args.m07_evidence, "GATE04_M07_WINDOWS_EVIDENCE.json"),
                              ("real", args.m07_real_evidence, "GATE04_M07_REAL_MODELS_WINDOWS_EVIDENCE.json")):
        if file.name != name or not file.is_file() or file.parent.resolve() != m07dir.resolve():
            raise RuntimeError(f"Wrong {label} evidence location; use M07_COORDINATION_PREVIEW\\{name}")
    check_m07(read_json(args.m07_evidence), read_json(args.m07_real_evidence))
    sources, notices = collect(project)
    manifest = {
        "purpose": "M08_SOURCE_REVIEW_NOT_M08_IMPLEMENTATION",
        "source": "AgriSense Step07 active project only",
        "previous_gate": "Gate04 M07 PASS (489 passed, real cucumber/tomato smoke)",
        "project_modified": False,
        "source_only": True,
        "model_weights_included": False,
        "sample_data_included": False,
        "files": [{"path": k, "sha256": sha256(v), "bytes": len(v)} for k, v in sorted(sources.items())],
        "notices": notices,
    }
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_UTC")
    output_dir = gates / "GATE04_IMPLEMENTATION" / f"M08_SOURCE_REVIEW_{timestamp}_{uuid4().hex[:8]}"
    output_dir.mkdir(parents=True, exist_ok=False)
    output_zip = output_dir / "AgriSense_M08_SOURCE_ONLY_FOR_REVIEW.zip"
    temp_zip = output_dir / "source_review.partial"
    try:
        with ZipFile(temp_zip, "w", compression=ZIP_DEFLATED, compresslevel=9) as z:
            for rel, data in sorted(sources.items()):
                info = ZipInfo("source/" + rel, date_time=(2026, 11, 18, 0, 0, 0))
                info.compress_type = ZIP_DEFLATED
                z.writestr(info, data)
            z.writestr("SOURCE_SHA256_MANIFEST.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
            z.writestr("README_FIRST.txt",
                       "READ-ONLY M08 SOURCE REVIEW. No model weights, training data, or real device commands.\n"
                       "Review source files for credentials/privacy before sharing. This is NOT an installer.\n")
        # Catch project changes during collection (without writing to project).
        for rel, prior_data in sources.items():
            if sha256(safe_file(project, rel).read_bytes()) != sha256(prior_data):
                raise RuntimeError(f"Project source changed concurrently during collection: {rel}")
        temp_zip.replace(output_zip)
        (output_dir / "SOURCE_BUNDLE_SHA256.txt").write_text(
            f"{sha256(output_zip.read_bytes())}  {output_zip.name}\n", encoding="ascii")
        (output_dir / "COLLECTION_SUMMARY.json").write_text(
            json.dumps({"result": "PASS", "source_count": len(sources),
                        "zip_name": output_zip.name, "zip_sha256": sha256(output_zip.read_bytes()),
                        "notices": notices, "project_modified": False}, indent=2) + "\n",
            encoding="utf-8")
    except Exception:
        temp_zip.unlink(missing_ok=True)
        raise
    print("GATE04 M08 READ-ONLY SOURCE COLLECTION: PASS")
    print(f"FILE COUNT: {len(sources)}")
    print(f"M08 REVIEW ZIP: {output_zip}")
    print(f"SHA256: {sha256(output_zip.read_bytes())}")
    print("PROJECT EDITED: NO")
    print("M08 CODE IMPLEMENTED: NO — source review needed first")
    if notices:
        print(f"NOTICES: {len(notices)} (see COLLECTION_SUMMARY.json)")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"M08 SOURCE COLLECTION: STOP — {exc}", file=sys.stderr)
        sys.exit(1)
