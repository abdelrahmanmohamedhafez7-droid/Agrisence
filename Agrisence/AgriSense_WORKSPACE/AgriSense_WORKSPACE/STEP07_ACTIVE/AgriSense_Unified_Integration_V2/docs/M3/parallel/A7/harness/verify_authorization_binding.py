#!/usr/bin/env python3
"""Exercise the authoritative authorization gate through its real callsite.

``r3_cli._authoritative_authorized`` is what decides whether an authoritative run may proceed. The
controls here call it directly, with a record that binds every authority, and then break exactly one
binding at a time. Each break must produce its own refusal naming the field it broke.

The record is synthetic and the run does not happen: this establishes that the gate refuses a
partially bound record, not that any authorization has been granted.

Usage: python3 verify_authorization_binding.py [--json]
"""
from __future__ import annotations

import argparse
import contextlib
import copy
import hashlib
import json
import os
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
A7 = HERE.parent

from a7h import r3_cli, r3_gate  # noqa: E402

MANIFEST = (A7 / "development" / "r3_authoritative_runner_engineering"
            / "requirements_and_control_manifest" / "control_manifest.json")


def assignment() -> r3_gate.Assignment:
    a = r3_gate.Assignment(
        repository="abdelrahmanmohamedhafez7-droid/Agrisence",
        origin="https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence.git",
        branch="arena/2992a1da-agrisence",
        publication_target="refs/heads/arena/2992a1da-agrisence",
        candidate_head=os.environ.get("A7_G04_HEAD", "0" * 40),
        candidate_tree=os.environ.get("A7_G04_TREE", "1" * 40),
        candidate_parent="2" * 40, write_scope="w", mode="authoritative",
        protected_refs=dict(r3_gate.FROZEN_PROTECTED_REFS),
        stray_ref=r3_gate.STRAY_REFERENCE, stray_ref_head=r3_gate.STRAY_CONTAINMENT_HEAD,
        # Both are assignment-side authorities: the gate reads them from here, never from the
        # record being checked, so a record cannot supply its own answer to either.
        run_id="a7cp01-run.g04auth",
        # The exact permitted population, taken from the real selector specification rather than
        # from a hand-written list: the gate compares both the assignment and the record against
        # that authority, so a shortened list here would make the positive case unbound.
        population=tuple(r3_cli.selector_specification(
            "authoritative", manifest_path=MANIFEST)["selectors"]))
    return a


def bound_record(a: r3_gate.Assignment, manifest_sha: str, inv_sha: str) -> dict:
    return {
        "authority": r3_cli.AUTHORITATIVE_AUTHORITY_LABEL,
        "repository": a.repository,
        "execution_ref": a.publication_target,
        "candidate_head": a.candidate_head,
        "candidate_tree": a.candidate_tree,
        "run_id": a.run_id,
        "manifest_identity": manifest_sha,
        "inventory_identity": inv_sha,
        "control_manifest_sha256": manifest_sha,
        "inventory_sha256": inv_sha,
        "mode": a.mode,
        "population": list(a.population),
        "population_sha256": r3_cli.population_digest(list(a.population)),
    }


def run(record: dict, a: r3_gate.Assignment, *, sign: bool = True,
        central_issuance: bool = False) -> dict:
    import tempfile
    from a7h import r4_issuance
    # The issuance half is supplied by an isolated in-memory owner key so each case isolates the one
    # binding it breaks. The marker negatives are refused before bindings, and the field negatives
    # are refused by the field they break, so neither is affected by the fixture key.
    fixture = None
    if sign:
        fixture = r4_issuance.fixture_signature(
            record, runtime=r4_issuance.runtime_identity(), central_issuance=central_issuance)
        signed = copy.deepcopy(fixture.record)
    else:
        signed = copy.deepcopy(record)
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
        json.dump(signed, fh)
        path = fh.name
    old = os.environ.get(r3_cli.AUTHORITATIVE_AUTHORIZATION_ENV)
    os.environ[r3_cli.AUTHORITATIVE_AUTHORIZATION_ENV] = path
    try:
        with (fixture or contextlib.nullcontext()):
            ok, reason, detail = r3_cli._authoritative_authorized(
                assignment=a, manifest_path=MANIFEST)
    finally:
        if old is None:
            os.environ.pop(r3_cli.AUTHORITATIVE_AUTHORIZATION_ENV, None)
        else:
            os.environ[r3_cli.AUTHORITATIVE_AUTHORIZATION_ENV] = old
        pathlib.Path(path).unlink(missing_ok=True)
    return {"authorized": ok, "reason": reason, "detail": detail}


