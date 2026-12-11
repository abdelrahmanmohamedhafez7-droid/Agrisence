"""A7-CP01-R3-R4 S04 controls: the connected authorization decision and its dispatch boundary.

Central's finding: the normal authoritative path read ``preconditions.get("authorized")`` while
``_authoritative_preconditions()`` never produced that key. The lookup returned ``None``, ``bool(None)``
was ``False``, and the authorized path was unreachable *even when every precondition held*. A missing
value being read as a negative looks like safety and is a broken branch: it would have failed the same
way on a fully authorized run.

These controls drive the real ``r3_cli.main()`` in authoritative mode. The authorization record is a
bounded synthetic fixture, which is legitimate here because what is under test is the *decision*, not
the record's provenance. The dispatch boundary is replaced by an attribute assignment on the module -
a recorder that returns ``stop: True`` - so a permitted decision can be observed reaching the boundary
without launching anything. There is no environment variable, flag or parameter that changes this
behaviour in production.

Run:  python3 -m a7h.r3_r4_s04_controls <output.json>
Exit: 0 only when every control records OK.
"""
from __future__ import annotations

import hashlib
import importlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable

HERE = Path(__file__).resolve().parent
if str(HERE.parent) not in sys.path:
    sys.path.insert(0, str(HERE.parent))

CANDIDATE_HEAD = "37cdf1f36078445e413ce0e4f85083f4f00fb9ad"
CANDIDATE_TREE = "d283f5f9381b62924ad5ef4d3e6aee437d66a58e"
CANDIDATE_PARENT = "d2177da0b2cceceb37955cce70084fee246dc939"
WRITE_SCOPE = ("Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/"
               "AgriSense_Unified_Integration_V2/docs/M3/parallel/A7")
AUTHORITY_ENV = "A7_CENTRAL_R4_AUTHORIZATION"
RUN_ID = "a7cp01-run.s04-fixture"


class Controls:
    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []

    def run(self, name: str, fn: Callable[[], Any], *, classification: str) -> None:
        try:
            self.rows.append({"control": name, "ok": True, "observed": fn(),
                              "classification": classification})
        except AssertionError as exc:
            self.rows.append({"control": name, "ok": False, "observed": {"assertion": str(exc)},
                              "classification": classification})
        except Exception as exc:  # recorded, never hidden
            self.rows.append({"control": name, "ok": False,
                              "observed": {"error": f"{type(exc).__name__}: {exc}"},
                              "classification": classification})

    def summary(self) -> dict[str, Any]:
        failed = [r["control"] for r in self.rows if not r["ok"]]
        return {"schema": "a7-r3-r4-s04-controls/1",
                "executed_candidate": {"head": CANDIDATE_HEAD, "tree": CANDIDATE_TREE},
                "controls": self.rows, "total": len(self.rows),
                "passed": len(self.rows) - len(failed), "failed": failed, "ok": not failed}


def _repo() -> Path:
    return Path(subprocess.run(["git", "-C", str(HERE), "rev-parse", "--show-toplevel"],
                               capture_output=True, text=True, check=True).stdout.strip())


def _manifest(tmp: Path, *, count: int = 3) -> Path:
    path = tmp / "control_manifest.json"
    path.write_text(json.dumps({
        "schema": "a7-r3-control-manifest/1",
        "controls": [{"control_id": f"A7-N9{i}", "pytest_node_id": f"tests/test_x.py::test_{i}[c{i}]",
                      "family": "fixture", "title": "t", "expected": "e",
                      "semantics": {"required_observations": {"value": i}},
                      "required_evidence_artifacts": []} for i in range(count)],
    }, indent=2) + "\n", encoding="utf-8")
    return path


def _cli_manifest_path() -> Path:
    """The committed manifest the runner actually consumes, resolved from A7_ROOT."""
    from a7h import r3_cli  # noqa: PLC0415
    return r3_cli.A7_ROOT / "development" / "r3_authoritative_runner_engineering" / \
        "requirements_and_control_manifest" / "control_manifest.json"


