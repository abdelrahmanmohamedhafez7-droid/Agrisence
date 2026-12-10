"""Gate D acceptance: the real pre-dispatch authorization decision.

The previous evidence exercised ``r3_cli._verifier_stage``, which is post-selection verification:
it runs after the population has been chosen. Central asked for the actual pre-dispatch decision,
which is ``r3_cli._authoritative_authorized``. This module drives that function directly, with an
isolated disposable assignment and an isolated disposable authorization record.

The discipline that makes the positive case meaningful: the *permitted* population is established
independently, from the consumed manifest and the reviewed mode, before any record is written. The
record is then compared against that authority. A record that agreed only with a correspondingly
mutated assignment would prove nothing, so the assignment is held fixed at the exact authorized
population while the record is mutated.

Interpretation stated plainly: the mutated records are *supposed* to be refusable, and a refusal is
the correct outcome. Where a mutation is refused only because the authority does not exist in this
host (no Central authorization record is issued in R3), the result is recorded as a refusal of that
kind rather than as a causal proof about the mutated field.
"""

from __future__ import annotations

import copy
import dataclasses
import hashlib
import json
import os
import tempfile
from pathlib import Path

from a7h import r3_cli, r3_gate

AUTHORIZATION_ENV = r3_cli.AUTHORITATIVE_AUTHORIZATION_ENV


def _population_for(mode: str, manifest_path: Path) -> list[str]:
    """The permitted exact population, from the real authority, not from any record."""
    return list(r3_cli.selector_specification(mode, manifest_path=manifest_path)["selectors"])


def _assignment_for(mode: str, manifest_path: Path, repo_root: Path) -> r3_gate.Assignment:
    """An isolated, disposable certifying assignment.

    It is *explicit*, not derived: a certifying (readiness/authoritative) assignment must be supplied
    from outside the checkout under evaluation, and ``from_dict`` refuses a derived one. Everything
    here is fixture identity, which is exactly why the positive case is isolation-limited.
    """
    manifest_digest = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
    # The candidate identity must be a real object in this repository: the inventory is computed by
    # reading the candidate's own tree, so a synthetic sha cannot be inventoried and would leave the
    # inventory binding unbound. The fixture therefore uses the actual entry identity, and stays
    # isolated by never dispatching it.
    real_head = r3_cli.subprocess.run(["git", "-C", str(repo_root), "rev-parse", "HEAD"],
                                      capture_output=True, text=True).stdout.strip()
    real_tree = r3_cli.subprocess.run(["git", "-C", str(repo_root), "rev-parse", "HEAD^{tree}"],
                                      capture_output=True, text=True).stdout.strip()
    real_parent = r3_cli.subprocess.run(["git", "-C", str(repo_root), "rev-parse", "HEAD^"],
                                        capture_output=True, text=True).stdout.strip()
    return r3_gate.Assignment.from_dict({
        "repository": "abdelrahmanmohamedhafez7-droid/Agrisence",
        "origin": "https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence.git",
        "branch": "arena/2992a1da-agrisence",
        "publication_target": "refs/heads/arena/2992a1da-agrisence",
        "candidate_head": real_head,
        "candidate_tree": real_tree,
        "candidate_parent": real_parent,
        "write_scope": r3_gate.A7_WRITE_ROOT,
        "mode": mode,
        "run_id": "gate-d-fixture-run",
        "population": _population_for(mode, manifest_path),
        # certifying fields, fixture values
        "common_baseline": r3_gate.IMMUTABLE_COMMON_BASELINE,
        "source_inventory_sha256": "e" * 64,
        "control_manifest_sha256": manifest_digest,
        "approved_execution_mode": mode,
        "private_runtime_assignment": "gate-d-fixture-runtime",
        "fresh_run_assignment": "gate-d-fixture-run",
        # every runtime identity domain must be pinned, and every frozen protected ref supplied.
        # Built from the gate's own constants so the fixture cannot drift from what it must bind.
        "expected_runtime": {d: f"gate-d-fixture::{d}" for d in r3_gate.RUNTIME_IDENTITY_DOMAINS},
        "protected_refs": dict(r3_gate.FROZEN_PROTECTED_REFS),
        "stray_ref": r3_gate.STRAY_REFERENCE,
        "stray_ref_head": r3_gate.STRAY_CONTAINMENT_HEAD,
    })


