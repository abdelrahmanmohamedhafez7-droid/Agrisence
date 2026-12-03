"""Fail-closed aggregation for CP01-B-R4 stage evidence.

This module deliberately does not import or launch application code. Its pure
protocol functions are used by the non-application controls in this directory.
A later measured application runner must bind its fresh authority to the exact
candidate head/tree and this module's digest before dispatch.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePosixPath
import re
from typing import Any

_HEX40 = re.compile(r"^[0-9a-f]{40}$")
_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_COMPONENTS = (
    "producer_exit",
    "logging_exit",
    "wrapper_exit",
    "wrapper_verdict",
    "child_attestation",
    "verifier_exit",
    "verifier_semantic_result",
    "postcondition_exit",
    "postcondition_result",
)


@dataclass(frozen=True)
class StageDecision:
    stage_exit: int
    verifier_may_run: bool
    failures: tuple[str, ...]

    def as_dict(self) -> dict[str, Any]:
        return {
            "stage_exit": self.stage_exit,
            "verifier_may_run": self.verifier_may_run,
            "failures": list(self.failures),
            "components": list(_COMPONENTS),
        }


def _integer_exit(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def authority_issues(authority: object, *, head: str, tree: str,
                     protocol_sha256: str, spec_sha256: str | None = None) -> list[str]:
    """Validate the authority envelope before any stage subprocess is started."""
    if not isinstance(authority, dict):
        return ["authority is not a JSON object"]
    issues: list[str] = []
    if authority.get("status") != "PASS":
        issues.append("authority status is not PASS")
    if authority.get("scope") not in {"NON_APPLICATION_CONTROL", "APPLICATION_STAGE"}:
        issues.append("authority scope is missing or invalid")
    if not isinstance(authority.get("attempt_id"), str) or not authority["attempt_id"].strip():
        issues.append("attempt identity is missing")
    if not isinstance(authority.get("nonce"), str) or len(authority["nonce"]) < 16:
        issues.append("fresh attempt nonce is missing")
    if not isinstance(authority.get("created_ns"), int) or isinstance(authority.get("created_ns"), bool):
        issues.append("measured authority timestamp is missing")
    if authority.get("candidate_head") != head or not _HEX40.fullmatch(head):
        issues.append("authority candidate head does not match the executing candidate")
    if authority.get("candidate_tree") != tree or not _HEX40.fullmatch(tree):
        issues.append("authority candidate tree does not match the executing candidate")
    if authority.get("protocol_sha256") != protocol_sha256 or not _HEX64.fullmatch(protocol_sha256):
        issues.append("authority does not bind the exact stage protocol digest")
    if authority.get("scope") == "APPLICATION_STAGE":
        for name in ("runtime_identity_sha256", "protected_before_sha256", "frozen_refs_sha256"):
            value = authority.get(name)
            if not isinstance(value, str) or not _HEX64.fullmatch(value):
                issues.append(f"application authority lacks valid {name}")
        assignment = authority.get("private_assignment_id")
        if not isinstance(assignment, str) or not assignment.strip():
            issues.append("application authority lacks a measured private assignment identity")
        if spec_sha256 is None or authority.get("stage_spec_sha256") != spec_sha256:
            issues.append("application authority does not bind the exact stage specification")
    return issues


def attestation_issues(attestation: object) -> list[str]:
    """Require a real child report and exact assigned/app/store/env/PRAGMA agreement."""
    if not isinstance(attestation, dict):
        return ["child attestation is missing or not an object"]
    if attestation.get("status") != "PASS":
        return ["child attestation status is not PASS"]
    names = ("assigned_database", "environment_database", "app_database",
             "store_database", "pragma_main_database")
    values = [attestation.get(k) for k in names]
    if any(not isinstance(v, str) or not v.startswith("/") for v in values):
        return ["child attestation lacks canonical absolute database identities"]
    if any(PurePosixPath(v).as_posix() != v for v in values):
        return ["child attestation contains non-canonical database paths"]
    if len(set(values)) != 1:
        return ["assigned/app/store/environment/PRAGMA database paths disagree"]
    required = ("child_pid", "parent_pid", "runtime_sha256", "private_root")
    for name in required:
        if name not in attestation:
            return [f"child attestation lacks {name}"]
    if not _integer_exit(attestation.get("child_pid")) or attestation["child_pid"] <= 0:
        return ["child PID is invalid"]
    if not _integer_exit(attestation.get("parent_pid")) or attestation["parent_pid"] <= 0:
        return ["child parent PID is invalid"]
    if attestation["child_pid"] == attestation["parent_pid"]:
        return ["child PID equals parent PID"]
    if not isinstance(attestation.get("runtime_sha256"), str) or not _HEX64.fullmatch(attestation["runtime_sha256"]):
        return ["child runtime digest is invalid"]
    root = attestation.get("private_root")
    if not isinstance(root, str) or not root.startswith("/") or not values[0].startswith(root.rstrip("/") + "/"):
        return ["assigned database is not below the attested private root"]
    return []


def verifier_prerequisites(evidence: object, authority_errors: list[str] | None = None) -> tuple[bool, list[str]]:
    """Gate downstream verification on successful producer, logger and wrapper."""
    if not isinstance(evidence, dict):
        return False, ["stage evidence is not an object"]
    errors = list(authority_errors or [])
    for key in ("producer_exit", "logging_exit", "wrapper_exit"):
        value = evidence.get(key)
        if not _integer_exit(value):
            errors.append(f"{key} is missing or malformed")
        elif value != 0:
            errors.append(f"{key} is nonzero ({value})")
    if evidence.get("wrapper_verdict") != "PASS":
        errors.append("wrapper verdict is not PASS")
    child_errors = attestation_issues(evidence.get("child_attestation"))
    errors.extend(child_errors)
    return not errors, errors


def evaluate_stage(evidence: object, authority_errors: list[str] | None = None) -> StageDecision:
    """Compute final stage status from all independent measured outcomes.

    Missing, malformed, contradictory, or failed evidence is a stage failure.
    The stage result is derived; no later successful component can overwrite an
    earlier failure. Postconditions remain required even when a prerequisite fails.
    """
    if not isinstance(evidence, dict):
        return StageDecision(1, False, ("stage evidence is not an object",))
    errors = list(authority_errors or [])
    may_run, precondition_errors = verifier_prerequisites(evidence, authority_errors)
    errors.extend(precondition_errors)
    verifier_ran = evidence.get("verifier_ran")
    if verifier_ran is not may_run:
        errors.append("verifier run state contradicts prerequisite gate")
    for key in ("producer_exit", "logging_exit", "wrapper_exit", "postcondition_exit"):
        value = evidence.get(key)
        if not _integer_exit(value):
            errors.append(f"{key} is missing or malformed")
        elif value != 0:
            errors.append(f"{key} is nonzero ({value})")
    if evidence.get("wrapper_verdict") != "PASS":
        errors.append("wrapper verdict is not PASS")
    errors.extend(attestation_issues(evidence.get("child_attestation")))
    if evidence.get("postcondition_result") != "PASS":
        errors.append("postcondition semantic result is not PASS")
    if may_run:
        if not _integer_exit(evidence.get("verifier_exit")):
            errors.append("verifier exit is missing or malformed")
        elif evidence["verifier_exit"] != 0:
            errors.append(f"verifier exit is nonzero ({evidence['verifier_exit']})")
        if evidence.get("verifier_semantic_result") != "PASS":
            errors.append("verifier semantic result is not PASS")
    else:
        if evidence.get("verifier_exit") is not None or evidence.get("verifier_semantic_result") is not None:
            errors.append("verifier evidence exists although prerequisite failure must block it")
    if "enclosing_exit" in evidence:
        enclosing = evidence["enclosing_exit"]
        if not _integer_exit(enclosing):
            errors.append("enclosing exit is malformed")
        elif (enclosing == 0) != (not errors):
            errors.append("enclosing exit contradicts derived stage result")
    # De-duplicate without changing first-observed order.
    unique = tuple(dict.fromkeys(errors))
    return StageDecision(0 if not unique else 1, may_run, unique)