def _fully_bound_record(tmp: Path, manifest: Path, *, head: str, tree: str,
                        repo_root: Path, manifest_sha: str | None = None,
                        run_id: str = RUN_ID) -> Path:
    """Write a record that binds every authority the gate examines.

    Every binding is taken from the objects present - the manifest file, the candidate's own
    authority inventory and the real selector specification - never from the assignment, so the
    record cannot be made to agree with a mutated assignment. A candidate that cannot be inventoried
    gets an empty inventory identity, which is a mismatch rather than an unbound expectation.
    """
    from a7h import r3_cli, r3_gate  # noqa: PLC0415
    # The gate reads the manifest the assignment names, which is the committed control manifest
    # unless the assignment overrides it; these controls do not override it. The bindings therefore
    # come from that committed manifest, not from the disposable one written beside the assignment.
    committed = _cli_manifest_path()
    digest = manifest_sha if manifest_sha is not None else hashlib.sha256(
        committed.read_bytes()).hexdigest()
    try:
        inv_sha = r3_gate.candidate_bound_authority_inventory(
            repo_root, head, tree=tree)["INVENTORY_SHA256"]
    except Exception:
        inv_sha = "0" * 64
    try:
        population = list(r3_cli.selector_specification(
            "authoritative", manifest_path=committed)["selectors"])
    except Exception:
        population = []
    path = tmp / "authorization.json"
    path.write_text(json.dumps({
        "authority": "CENTRAL_ENGINEERING_R4_AUTHORIZATION",
        "repository": str(repo_root),
        "execution_ref": "refs/heads/arena/2992a1da-agrisence",
        "candidate_head": head, "candidate_tree": tree, "run_id": run_id,
        "manifest_identity": digest, "inventory_identity": inv_sha,
        "control_manifest_sha256": digest, "inventory_sha256": inv_sha,
        "mode": "authoritative", "population": population,
        "population_sha256": r3_cli.population_digest(population),
    }, indent=2) + "\n", encoding="utf-8")
    return path


def _record(tmp: Path, manifest: Path, *, head: str = CANDIDATE_HEAD,
            tree: str = CANDIDATE_TREE, manifest_sha: str | None = None,
            repo_root: Path | None = None) -> Path:
    return _fully_bound_record(tmp, manifest, head=head, tree=tree,
                               repo_root=repo_root or _repo(), manifest_sha=manifest_sha)


