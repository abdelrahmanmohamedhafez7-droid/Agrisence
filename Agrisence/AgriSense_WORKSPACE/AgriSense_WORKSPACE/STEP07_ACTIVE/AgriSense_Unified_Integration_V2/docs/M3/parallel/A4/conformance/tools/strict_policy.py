#!/usr/bin/env python3
"""A4-R1 strict acceptance policy helpers (R03) — shared by the primary runner
and the tooling/manifest control scripts.

STRICT_ACCEPTANCE semantics:
  * every mandatory result must execute and PASS;
  * any SKIP is a failure (STRICT_MANDATORY_SKIP) — skipped mandatory controls
    can never masquerade as acceptance;
  * any FAIL is a failure;
  * required evidence files must exist and validate (STRICT_EVIDENCE_MISSING /
    STRICT_EVIDENCE_INVALID);
  * exit code is nonzero on ANY mandatory failure or skip.

PARTIAL_DIAGNOSTIC semantics:
  * SKIPs are permitted but must carry an explicit reason and are clearly
    reported as incomplete coverage;
  * a partial result is NEVER interchangeable with a strict acceptance record.
"""
from __future__ import annotations

import json
from pathlib import Path

SIG_STRICT_SKIP = "STRICT_MANDATORY_SKIP"
SIG_STRICT_CHECKER_FAIL = "STRICT_MANDATORY_CHECKER_FAILURE"
SIG_EVIDENCE_MISSING = "STRICT_EVIDENCE_MISSING"
SIG_EVIDENCE_INVALID = "STRICT_EVIDENCE_INVALID"


def apply_strict_policy(results: list[tuple[str, str, str]]) -> tuple[int, int, int, list[str]]:
    """(passed, failed, skipped, failure_details) under STRICT policy.
    `results` entries are (status, name, detail) with status in PASS/FAIL/SKIP."""
    failed = [r for r in results if r[0] == "FAIL"]
    skipped = [r for r in results if r[0] == "SKIP"]
    passed = [r for r in results if r[0] == "PASS"]
    details = [f"{SIG_STRICT_CHECKER_FAIL}: {n}: {d}" for _, n, d in failed]
    details += [f"{SIG_STRICT_SKIP}: {n}: {d}" for _, n, d in skipped]
    return len(passed), len(failed), len(skipped), details


def verify_required_evidence(paths: list[Path], json_paths: set[Path] | None = None) -> list[str]:
    """Required-evidence verification: existence for every required path plus
    JSON parse validity for .json files and explicitly-listed json_paths.
    Returns a list of failure strings (empty = all valid)."""
    json_paths = set(json_paths or ())
    problems: list[str] = []
    for p in paths:
        if not p.is_file():
            problems.append(f"{SIG_EVIDENCE_MISSING}: {p}")
            continue
        if p.suffix == ".json" or p in json_paths:
            try:
                json.loads(p.read_text())
            except Exception as exc:
                problems.append(f"{SIG_EVIDENCE_INVALID}: {p}: {exc}")
    return problems