def _record_for(assignment: r3_gate.Assignment, manifest_path: Path, repo_root: Path,
                population) -> dict:
    """A record whose fields bind what the assignment and the present objects actually are."""
    digest = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
    try:
        inv = r3_gate.candidate_bound_authority_inventory(
            repo_root, assignment.candidate_head, tree=assignment.candidate_tree)
        inventory_digest = inv.get("INVENTORY_SHA256")
    except Exception:
        inventory_digest = None
    return {
        "authority": r3_cli.AUTHORITATIVE_AUTHORITY_LABEL,
        "repository": assignment.repository,
        "execution_ref": assignment.publication_target,
        "candidate_head": assignment.candidate_head,
        "candidate_tree": assignment.candidate_tree,
        "run_id": assignment.run_id,
        "manifest_identity": digest,
        "inventory_identity": inventory_digest,
        "control_manifest_sha256": digest,
        "inventory_sha256": inventory_digest,
        "mode": assignment.mode,
        "population": list(population),
        "population_sha256": r3_cli.population_digest(list(population)),
    }


def run(manifest_path: Path, repo_root: Path, mode: str = "authoritative") -> dict:
    manifest_path = Path(manifest_path)
    repo_root = Path(repo_root)
    assignment = _assignment_for(mode, manifest_path, repo_root)
    permitted = list(assignment.population)
    record = _record_for(assignment, manifest_path, repo_root, permitted)

    # The record under test is a binding claim; the issuance half is supplied by an isolated
    # in-memory owner key so each case isolates exactly the binding it mutates. The key is generated
    # here, in the sandbox, and never leaves it: it is a fixture, not the owner's key, and it is
    # destroyed when the run finishes. A case that wants the *issuance* path to refuse clears the
    # signature (see ``NO_ISSUANCE`` below).
    from a7h import r4_issuance
    runtime = r4_issuance.runtime_identity()
    fixture = r4_issuance.fixture_signature(record, runtime=runtime)
    signed = copy.deepcopy(fixture.record)

    cases: dict[str, dict] = {}
    scratch = Path(tempfile.mkdtemp(prefix="gate-d-"))

    def evaluate(name: str, *, mutate_record=None, mutate_assignment=None,
                 expect_permitted: bool, env_pointed: bool = True,
                 issuance: bool = True) -> None:
        rec = copy.deepcopy(signed)
        if not issuance:
            rec.pop("signature_b64", None)
            rec.pop("issuance", None)
        asg = assignment
        if mutate_record is not None:
            mutate_record(rec)
        if mutate_assignment is not None:
            mutated = dataclasses.asdict(assignment)
            mutate_assignment(mutated)
            asg = r3_gate.Assignment.from_dict(mutated)
        path = scratch / f"{name}.json"
        path.write_text(json.dumps(rec))
        previous = os.environ.get(AUTHORIZATION_ENV)
        if env_pointed:
            os.environ[AUTHORIZATION_ENV] = str(path)
        else:
            os.environ.pop(AUTHORIZATION_ENV, None)
        try:
            with fixture:
                permitted_result, code, detail = r3_cli._authoritative_authorized(
                    assignment=asg, manifest_path=manifest_path)
        finally:
            if previous is None:
                os.environ.pop(AUTHORIZATION_ENV, None)
            else:
                os.environ[AUTHORIZATION_ENV] = previous
        cases[name] = {
            "permitted": permitted_result,
            "reason_code": code,
            "unbound_count": detail.get("unbound_count"),
            "problems": detail.get("problems"),
            "expectation": "AUTHORIZED" if expect_permitted else "REFUSED",
            "issuance": issuance,
            "passed": bool(permitted_result == expect_permitted),
        }

    # -- positive: an exact fixture population, isolated from real execution --------
    evaluate("EXACT_FIXTURE_POPULATION", expect_permitted=True)

    # -- substituted parameter case: same count, different identity ---------------
    def subst_case(rec):
        pop = list(rec["population"])
        for i, sel in enumerate(pop):
            if "[" in sel:
                node, _, case = sel.partition("[")
                pop[i] = f"{node}[SUBSTITUTED-{case.rstrip(']')}]"
                break
        rec["population"] = pop

    evaluate("SUBSTITUTED_PARAMETER_CASE", mutate_record=subst_case, expect_permitted=False)

    # -- removed required selector ------------------------------------------------
    evaluate("REMOVED_REQUIRED_SELECTOR",
             mutate_record=lambda rec: rec.__setitem__("population", list(rec["population"])[:-1]),
             expect_permitted=False)

    # -- added unauthorized selector ----------------------------------------------
    evaluate("ADDED_UNAUTHORIZED_SELECTOR",
             mutate_record=lambda rec: rec["population"].append(
                 "tests/test_99_unlisted.py::test_unauthorized"),
             expect_permitted=False)

    # -- equal cardinality substitution of a whole node identity ------------------
    def equal_card(rec):
        pop = list(rec["population"])
        pop[0] = "tests/test_99_unlisted.py::test_unauthorized"
        rec["population"] = pop

    evaluate("EQUAL_CARDINALITY_SUBSTITUTION", mutate_record=equal_card, expect_permitted=False)

    # -- empty required population -------------------------------------------------
    evaluate("EMPTY_REQUIRED_POPULATION",
             mutate_record=lambda rec: rec.__setitem__("population", []), expect_permitted=False)

    # -- matching but unauthorized: record and assignment agree with each other ----
    # The assignment is mutated to a population that is NOT the permitted one, and the record is
    # mutated to agree with it. Agreement between two wrong things must not establish authority.
    unauthorized_pop = ["tests/test_99_unlisted.py::test_unauthorized"]

    def matching_unauthorized(*, rec=None, asg=None):
        if rec is not None:
            rec["population"] = list(unauthorized_pop)
        if asg is not None:
            asg["population"] = list(unauthorized_pop)

    evaluate("MATCHING_BUT_UNAUTHORIZED_ASSIGNMENT_AND_RECORD",
             mutate_record=lambda rec: rec.__setitem__("population", list(unauthorized_pop)),
             mutate_assignment=lambda asg: asg.__setitem__("population", list(unauthorized_pop)),
             expect_permitted=False)

    # -- and the same, against the authority rather than agreement ----------------
    evaluate("UNAUTHORIZED_POPULATION_NOT_THE_PERMITTED_SET",
             mutate_record=lambda rec: rec.__setitem__("population", list(unauthorized_pop)),
             expect_permitted=False)

    # -- a record that binds a different candidate -------------------------------
    evaluate("RECORD_BINDS_OTHER_CANDIDATE",
             mutate_record=lambda rec: rec.__setitem__("candidate_head", "f" * 40),
             expect_permitted=False)

    # -- no record at all ---------------------------------------------------------
    evaluate("NO_AUTHORIZATION_RECORD", env_pointed=False, expect_permitted=False)

    # -- a fully bound record with no issuance signature --------------------------
    # Bindings alone are a claim, not an authorization. This is the case the issuance half exists
    # for, and it is isolated from the binding cases above by removing the signature entirely.
    evaluate("NO_ISSUANCE", issuance=False, expect_permitted=False)

    return {
        "entrypoint": "r3_cli._authoritative_authorized",
        "mode": mode,
        "manifest_path": str(manifest_path),
        "permitted_population_count": len(permitted),
        "permitted_population_source": "r3_cli.selector_specification (the real authority)",
        "isolated_fixture": str(scratch),
        "real_authoritative_dispatch": "NOT_RUN",
        "cases": cases,
        "all_passed": all(c["passed"] for c in cases.values()),
        "failed": [k for k, c in cases.items() if not c["passed"]],
    }


if __name__ == "__main__":
    import sys
    out = run(Path(sys.argv[1]), Path(sys.argv[2]))
    print(f"permitted population: {out['permitted_population_count']}")
    for key, c in out["cases"].items():
        print(f"{'PASS' if c['passed'] else 'FAIL'} {key:46s} {c['expectation']:11s} "
              f"got={c['reason_code']}")
    print("\nall passed:", out["all_passed"])
    if out["failed"]:
        print("failed:", out["failed"])