NEGATIVES = [
    ("authority_label_wrong", "authority", "SOME_OTHER_AUTHORITY", "runtime authority"),
    ("repository_wrong", "repository", "someone/else", "repository"),
    ("execution_ref_wrong", "execution_ref", "refs/heads/another-branch", "literal execution ref"),
    ("candidate_head_wrong", "candidate_head", "9" * 40, "candidate head"),
    ("candidate_tree_wrong", "candidate_tree", "8" * 40, "candidate tree"),
    ("run_id_wrong", "run_id", "a7cp01-run.not-this-one", "run id"),
    ("manifest_identity_wrong", "manifest_identity", "3" * 64, "manifest identity"),
    ("inventory_identity_wrong", "inventory_identity", "4" * 64, "inventory identity"),
    ("control_manifest_digest_wrong", "control_manifest_sha256", "5" * 64, "control manifest digest"),
    ("inventory_digest_wrong", "inventory_sha256", "6" * 64, "inventory digest"),
    ("mode_wrong", "mode", "readiness", "mode"),
    ("population_substituted", "population", ["A7-B01"], "exact population"),
]

#: Issuance-half negatives. Each removes or breaks the issuance half rather than a binding, so the
#: expected outcome is an issuance refusal rather than a binding problem.
ISSUANCE_NEGATIVES = [
    ("issuance_block_absent", "issuance", "AUTHORIZATION_ISSUANCE_BLOCK_ABSENT"),
    ("signature_absent", "signature_b64", "AUTHORIZATION_SIGNATURE_ABSENT"),
    ("central_issuance_claimed", "central_issuance", "CENTRAL_ISSUANCE_CLAIMED_NOT_ESTABLISHED"),
    ("record_self_declares_not_an_authorization", "NOT_AN_AUTHORIZATION",
     "RECORD_SELF_DECLARES_NOT_AN_AUTHORIZATION"),
]


def main() -> int:
    from a7h import r4_issuance  # noqa: PLC0415
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    a = assignment()
    manifest_sha = hashlib.sha256(MANIFEST.read_bytes()).hexdigest()
    inv = r3_gate.candidate_bound_authority_inventory(
        pathlib.Path(os.environ.get("A7_REPO_ROOT") or "."), a.candidate_head, tree=a.candidate_tree)
    inv_sha = inv["INVENTORY_SHA256"]

    results = []
    ok = run(bound_record(a, manifest_sha, inv_sha), a)
    results.append({"control": "fully_bound_record_is_accepted",
                    "authorized": ok["authorized"], "reason": ok["reason"],
                    "bindings_checked": ok["detail"].get("bindings_checked"),
                    "pass": ok["authorized"] is True})
    for name, field, bad, label in NEGATIVES:
        record = bound_record(a, manifest_sha, inv_sha)
        record[field] = bad
        got = run(record, a)
        problems = " ".join(got["detail"].get("problems") or [])
        results.append({"control": name, "field": field, "expected_field_in_reason": label,
                        "authorized": got["authorized"], "reason": got["reason"],
                        "problems": got["detail"].get("problems"),
                        "pass": got["authorized"] is False and label in problems})

    for name, field, expected in ISSUANCE_NEGATIVES:
        record = bound_record(a, manifest_sha, inv_sha)
        kwargs: dict = {}
        sign = True
        if field == "issuance":
            record.pop("issuance", None)
            sign = False
        elif field == "signature_b64":
            # The issuance block must be present so the *signature* is what is missing; the record is
            # signed first and only then stripped of its signature.
            with r4_issuance.fixture_signature(
                    record, runtime=r4_issuance.runtime_identity()) as built:
                record = copy.deepcopy(built.record)
            record.pop("signature_b64", None)
            sign = False
        elif field == "central_issuance":
            kwargs["central_issuance"] = True
        elif field == "NOT_AN_AUTHORIZATION":
            record[field] = True
        got = run(record, a, sign=sign, **kwargs)
        results.append({"control": name, "field": field, "expected_reason": expected,
                        "authorized": got["authorized"], "reason": got["reason"],
                        "pass": got["authorized"] is False and got["reason"] == expected})

    if args.json:
        print(json.dumps({"controls": len(results),
                          "passed": sum(r["pass"] for r in results),
                          "results": results}, indent=2))
    else:
        for r in results:
            print(("PASS " if r["pass"] else "FAIL ") + r["control"] +
                  ("" if r["pass"] else f"  reason={r['reason']} problems={r.get('problems')}"))
        print(f"\n{sum(r['pass'] for r in results)}/{len(results)} behaved as required")
    return 0 if all(r["pass"] for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