def main() -> int:
    from a7h import r3_cli, r3_gate  # noqa: PLC0415

    c = Controls()
    repo = _repo()

    def _drive(*, record: Path | None, boundary_records: list[dict[str, Any]],
               manifest: Path, env_extra: dict[str, str] | None = None,
               repo_root: Path | None = None, candidate: str = CANDIDATE_HEAD,
               tree: str = CANDIDATE_TREE, parent: str = CANDIDATE_PARENT,
               issuance: bool = True) -> dict[str, Any]:
        """Run the real entry point in authoritative mode, capturing what it decided."""
        import io
        import contextlib

        from a7h import r4_issuance  # noqa: PLC0415

        # The record the caller pointed at is a *claim*; the issuance half is supplied by an isolated
        # in-memory owner key that signs exactly those bytes. ``_drive`` owns that key so the fixture
        # never touches the network and never creates anything on the owner's repository, and a control
        # can still remove it (``issuance=False``) to demonstrate the gate refusing a binding-only
        # record.
        fixture = None
        if record is not None and issuance:
            payload = json.loads(Path(record).read_text(encoding="utf-8"))
            if not any(payload.get(marker) is True for marker in r4_issuance.FIXTURE_MARKERS):
                fixture = r4_issuance.fixture_signature(
                    payload, runtime=r4_issuance.runtime_identity())
                Path(record).write_text(
                    json.dumps(fixture.record, indent=2) + "\n", encoding="utf-8")

        saved_env = {k: os.environ.get(k) for k in
                     (AUTHORITY_ENV, "A7_PUBLICATION_ORIGIN", "A7_REMOTE_HEAD",
                      "A7_R4_AUTHORIZED", "A7_RUN_ROOT", "A7_REPO_ROOT",
                      "A7_REFUSAL_RECORD_ROOT")}
        saved_boundary = r3_cli._authoritative_dispatch_boundary

        def _instrumented_boundary(request: dict[str, Any]) -> dict[str, Any]:
            boundary_records.append({"reached": True, "request": request})
            return {"boundary": "AUTHORITATIVE_DISPATCH_BOUNDARY", "reached": True,
                    "executed": False, "stop": True,
                    "final_population": None, "population_source": request.get("population_source"),
                    "note": "instrumented: recorded entry, dispatched nothing"}

        try:
            os.environ.pop(AUTHORITY_ENV, None)
            os.environ.pop("A7_R4_AUTHORIZED", None)
            os.environ["A7_REPO_ROOT"] = str(repo_root or repo)
            os.environ["A7_PUBLICATION_ORIGIN"] = (
                "https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence.git")
            os.environ["A7_REMOTE_HEAD"] = candidate
            # Records of the attempt go to the scratch tree. A control that writes into the committed
            # evidence tree dirties the worktree it then requires to be clean.
            os.environ["A7_REFUSAL_RECORD_ROOT"] = str(manifest.parent / "records")
            if record is not None:
                os.environ[AUTHORITY_ENV] = str(record)
            os.environ.update(env_extra or {})
            r3_cli._authoritative_dispatch_boundary = _instrumented_boundary
            out = io.StringIO()
            import contextlib as _ctx
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()), \
                    (fixture or _ctx.nullcontext()):
                code = r3_cli.main(["--mode", "authoritative", "--assignment",
                                    str(_write_assignment(manifest, repo_root=repo_root or repo,
                                                          candidate=candidate, tree=tree,
                                                          parent=parent))])
            printed = out.getvalue().strip()
            try:
                record: dict[str, Any] = json.loads(printed)
            except json.JSONDecodeError:
                record = {}
            return {"exit_code": code, "record": record,
                    "stdout_tail": printed.splitlines()[-40:]}
        finally:
            r3_cli._authoritative_dispatch_boundary = saved_boundary
            for key, value in saved_env.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value

    def _write_assignment(manifest: Path, *, repo_root: Path | None = None,
                          candidate: str = CANDIDATE_HEAD, tree: str = CANDIDATE_TREE,
                          parent: str = CANDIDATE_PARENT) -> Path:
        """An explicit authoritative assignment, so the gate is not the thing under test."""
        path = manifest.parent / "assignment.json"
        resolved = _cli_manifest_path()
        path.write_text(json.dumps({
            "repository": str(repo_root or repo),
            "origin": "https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence.git",
            "branch": "arena/2992a1da-agrisence",
            "publication_target": "refs/heads/arena/2992a1da-agrisence",
            "candidate_head": candidate, "candidate_tree": tree,
            "candidate_parent": parent, "write_scope": WRITE_SCOPE,
            "mode": "authoritative", "run_id": RUN_ID,
            "common_baseline": r3_gate.IMMUTABLE_COMMON_BASELINE,
            "stray_ref": "refs/heads/arena/2992a1da-agrisense",
            "stray_ref_head": "515f0fbefed8ac73712fab764aeb4423a0e54f83",
            "control_manifest_sha256": hashlib.sha256(resolved.read_bytes()).hexdigest(),
            # The exact permitted population, from the same authority the gate consults. A
            # hand-written list here would make the assignment's own population unbound.
            "population": list(r3_cli.selector_specification(
                "authoritative", manifest_path=resolved)["selectors"]),
            "expected_runtime": {d: "fixture" for d in r3_gate.RUNTIME_IDENTITY_DOMAINS},
            "source_inventory_sha256": r3_gate.inventory_digest(
                r3_gate.source_inventory(repo_root or repo, WRITE_SCOPE)[1]),
            "approved_execution_mode": "authoritative",
            "private_runtime_assignment": "fixture", "fresh_run_assignment": "fixture",
            # The frozen reference population, exactly as a certifying assignment carries it.
            "protected_refs": dict(r3_gate.FROZEN_PROTECTED_REFS),
        }, indent=2) + "\n", encoding="utf-8")
        return path

    # ------------------------------------------------------------- 1. absent authority
    def c1_absent_authority() -> dict[str, Any]:
        with tempfile.TemporaryDirectory(prefix="a7-s04-absent-") as name:
            tmp = Path(name)
            manifest = _manifest(tmp)
            reached: list[dict[str, Any]] = []
            obs = _drive(record=None, boundary_records=reached, manifest=manifest)
            printed_authorization = (tmp / "assignment.json").exists()
        assert obs["exit_code"] != 0, obs
        assert reached == [], f"the boundary was reached without any authority: {reached}"
        assert any("NO_AUTHORIZATION_RECORD" in line for line in obs["stdout_tail"]), \
            obs["stdout_tail"][-6:]
        return {"exit_code": obs["exit_code"], "reason": "NO_AUTHORIZATION_RECORD",
                "boundary_reached": False, "assignment_written": printed_authorization}

    c.run("S04-1-ABSENT_AUTHORITY", c1_absent_authority,
          classification="HOST_ONLY_CONNECTED_CALLSITE_EXECUTION")

    # ------------------------------------------------------------- 2. failed mandatory precondition
    def c2_failed_mandatory_precondition() -> dict[str, Any]:
        """A valid record, but a mandatory live precondition does not hold."""
        with tempfile.TemporaryDirectory(prefix="a7-s04-precond-") as name:
            tmp = Path(name)
            manifest = _manifest(tmp)
            record = _record(tmp, manifest)
            reached: list[dict[str, Any]] = []
            # R4 authorization is not granted: the precondition must hold it shut.
            obs = _drive(record=record, boundary_records=reached, manifest=manifest)
        assert reached == [], f"the boundary was reached on a failed precondition: {reached}"
        assert obs["exit_code"] == 69, obs["exit_code"]
        record = obs["record"]
        assert record.get("status") == "AUTHORIZED_BUT_HELD", record.get("status")
        # Which precondition failed depends on the checkout: this working tree is ahead of the
        # reviewed candidate, so the candidate-identity preconditions fail here as well. The
        # property under test is that some mandatory precondition failing keeps the path shut, and
        # that the record names them rather than reporting a bare refusal.
        failed = sorted(name for name, check in (record.get("preconditions") or {}).items()
                        if not check.get("ok"))
        assert failed, record.get("preconditions")
        assert record.get("final_population_dispatched") is False, record
        assert record.get("dispatched_stages") == [], record
        return {"exit_code": 69, "status": "AUTHORIZED_BUT_HELD",
                "failed_preconditions_observed": failed,
                "boundary_reached": False, "dispatched_stages": 0}

    c.run("S04-2-FAILED_MANDATORY_PRECONDITION", c2_failed_mandatory_precondition,
          classification="HOST_ONLY_CONNECTED_CALLSITE_EXECUTION")

    # ------------------------------------------------------------- 3. contradictory authority
    def c3_contradictory_authority() -> dict[str, Any]:
        """A record that binds a different candidate is refused before any decision is made."""
        with tempfile.TemporaryDirectory(prefix="a7-s04-contra-") as name:
            tmp = Path(name)
            manifest = _manifest(tmp)
            record = _record(tmp, manifest, head=CANDIDATE_TREE)  # plausible, wrong
            reached: list[dict[str, Any]] = []
            obs = _drive(record=record, boundary_records=reached, manifest=manifest)
        assert reached == [], reached
        record = obs["record"]
        assert record.get("reason_code") == "AUTHORIZATION_RECORD_DOES_NOT_BIND_CANDIDATE", record
        assert obs["exit_code"] == 69, obs["exit_code"]
        return {"exit_code": 69, "reason": "AUTHORIZATION_RECORD_DOES_NOT_BIND_CANDIDATE",
                "boundary_reached": False,
                "problems": record.get("detail", {}).get("problems")}

    c.run("S04-3-CONTRADICTORY_AUTHORITY", c3_contradictory_authority,
          classification="HOST_ONLY_CONNECTED_CALLSITE_EXECUTION")

    # ------------------------------------------------ 4. authority bound to a different manifest
    #
    # This control was named EXPIRED_AUTHORITY. Nothing expires it. It substitutes the control
    # manifest digest in the authorization record, so what it demonstrates is a *binding mismatch*,
    # not the passage of time. There is no clock authority anywhere in this codebase - no issue time,
    # no expiry time, no trusted now - so a control named for expiry was asserting a property that
    # could not fail for the reason its name gave. Central's requirement is to rename it unless a
    # real clock authority exists; none does, so the name now states the defect it injects.
    def c4_manifest_binding_mismatch() -> dict[str, Any]:
        """An authority whose recorded manifest digest does not bind the manifest present."""
        with tempfile.TemporaryDirectory(prefix="a7-s04-expired-") as name:
            tmp = Path(name)
            manifest = _manifest(tmp)
            record = _record(tmp, manifest, manifest_sha="0" * 64)
            reached: list[dict[str, Any]] = []
            obs = _drive(record=record, boundary_records=reached, manifest=manifest)
        assert reached == [], reached
        record = obs["record"]
        assert record.get("reason_code") == "AUTHORIZATION_RECORD_DOES_NOT_BIND_CANDIDATE", record
        problems = record.get("detail", {}).get("problems") or []
        assert any("control manifest digest" in str(p) for p in problems), problems
        return {"exit_code": obs["exit_code"],
                "reason": "AUTHORIZATION_RECORD_DOES_NOT_BIND_CANDIDATE",
                "binding": "control_manifest_sha256", "boundary_reached": False}

    c.run("S04-4-MANIFEST_BINDING_MISMATCH", c4_manifest_binding_mismatch,
          classification="HOST_ONLY_CONNECTED_CALLSITE_EXECUTION")

    # ------------------------------------------------------------- 5. valid synthetic -> boundary
    def c5_valid_synthetic_reaches_boundary() -> dict[str, Any]:
        """The case that was impossible before: every precondition holds and the path arrives.

        This runs against a **clean disposable clone at the candidate commit**, because the live
        preconditions include "this checkout is the candidate and it is clean" - a working checkout
        that is ahead of the reviewed candidate can never satisfy them, and asserting otherwise would
        be asserting a fiction. The module under test is the working tree's; the repository the
        conditions are evaluated against is a clean copy at the same commit, so the two agree by
        construction and the committed candidate is stated in the evidence.

        The grant here is a bounded synthetic *record*: the same ``A7_CENTRAL_R4_AUTHORIZATION``
        binding the other controls point at, carrying this candidate's HEAD, tree and manifest
        digest. Nothing is set in the environment that switches the decision on; the record is the
        only input, so what this control demonstrates is that a correctly bound record is accepted,
        not that a variable can open the gate. Central has issued no such record. The boundary it
        reaches is instrumented and dispatches nothing.
        """
        head = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"],
                              capture_output=True, text=True, check=True).stdout.strip()
        tree = subprocess.run(["git", "-C", str(repo), "rev-parse", f"{head}^{{tree}}"],
                              capture_output=True, text=True, check=True).stdout.strip()
        parent = subprocess.run(["git", "-C", str(repo), "rev-parse", f"{head}^"],
                                capture_output=True, text=True, check=True).stdout.strip()
        dirty = subprocess.run(["git", "-C", str(repo), "status", "--porcelain"],
                               capture_output=True, text=True, check=True).stdout.strip()
        assert not dirty, ("control 5 requires a committed candidate; the worktree is dirty: "
                           f"{dirty.splitlines()[:5]}")
        with tempfile.TemporaryDirectory(prefix="a7-s04-valid-") as name:
            tmp = Path(name)
            clone = tmp / "repo"
            subprocess.run(["git", "clone", "--quiet", "--no-hardlinks", "--shared", str(repo),
                            str(clone)], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(clone), "config", "user.name", "A7 Control"], check=True)
            subprocess.run(["git", "-C", str(clone), "config", "user.email",
                            "a7-control@example.invalid"], check=True)
            loaded = subprocess.run(["git", "-C", str(clone), "rev-parse", "HEAD"],
                                    capture_output=True, text=True, check=True).stdout.strip()
            assert loaded == head, (loaded, head)
            manifest = _manifest(tmp)
            record = _record(tmp, manifest, head=head, tree=tree, repo_root=clone)
            reached: list[dict[str, Any]] = []
            obs = _drive(record=record, boundary_records=reached, manifest=manifest,
                         repo_root=clone,
                         candidate=head, tree=tree, parent=parent)
        assert len(reached) == 1, (f"the boundary was reached {len(reached)} times",
                                   obs["stdout_tail"][-5:])
        request = reached[0]["request"]
        assert request["authorization"]["decision"] == "AUTHORIZED", request["authorization"]
        assert request["authorization"]["authorized"] is True, request["authorization"]
        assert request["authorization"]["unconditional_literal"] is False, request["authorization"]
        assert os.environ.get("A7_R4_AUTHORIZED") != "1", "no environment switch may be in play"
        assert request["authorization"]["failed_preconditions"] == [], request["authorization"]
        record = obs["record"]
        assert record.get("status") == "DISPATCH_BOUNDARY_REACHED", record.get("status")
        assert record.get("final_population_dispatched") is False, record
        assert record.get("dispatched_stages") == [], record
        assert obs["exit_code"] == 0, obs["exit_code"]
        return {"decision": request["authorization"]["decision"],
                "failed_preconditions": [],
                "boundary_reached": True, "boundary_executed": False,
                "final_population_dispatched": False,
                "instrumentation": "module attribute replacement returning stop=True",
                "exit_code": obs["exit_code"],
                "preconditions_evaluated": request["authorization"]["precondition_count"],
                "checkout": "clean disposable clone at the candidate commit",
                "candidate_head": head, "candidate_tree": tree}

    c.run("S04-5-VALID_SYNTHETIC_REACHES_BOUNDARY",
          c5_valid_synthetic_reaches_boundary,
          classification="NONEXECUTING_DISPATCH_FIXTURE")

    # ------------------------------------------------------------- 6. default denial
    def c6_default_denial() -> dict[str, Any]:
        """The decision denies unless every mandatory precondition was evaluated and held."""
        checks_all_ok = {name: {"ok": True} for name in
                         ("a", "b", "c", "d", "e", "f", "g", "h", "i")}
        checks_one_bad = dict(checks_all_ok, i={"ok": False})
        # Drive the real evaluation function through the same code the CLI uses.
        import a7h.r3_cli as cli
        src = (HERE / "r3_cli.py").read_text(encoding="utf-8")
        assert 'preconditions.get("authorized") is True' in src, \
            "the consumer does not read an explicit decision"
        assert 'authorized = not failed' in src, "the decision is not derived from failed checks"
        assert 'unconditional_literal": False' in src, "the decision does not declare itself derived"
        # And the function itself, for a failing precondition set.
        with tempfile.TemporaryDirectory(prefix="a7-s04-deny-") as name:
            tmp = Path(name)
            manifest = _manifest(tmp)
            assignment = r3_gate.Assignment.from_dict(json.loads(
                _write_assignment(manifest).read_text(encoding="utf-8")))
            os.environ.pop("A7_R4_AUTHORIZED", None)
            os.environ["A7_REPO_ROOT"] = str(repo)
            result = cli._authoritative_preconditions(assignment=assignment,
                                                     manifest_path=manifest)
        assert result["authorized"] is False, result
        assert result["decision"] == "DENIED", result
        assert "final_population_authorized" in result["failed"], result["failed"]
        return {"authorized": result["authorized"], "decision": result["decision"],
                "failed": result["failed"][:3], "failed_count": result["failed_count"],
                "mandatory_check_count": result["mandatory_check_count"],
                "consumer_reads_explicit_decision": True}

    c.run("S04-6-DEFAULT_DENIAL", c6_default_denial,
          classification="HOST_ONLY_CONNECTED_CALLSITE_EXECUTION")

    # ------------------------------------------------ 7. bindings alone are not an authorization
    def c7_bindings_without_issuance() -> dict[str, Any]:
        """A fully bound record with no issuance signature is refused as a claim, not a grant.

        This is the gap the issuance contract closes, demonstrated through the real callsite: the
        record binds every authority - so every binding check passes - and the gate still refuses,
        because nothing independent covers it. The refusal names the issuance half, which
        distinguishes it from the binding refusals above.
        """
        from a7h import r4_issuance  # noqa: PLC0415
        with tempfile.TemporaryDirectory(prefix="a7-s04-noiss-") as name:
            tmp = Path(name)
            manifest = _manifest(tmp)
            head = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"],
                                  capture_output=True, text=True, check=True).stdout.strip()
            tree = subprocess.run(["git", "-C", str(repo), "rev-parse", f"{head}^{{tree}}"],
                                  capture_output=True, text=True, check=True).stdout.strip()
            parent = subprocess.run(["git", "-C", str(repo), "rev-parse", f"{head}^"],
                                    capture_output=True, text=True, check=True).stdout.strip()
            record = _record(tmp, manifest, head=head, tree=tree, repo_root=repo)
            reached: list[dict[str, Any]] = []
            obs = _drive(record=record, boundary_records=reached, manifest=manifest,
                         candidate=head, tree=tree, parent=parent, issuance=False)
        assert reached == [], f"the boundary was reached without an issuance signature: {reached}"
        assert obs["exit_code"] != 0, obs["exit_code"]
        record = obs["record"]
        assert record.get("reason_code") in (r4_issuance.R_BLOCK_ABSENT,
                                             r4_issuance.R_SIGNATURE_ABSENT), record
        assert record.get("detail", {}).get("bindings_checked") == 13, \
            ("the record must be refused for the missing signature, not for an unbound field",
             record.get("detail", {}).get("problems"))
        return {"exit_code": obs["exit_code"], "reason": r4_issuance.R_SIGNATURE_ABSENT,
                "boundary_reached": False, "dispatched_stages": 0,
                "bindings_checked": record.get("detail", {}).get("bindings_checked"),
                "binding_problems": record.get("detail", {}).get("problems")}

    c.run("S04-7-BINDINGS_WITHOUT_ISSUANCE", c7_bindings_without_issuance,
          classification="HOST_ONLY_CONNECTED_CALLSITE_EXECUTION")

    summary = c.summary()
    text = json.dumps(summary, indent=2) + "\n"
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(text, encoding="utf-8")
    sys.stdout.write(text)
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
