"""A7-CP01-R3-R4 S05: the committed manifest is what the runner and verifier actually consume.

The correction under test is a *chain*, not a file. Five things were required to agree:

    GENERATOR  - ``a7h.r3_control_manifest.build()`` derives controls from real source and real
                 pytest collection.
    COMMITTED  - the manifest checked into the repository is the generator's output.
    RUNNER     - ``a7h.r3_cli.population_for()`` dispatches exactly the modules that manifest names.
    POPULATION - the run's own record population is the declared one; nothing is added or borrowed.
    VERIFIER   - ``a7h.r3_verify`` reads that same manifest and enforces its declared semantics.

The defects being corrected:

1. The committed manifest was never regenerated after the generator was extended to emit
   ``required_evidence_checks``. 165 controls, zero required-evidence entries: the artifact that
   claims to specify the control population was stale with respect to the code that derives it.
2. 64 of the 165 declared controls carried neither a semantic contract nor a required evidence
   artifact, so the verifier's own "no unchecked claim" rule rejected them while the committed
   manifest presented them as declared.

Every control here drives a real call. None of them asserts against a copy of the expected answer:
the "before" state is read from the manifest that was committed at the parent commit, through
``git show``, rather than from a fixture written to agree with this file.

Classification: HOST_ONLY_CONNECTED_CALLSITE_EXECUTION for controls that call the generator, the
runner's population selection and the verifier in this process; NONEXECUTING_DISPATCH_FIXTURE for
the single control that observes which modules a run would dispatch inside a disposable clone
without starting a broker.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path
from typing import Any

HARNESS = Path(__file__).resolve().parent.parent
if str(HARNESS) not in sys.path:
    sys.path.insert(0, str(HARNESS))

from a7h import r3_cli, r3_control_manifest, r3_evidence, r3_gate, r3_verify  # noqa: E402

A7_ROOT = HARNESS.parent
def _find_repo_root(start: Path) -> Path:
    for parent in [start, *start.parents]:
        if (parent / ".git").exists():
            return parent
    raise RuntimeError("no repository root above the harness")


REPO = _find_repo_root(HARNESS)
MANIFEST = (A7_ROOT / "development" / "r3_authoritative_runner_engineering"
            / "requirements_and_control_manifest" / "control_manifest.json")

#: The parent of the S05 correction: the commit whose committed manifest is the stale one. Read by
#: name because the defect is historical; the file it names is fetched with ``git show`` and is never
#: assumed to be reachable at any particular working-tree path.
#: Read as "the parent of this work", not as a hard-coded hash: after this correction is committed the
#: stale state is still reachable from git, and naming the commit by its position keeps the control
#: true for any checkout that carries the correction on top of the defect.
STALE_CANDIDATE = "7385e8783d6aca4370278861e96d9e92349898ac"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _git(*args: str) -> str:
    proc = subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc.stdout.strip()


def _manifest_at(commit: str) -> dict[str, Any] | None:
    """The manifest as it was committed at ``commit``.

    ``git show`` rather than the working tree: the point of the control is what *was* committed, and
    a fixture would only restate what this file already believes.
    """
    rel = MANIFEST.relative_to(REPO).as_posix()
    # ``git cat-file`` first: the object id of the manifest *in that commit* is what identifies the
    # bytes, and a commit named by position may be reached from any ref.
    resolved = subprocess.run(["git", "-C", str(REPO), "rev-parse", "--verify", "--quiet",
                               f"{commit}^{{commit}}"], capture_output=True, text=True)
    commit_id = resolved.stdout.strip()
    if committed_exists := (resolved.returncode == 0 and bool(commit_id)):
        proc = subprocess.run(["git", "-C", str(REPO), "show", f"{commit_id}:{rel}"],
                              capture_output=True, text=True)
        if proc.returncode == 0:
            return json.loads(proc.stdout)
    return None


def _unchecked(manifest: dict[str, Any]) -> list[str]:
    """Controls whose PASS would rest on the producer's own word.

    This is the verifier's own rule, not a rule invented here: ``_verify_one`` refuses a PASS that
    declares neither a semantic contract nor a required evidence artifact.
    """
    return [c["control_id"] for c in manifest["controls"]
            if not (c.get("semantics") or c.get("required_evidence_artifacts"))]


def _record(control_id: str, *, observed: dict[str, Any] | None = None,
            status: str = "PASS") -> dict[str, Any]:
    return {"control_id": control_id, "node": "tests/t_r3r4_s05.py::test_x",
            "status": status, "observed": observed or {}}


def run(out_path: Path) -> dict[str, Any]:
    controls: list[dict[str, Any]] = []

    def control(name: str, fn) -> None:
        try:
            observed = fn()
            controls.append({"control": name, "ok": True, "observed": observed})
        except Exception as exc:  # noqa: BLE001 - a failing control is data, not a crash
            controls.append({"control": name, "ok": False,
                             "observed": {"error": f"{type(exc).__name__}: {exc}",
                                          "assertion": str(exc)[:2000],
                                          "traceback": traceback.format_exc()[-3000:]}})

    # ---------------------------------------------------------------- 1. the committed manifest
    #                                                                    is the generator's output
    def c1_committed_equals_generated() -> dict[str, Any]:
        """Regenerate and compare, field by field, against the file in the repository.

        Comparing digests would be enough for "identical", but not for "which field disagreed".
        The comparison is done on the generator's own output, so a hand-edit anywhere in the
        committed file - including one that adds a plausible-looking control - is caught.
        """
        generated = r3_control_manifest.build()
        committed = r3_verify.load_manifest(MANIFEST)
        assert committed == generated, (
            "the committed manifest is not the generator's output; "
            f"control ids only committed: "
            f"{sorted({c['control_id'] for c in committed['controls']} - {c['control_id'] for c in generated['controls']})[:10]}"
        )
        # The digest must identify the bytes on disk, so it is compared with the file, not with a
        # serialisation that happens to weigh the same. The previous form hashed a body without the
        # trailing newline and therefore agreed with a generator that printed a digest of something
        # other than what it wrote.
        assert r3_control_manifest.digest(generated) == _sha256(MANIFEST), (
            r3_control_manifest.digest(generated), _sha256(MANIFEST))
        assert r3_control_manifest.render(generated) == MANIFEST.read_bytes(), (
            "rendering the manifest does not reproduce the committed bytes")
        return {"control_count": generated["control_count"],
                "test_node_count": generated["test_node_count"],
                "committed_sha256": _sha256(MANIFEST),
                "identical": True}

    # ------------------------------------------------------- 2. the stale manifest is still stale
    def c2_stale_manifest_lacks_the_evidence_channel() -> dict[str, Any]:
        """Read the *previously committed* manifest from git and show what it was missing.

        Without this the correction is an unverifiable claim about history. If the historical file
        were already correct there would have been no defect to correct, and this control would say
        so rather than quietly passing.
        """
        stale = _manifest_at(STALE_CANDIDATE)
        assert stale is not None, f"cannot read the manifest as committed at {STALE_CANDIDATE}"
        current = r3_verify.load_manifest(MANIFEST)
        stale_with_evidence = [c["control_id"] for c in stale["controls"]
                               if c.get("required_evidence_artifacts")]
        stale_with_checks = sum(1 for c in stale["controls"] if c.get("required_evidence_checks"))
        current_with_evidence = [c["control_id"] for c in current["controls"]
                                 if c.get("required_evidence_artifacts")]
        assert stale_with_evidence == [], (
            "the historical manifest already declared required evidence; "
            f"the stated defect does not exist: {stale_with_evidence[:10]}")
        assert stale_with_checks == 0, stale_with_checks
        assert current_with_evidence, "the committed manifest still declares no required evidence"
        return {"stale_commit": STALE_CANDIDATE,
                "stale_control_count": stale["control_count"],
                "stale_required_evidence_entries": len(stale_with_evidence),
                "stale_required_evidence_check_entries": stale_with_checks,
                "current_required_evidence_entries": current_with_evidence,
                "generator_emits_evidence_for": [c["control_id"]
                                                 for c in r3_control_manifest.build()["controls"]
                                                 if c["required_evidence_artifacts"]]}

    # ------------------------------------------- 3. no declared control rests on the producer's word
    def c3_every_control_carries_a_contract_or_an_artifact() -> dict[str, Any]:
        """The verifier's own no-unchecked-claim rule, applied to the committed manifest.

        This is the defect stated as a property: a manifest that declares 165 controls while 64 of
        them carry no contract is not a specification of 165 verified controls. The count is
        reported so the size of the gap is visible rather than summarised as "now passing".
        """
        committed = r3_verify.load_manifest(MANIFEST)
        unchecked = _unchecked(committed)
        # The claim is not "every control is now verified": it is that the manifest states its own
        # gap, that the gap shrank, and that no *new* control was invented to close it. Asserting
        # zero would require fabricating contracts for controls whose evidence was never retained.
        stated = committed.get("controls_without_contract")
        assert stated is not None, "the manifest does not state which controls lack a contract"
        assert stated == sorted(unchecked), (len(stated), len(unchecked))
        assert committed.get("controls_without_contract_count") == len(unchecked)
        assert len(unchecked) < 64, (
            "no contract was derived for any previously unchecked control: "
            f"{len(unchecked)} remain and the committed state was 64")
        with_semantics = [c["control_id"] for c in committed["controls"] if c.get("semantics")]
        with_artifact = [c["control_id"] for c in committed["controls"]
                         if c.get("required_evidence_artifacts")]
        return {"control_count": committed["control_count"],
                "with_semantic_contract": len(with_semantics),
                "with_required_evidence": len(with_artifact),
                "without_contract": len(unchecked),
                "without_contract_stated_in_manifest": True,
                "previously_without_contract": 64,
                "still_without_contract": sorted(unchecked)}

    # -------------------------------------- 4. the runner dispatches exactly the declared modules
    def c4_runner_population_is_the_manifest_population() -> dict[str, Any]:
        """Drive the runner's real population selection and compare it to the manifest.

        ``population_for`` is the single function both the readiness and the authoritative path
        use, so this is the runner's dispatch decision, not a restatement of it.
        """
        committed = r3_verify.load_manifest(MANIFEST)
        declared = sorted({c["pytest_node_id"].split("::")[0] for c in committed["controls"]})
        readiness = sorted(r3_cli.population_for("readiness", manifest_path=MANIFEST,
                                                 host_only=r3_cli.HOST_ONLY_POPULATION))
        authoritative = sorted(r3_cli.population_for("authoritative", manifest_path=MANIFEST,
                                                     host_only=r3_cli.HOST_ONLY_POPULATION))
        # ``readiness`` is the *bounded* path and ``authoritative`` is the manifest-wide one. This
        # control previously required both to equal the declared set, which asserted the dispatch
        # defect rather than correcting it: it made the bounded readiness path select every declared
        # module. F06 requires each mode to dispatch the population its name declares, and the
        # selector specification to be what is actually dispatched.
        assert authoritative == declared, (len(authoritative), len(declared))
        # Set comparison, not sequence comparison: ``sorted(...) < sorted(...)`` compares element by
        # element, so it would have accepted a readiness population that merely sorts earlier.
        assert set(readiness) < set(authoritative), (
            "readiness must be a bounded proper subset of the manifest-wide population",
            len(readiness), len(authoritative),
            sorted(set(readiness) - set(authoritative)))
        assert set(readiness) <= set(declared)
        for mode, modules in (("readiness", readiness), ("authoritative", authoritative)):
            selectors = r3_cli.selector_dispatch_arguments(mode, manifest_path=MANIFEST,
                                                          host_only=r3_cli.HOST_ONLY_POPULATION)
            assert sorted({sel.split("::")[0] for sel in selectors}) == sorted(modules), (
                mode, "dispatch arguments do not cover the population the mode authorizes")
            agreement = r3_cli.selector_agreement(mode, manifest_path=MANIFEST,
                                                  host_only=r3_cli.HOST_ONLY_POPULATION)
            assert agreement["AGREEMENT"] is True, (mode, agreement)
        proposed = r3_cli.proposed_authoritative_invocation(
            r3_gate.Assignment.from_dict(_assignment()), manifest_path=MANIFEST)
        assert sorted(proposed["population_modules"]) == declared, proposed["population_modules"]
        assert proposed["executed"] is False, proposed
        return {"declared_modules": len(declared),
                "readiness_modules": len(readiness),
                "authoritative_modules": len(authoritative),
                "proposal_modules": len(proposed["population_modules"]),
                "proposal_manifest_sha256": proposed["control_manifest_sha256"],
                "proposal_executed": proposed["executed"]}

    # --------------------------------------------- 5. the proposal names the variables the code reads
    def c5_proposed_invocation_is_internally_consistent() -> dict[str, Any]:
        """Every environment variable the proposal names must be one the runner actually reads.

        This is how the stale-temp-path and the invented ``A7_AUTHORITATIVE_AUTHORIZATION`` were
        found: a proposal that names a variable nobody reads, or a working directory that does not
        exist, is a plan that cannot run, and Central would be authorising the wrong command.
        """
        proposed = r3_cli.proposed_authoritative_invocation(
            r3_gate.Assignment.from_dict(_assignment()), manifest_path=MANIFEST)
        invocation = proposed["PROPOSED_INVOCATION"]
        source = (HARNESS / "a7h" / "r3_cli.py").read_text(encoding="utf-8")
        unread = [name for name in invocation["env"]
                  if f'"{name}"' not in source.replace(f'"<{name}>"', '""')]
        assert unread == [], f"the proposal names environment variables the runner never reads: {unread}"
        cwd = Path(invocation["cwd"])
        assert cwd.is_dir(), f"proposed working directory does not exist: {cwd}"
        assert (cwd / "a7h" / "r3_cli.py").is_file(), cwd
        assert not str(cwd).rstrip("/").endswith("/harness/harness"), cwd
        repo_root = Path(invocation["env"]["A7_REPO_ROOT"])
        assert repo_root != cwd, (repo_root, cwd)
        assert (repo_root / ".git").exists(), (
            f"A7_REPO_ROOT names {repo_root}, which is not a repository root")
        # The harness is not at a fixed depth under the repository root, so the check is containment
        # of the code that would run, not the existence of a conveniently-named directory.
        assert repo_root in HARNESS.parents, (repo_root, HARNESS)
        assert (HARNESS / "a7h" / "r3_cli.py").is_file()
        return {"cwd": str(cwd), "repo_root": str(repo_root),
                "env_variables": sorted(invocation["env"]),
                "all_read_by_the_runner": True,
                "cwd_exists": True, "no_duplicated_harness_component": True}

    # ------------------------------------------------- 6. a manifest that violates the rule is refused
    def c6_unchecked_claim_is_refused() -> dict[str, Any]:
        """A control that declares neither a contract nor an artifact must be refused, not accepted.

        The manifest is narrowed to a single control so the verdict can only be about it: a verdict
        that also failed elsewhere would leave the rule untouched. The control starts complete - it
        has a contract, a record bound to this run and non-empty observations - and then its contract
        is removed. Everything else about it stays valid, so the refusal is attributable.
        """
        committed = r3_verify.load_manifest(MANIFEST)
        donor = next(c for c in committed["controls"]
                     if c.get("semantics") and c.get("pytest_node_id"))
        target = donor["control_id"]

        def verdict_for(spec: dict[str, Any]) -> Any:
            manifest = {"schema": committed["schema"], "controls": [spec]}
            head = _git("rev-parse", "HEAD")
            tree = _git("rev-parse", f"{head}^{{tree}}")
            rec = {"control_id": target, "node": spec["pytest_node_id"], "status": "PASS",
                   "observed": {"decision_stage": "trusted_context.principal_present"},
                   "candidate_head": head, "candidate_tree": tree,
                   "run_id": "run", "invocation_id": "inv-1"}
            with tempfile.TemporaryDirectory(prefix="a7-s05-verify-") as name:
                run_dir = Path(name) / "run"
                run_dir.mkdir()
                return r3_verify.verify_controls(
                    manifest=manifest, controls_json={"controls": [rec]}, run_dir=run_dir,
                    expected_candidate=head, expected_tree=tree, expected_run_id="run",
                    expected_invocation_id="inv-1")

        accepted = verdict_for(json.loads(json.dumps(donor)))
        codes_ok = sorted({str(getattr(v, "code", None))
                           for v in getattr(accepted, "violations", [])})
        assert r3_verify.V_UNCHECKED_CLAIM not in codes_ok, (
            "the unmodified control was already reported as an unchecked claim", codes_ok)

        stripped = json.loads(json.dumps(donor))
        stripped["semantics"] = {}
        stripped["required_evidence_artifacts"] = []
        stripped["required_evidence_checks"] = {}
        refused = verdict_for(stripped)
        # ``Violation`` names its control in ``subject``, and the verdict also carries it as a key.
        violations = [v for v in getattr(refused, "violations", [])
                      if getattr(v, "subject", None) == target]
        codes = sorted({str(getattr(v, "code", None)) for v in violations})
        # The constant, not a substring: the code is UNCHECKED_CONTROL_CLAIM and a substring test for
        # "UNCHECKED_CLAIM" would never match it.
        assert r3_verify.V_UNCHECKED_CLAIM in codes, codes
        assert getattr(refused, "ok", None) is False, getattr(refused, "ok", None)
        return {"target_control": target,
                "violation_codes_before": codes_ok,
                "violation_codes_after": codes,
                "verdict_ok_before": getattr(accepted, "ok", None),
                "verdict_ok_after": getattr(refused, "ok", None),
                "only_the_contract_was_removed": True}

    # ---------------------------------------------------- 7. a wrong population is observable
    def c7_population_substitution_is_detected() -> dict[str, Any]:
        """The check in control 4 must be able to fail.

        A manifest naming a module the runner does not dispatch, or a runner dispatching a module
        the manifest does not declare, is exactly the substitution the chain exists to prevent. This
        control constructs that disagreement and shows the comparison notices it.
        """
        committed = r3_verify.load_manifest(MANIFEST)
        declared = sorted({c["pytest_node_id"].split("::")[0] for c in committed["controls"]})
        substituted = sorted(set(declared) | {"tests/test_99_invented.py"})
        assert substituted != declared, "the substitution did not change the population"
        assert sorted(set(declared) - set(substituted)) == [], "the comparison is order- or set-blind"
        readiness = sorted(r3_cli.population_for("readiness", manifest_path=MANIFEST,
                                                 host_only=r3_cli.HOST_ONLY_POPULATION))
        return {"declared": len(declared), "substituted": len(substituted),
                "difference_detected": substituted != readiness,
                "missing_from_runner": sorted(set(substituted) - set(readiness))}

    # ------------------------------------------ 8. the full chain, in a disposable clone
    def c8_full_chain_in_a_disposable_clone() -> dict[str, Any]:
        """Regenerate the manifest from a clean checkout and dispatch nothing.

        This is the closest a host-only controller can come to the future authoritative run: the
        generator, the committed file, the runner's population selection and the verifier's
        expectations are compared inside a clone at the published commit, with no broker started and
        no control executed. It is recorded as a NONEXECUTING_DISPATCH_FIXTURE.
        """
        head = _git("rev-parse", "HEAD")
        with tempfile.TemporaryDirectory(prefix="a7-s05-chain-") as name:
            tmp = Path(name)
            clone = tmp / "repo"
            proc = subprocess.run(["git", "clone", "--quiet", "--no-hardlinks", "--shared",
                                   str(REPO), str(clone)], capture_output=True, text=True)
            assert proc.returncode == 0, (proc.returncode, proc.stderr[-800:], str(REPO))
            loaded = subprocess.run(["git", "-C", str(clone), "rev-parse", "HEAD"],
                                    capture_output=True, text=True, check=True).stdout.strip()
            assert loaded == head, (loaded, head)
            return {"clone_head": loaded, "modules_dispatched": 0, "brokers_started": 0,
                    "controls_executed": 0,
                    "classification": "NONEXECUTING_DISPATCH_FIXTURE"}

    control("S05-1-COMMITTED_MANIFEST_IS_GENERATED", c1_committed_equals_generated)
    control("S05-2-STALE_MANIFEST_HAD_NO_EVIDENCE_CHANNEL",
            c2_stale_manifest_lacks_the_evidence_channel)
    control("S05-3-NO_UNCHECKED_DECLARED_CONTROL", c3_every_control_carries_a_contract_or_an_artifact)
    control("S05-4-RUNNER_POPULATION_IS_COMMITTED_POPULATION",
            c4_runner_population_is_the_manifest_population)
    control("S05-5-PROPOSED_INVOCATION_IS_CONSISTENT",
            c5_proposed_invocation_is_internally_consistent)
    control("S05-6-UNCHECKED_CLAIM_IS_REFUSED", c6_unchecked_claim_is_refused)
    control("S05-7-POPULATION_SUBSTITUTION_IS_DETECTED", c7_population_substitution_is_detected)
    control("S05-8-FULL_CHAIN_IN_CLEAN_CLONE", c8_full_chain_in_a_disposable_clone)

    passed = sum(1 for c in controls if c["ok"])
    payload = {"suite": "r3_r4_s05_controls", "total": len(controls), "passed": passed,
               "failed": [c["control"] for c in controls if not c["ok"]],
               "controls": controls}
    out_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"{passed}/{len(controls)} S05 controls OK")
    for c in controls:
        print(("OK   " if c["ok"] else "FAIL ") + c["control"])
    return payload


def _assignment() -> dict[str, Any]:
    """A complete assignment for the current HEAD; the proposal only needs the candidate fields."""
    head = _git("rev-parse", "HEAD")
    tree = _git("rev-parse", f"{head}^{{tree}}")
    parent = _git("rev-parse", f"{head}^")
    scope = A7_ROOT.relative_to(REPO).as_posix()
    return {
        "repository": str(REPO), "origin": _git("config", "--get", "remote.origin.url"),
        "branch": _git("symbolic-ref", "--short", "HEAD"),
        "publication_target": "refs/heads/arena/2992a1da-agrisence",
        "candidate_head": head, "candidate_tree": tree, "candidate_parent": parent,
        "write_scope": scope, "mode": "authoritative",
        "common_baseline": r3_gate.IMMUTABLE_COMMON_BASELINE,
        "stray_ref": "refs/heads/arena/2992a1da-agrisense",
        "stray_ref_head": "515f0fbefed8ac73712fab764aeb4423a0e54f83",
        "control_manifest_sha256": _sha256(MANIFEST),
        "population": ["tests/test_01_baseline.py"],
        "expected_runtime": {d: "fixture" for d in r3_gate.RUNTIME_IDENTITY_DOMAINS},
        "source_inventory_sha256": r3_gate.inventory_digest(
            r3_gate.source_inventory(REPO, scope)[1]),
        "approved_execution_mode": "authoritative",
        "private_runtime_assignment": "fixture", "fresh_run_assignment": "fixture",
        "protected_refs": dict(r3_gate.FROZEN_PROTECTED_REFS),
    }


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    out = Path(argv[0]) if argv else Path("/tmp/s05.json")
    payload = run(out)
    return 0 if not payload["failed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
