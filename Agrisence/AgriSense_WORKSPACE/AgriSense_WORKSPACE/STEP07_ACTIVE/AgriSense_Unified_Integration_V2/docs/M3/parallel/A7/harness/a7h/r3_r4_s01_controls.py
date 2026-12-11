"""A7-CP01-R3-R4 S01 controls: the immutable baseline, enforced by the normal gate.

Central's finding: the scope gate took its common baseline *from the assignment* and required only
that the field was non-empty. An assigned premise is one the caller chooses, so a caller could name a
commit that already contains the out-of-scope change and watch the ownership comparison come out
clean.

These controls drive the real ``EntryGate.require()`` - the method the runner actually calls - against
disposable clones of this repository. Nothing here inspects source text to decide an outcome: each
control builds an assignment, calls the gate, and reports the gate's own reason code.

Control 5 is the one that matters. It does not merely show that a substituted baseline is refused; it
constructs the concealment an assigned baseline would have enabled - an out-of-scope commit hidden
behind a baseline that postdates it - and shows the gate refusing, with the same change still visible
to the immutable comparison.

Run:  python3 -m a7h.r3_r4_s01_controls <output.json>
Exit: 0 only when every control records OK.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable

HERE = Path(__file__).resolve().parent
if str(HERE.parent) not in sys.path:
    sys.path.insert(0, str(HERE.parent))

#: The accepted identities this checkpoint was entered at.
ENTRY_HEAD = "37cdf1f36078445e413ce0e4f85083f4f00fb9ad"
ENTRY_TREE = "d283f5f9381b62924ad5ef4d3e6aee437d66a58e"
ENTRY_PARENT = "d2177da0b2cceceb37955cce70084fee246dc939"
IMMUTABLE = "d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d"
WRITE_SCOPE = ("Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/"
               "AgriSense_Unified_Integration_V2/docs/M3/parallel/A7")


def _git(repo: Path, *args: str) -> tuple[int, str]:
    p = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, timeout=180)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


class Controls:
    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []

    def run(self, name: str, fn: Callable[[], Any], *, classification: str, detail: str = "") -> None:
        try:
            observed = fn()
            self.rows.append({"control": name, "ok": True, "observed": observed,
                              "classification": classification, "detail": detail})
        except AssertionError as exc:
            self.rows.append({"control": name, "ok": False, "observed": {"assertion": str(exc)},
                              "classification": classification, "detail": detail})
        except Exception as exc:  # recorded, never hidden
            self.rows.append({"control": name, "ok": False,
                              "observed": {"error": f"{type(exc).__name__}: {exc}"},
                              "classification": classification, "detail": detail})

    def summary(self) -> dict[str, Any]:
        failed = [r["control"] for r in self.rows if not r["ok"]]
        return {"schema": "a7-r3-r4-s01-controls/1",
                "executed_candidate": {"head": ENTRY_HEAD, "tree": ENTRY_TREE,
                                       "parent": ENTRY_PARENT},
                "immutable_common_baseline": IMMUTABLE,
                "controls": self.rows, "total": len(self.rows),
                "passed": len(self.rows) - len(failed), "failed": failed, "ok": not failed}


def _assignment_dict(repo: Path, *, head: str, tree: str, parent: str,
                     baseline: str | None = IMMUTABLE, mode: str = "host-only",
                     derived: bool = True) -> dict[str, Any]:
    """A complete, otherwise-plausible assignment. ``derived`` keeps it non-certifying."""
    raw: dict[str, Any] = {
        "repository": str(repo),
        "origin": "https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence.git",
        "branch": "arena/2992a1da-agrisence",
        "publication_target": "refs/heads/arena/2992a1da-agrisence",
        "candidate_head": head,
        "candidate_tree": tree,
        "candidate_parent": parent,
        "write_scope": WRITE_SCOPE,
        "mode": mode,
        # Named in every mode, as a real assignment does: the gate refuses an assignment that does not
        # say which stray reference it is containing. The observation itself is the gate's own,
        # taken fresh from the authenticated remote.
        "stray_ref": "refs/heads/arena/2992a1da-agrisense",
        "stray_ref_head": "515f0fbefed8ac73712fab764aeb4423a0e54f83",
    }
    if baseline is not None:
        raw["common_baseline"] = baseline
    if derived:
        raw["derived"] = True
    return raw


def main() -> int:
    from a7h import r3_gate  # noqa: PLC0415

    source_repo = Path(subprocess.run(
        ["git", "-C", str(HERE), "rev-parse", "--show-toplevel"],
        capture_output=True, text=True, check=True).stdout.strip())
    c = Controls()

    def _disposable(tmp: Path, label: str, *, with_out_of_scope_commit: bool = False) -> Path:
        """A clone at the entry candidate, optionally with one out-of-scope commit on top."""
        dest = tmp / label
        rc, out = _git(source_repo, "clone", "--quiet", "--no-hardlinks", "--shared",
                       str(source_repo), str(dest))
        if rc != 0:
            raise RuntimeError(f"clone failed: {out[-400:]}")
        # A worktree holds one branch at a time, so the disposable clone carries the assigned branch
        # name at the assigned candidate. Otherwise the fixture's failure mode is "wrong branch" and
        # the baseline controls would be asserting about the wrong refusal.
        _git(dest, "checkout", "--quiet", "-B", "arena/2992a1da-agrisence", ENTRY_HEAD)
        # A clone's origin is the local source path. The fixture must carry the exact approved
        # authenticated origin, or every control would fail on ORIGIN_UNEXPECTED instead of on the
        # premise under test. No network operation is performed: the URL is only assigned, and the
        # controls never fetch.
        _git(dest, "remote", "set-url", "origin",
             "https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence.git")
        _git(dest, "config", "user.name", "A7 Control")
        _git(dest, "config", "user.email", "a7-control@example.invalid")
        if with_out_of_scope_commit:
            # A file the fixed A7 write root does not contain. This is the change a substituted
            # baseline would be used to conceal.
            outside = dest / "PRODUCTION_BACKEND_WRITE.txt"
            outside.write_text("out-of-scope change\n", encoding="utf-8")
            _git(dest, "add", "PRODUCTION_BACKEND_WRITE.txt")
            rc, out = _git(dest, "commit", "--quiet", "-m", "out-of-scope write outside the A7 root")
            if rc != 0:
                raise RuntimeError(f"commit failed: {out[-400:]}")
        return dest

    def _drive(repo: Path, *, baseline: str | None, head: str | None = None,
               mode: str = "host-only", derived: bool = True,
               extra: dict[str, Any] | None = None) -> dict[str, Any]:
        """Build an assignment and call the real gate entry point the runner uses."""
        head = head or _git(repo, "rev-parse", "HEAD")[1].strip()
        tree = _git(repo, "rev-parse", f"{head}^{{tree}}")[1].strip()
        parent = _git(repo, "rev-parse", f"{head}^")[1].strip()
        raw = _assignment_dict(repo, head=head, tree=tree, parent=parent, baseline=baseline,
                              mode=mode, derived=derived)
        if extra:
            raw.update(extra)
        construction: dict[str, Any] = {"attempted": True}
        try:
            assignment = r3_gate.Assignment.from_dict(raw)
            construction.update({"ok": True, "stored_baseline":
                                 getattr(assignment, "common_baseline", None)})
        except Exception as exc:
            return {"construction": {"attempted": True, "ok": False,
                                     "error": f"{type(exc).__name__}: {exc}"},
                    "gate": None, "assignment_raw_baseline": baseline}
        gate = r3_gate.EntryGate(assignment, repo_root=repo, toolchain_root=None, run_root=None,
                                 runtime_probe=None)
        try:
            result = gate.require(include_runtime=False)
            return {"construction": construction, "gate": result.as_dict(),
                    "assignment_raw_baseline": baseline}
        except r3_gate.GateRefused as exc:
            return {"construction": construction, "gate": exc.result.as_dict(),
                    "assignment_raw_baseline": baseline}

    with tempfile.TemporaryDirectory(prefix="a7-s01-") as tmp_name:
        tmp = Path(tmp_name)

        # ---------------------------------------------------------------- control 1: positive
        def c1_correct_baseline_and_valid_scope() -> dict[str, Any]:
            repo = _disposable(tmp, "c1")
            obs = _drive(repo, baseline=IMMUTABLE)
            gate = obs["gate"] or {}
            checks = {c["check_id"]: c for c in gate.get("checks", [])}
            assert obs["construction"]["ok"] is True, obs["construction"]
            assert obs["construction"]["stored_baseline"] == IMMUTABLE, obs["construction"]
            assert "common_baseline" in checks, sorted(checks)
            assert checks["common_baseline"]["ok"] is True, checks["common_baseline"]
            assert checks["common_baseline"]["observed"]["evaluated_baseline"] == IMMUTABLE
            # The ownership comparison ran against the immutable constant, not the assignment.
            assert checks["write_scope"]["observed"]["baseline"] == IMMUTABLE, checks["write_scope"]
            assert checks["write_scope"]["observed"]["baseline_source"] == \
                "IMMUTABLE_COMMON_BASELINE", checks["write_scope"]
            return {"reason_code": gate["reason_code"], "failed_check": gate["failed_check"],
                    "baseline_used_by_scope": checks["write_scope"]["observed"]["baseline"],
                    "changed_path_count": checks["write_scope"]["observed"]["changed_path_count"],
                    "out_of_scope": checks["write_scope"]["observed"]["out_of_scope"]}

        c.run("S01-1-IMMUTABLE_BASELINE_AND_VALID_SCOPE", c1_correct_baseline_and_valid_scope,
              classification="HOST_ONLY_CONNECTED_CALLSITE_EXECUTION")

        # ---------------------------------------------------------------- control 2: missing
        def c2_missing_baseline_identity() -> dict[str, Any]:
            """An absent baseline is accepted only because it resolves to the immutable constant.

            The distinction the defect was about is not "absent is allowed" but "absent cannot mean
            *anything*". An absent value is normalised to the immutable baseline, so it cannot widen
            the premise; a certifying assignment must still state it explicitly.
            """
            repo = _disposable(tmp, "c2")
            absent = _drive(repo, baseline=None)
            explicit_empty = _drive(repo, baseline="")
            stored = []
            for label, obs in (("absent", absent), ("empty", explicit_empty)):
                assert obs["construction"]["ok"] is True, (label, obs["construction"])
                assert obs["construction"]["stored_baseline"] == IMMUTABLE, (label, obs["construction"])
                stored.append(obs["construction"]["stored_baseline"])
                checks = {c["check_id"]: dict(c["observed"]) for c in (obs["gate"] or {}).get("checks", [])}
                # The baseline check ran, passed, and recorded what it was given.
                assert checks.get("common_baseline", {}).get("immutable_baseline") == IMMUTABLE, \
                    (label, checks.get("common_baseline"))
                assert checks["common_baseline"]["evaluated_baseline"] == IMMUTABLE, \
                    (label, checks["common_baseline"])
                assert checks["common_baseline"]["declared_baseline"] == "", \
                    (label, checks["common_baseline"])
            # A certifying assignment, by contrast, must state it: absence is not authority.
            # A certifying assignment that carries everything *except* the baseline, so the refusal
            # reached is specifically the missing-baseline one. The remaining certifying fields are
            # placeholders that never reach the gate: construction refuses before any check runs.
            certifying = _drive(repo, baseline=None, mode="readiness", derived=False,
                                extra={"source_inventory_sha256": "0" * 64,
                                       "control_manifest_sha256": "0" * 64,
                                       "approved_execution_mode": "readiness",
                                       "private_runtime_assignment": "unused-in-construction",
                                       "fresh_run_assignment": "unused-in-construction",
                                       "population": ["A7-N01"],
                                       "expected_runtime": {d: "unspecified"
                                                            for d in r3_gate.RUNTIME_IDENTITY_DOMAINS}})
            assert certifying["construction"]["ok"] is False, certifying["construction"]
            assert "BASELINE_MISSING" in certifying["construction"]["error"], \
                certifying["construction"]
            return {"absent_baseline_stored_as": stored[0],
                    "empty_baseline_stored_as": stored[1],
                    "both_resolve_to_immutable": set(stored) == {IMMUTABLE},
                    "certifying_missing_reason": certifying["construction"]["error"]}

        c.run("S01-2-MISSING_BASELINE_IDENTITY", c2_missing_baseline_identity,
              classification="HOST_ONLY_CONNECTED_CALLSITE_EXECUTION")

        # ---------------------------------------------------------------- control 3: substituted
        def c3_substituted_baseline_identity() -> dict[str, Any]:
            repo = _disposable(tmp, "c3")
            # A real, resolvable commit later than the immutable baseline.
            later = _git(repo, "rev-parse", ENTRY_HEAD)[1].strip()
            obs = _drive(repo, baseline=later)
            assert obs["construction"]["ok"] is False, obs["construction"]
            assert "BASELINE_SUBSTITUTED" in obs["construction"]["error"], obs["construction"]
            # The gate refuses it too, independently of the constructor: the check is part of the
            # gate, so an object built some other way cannot slip past it.
            assignment = r3_gate.Assignment.from_dict(_assignment_dict(
                repo, head=ENTRY_HEAD, tree=ENTRY_TREE, parent=ENTRY_PARENT, baseline=IMMUTABLE))
            forced = r3_gate.Assignment(**{**assignment.__dict__, "declared_baseline": later})
            gate = r3_gate.EntryGate(forced, repo_root=repo, toolchain_root=None, run_root=None)
            try:
                gate.require(include_runtime=False)
                raise AssertionError("the gate allowed a substituted baseline")
            except r3_gate.GateRefused as exc:
                result = exc.result
            checks = {c.check_id: c for c in result.checks}
            assert result.reason_code == "BASELINE_SUBSTITUTED", result.as_dict()
            assert result.failed_check == "common_baseline", result.as_dict()
            assert checks["common_baseline"].observed["direction"], checks["common_baseline"]
            assert result.dispatch_permitted is False, result.as_dict()
            # Nothing downstream ran: the refusal is the last thing that happened.
            assert [c.check_id for c in result.checks][-1] == "common_baseline", \
                [c.check_id for c in result.checks]
            return {"constructor_reason": obs["construction"]["error"],
                    "gate_reason_code": result.reason_code,
                    "gate_failed_check": result.failed_check,
                    "substituted_candidate_exists":
                        checks["common_baseline"].observed["substituted_candidate_exists"],
                    "substituted_is_ancestor":
                        checks["common_baseline"].observed["substituted_is_ancestor_of_candidate"],
                    "direction": checks["common_baseline"].observed["direction"],
                    "checks_run_after_refusal": 0,
                    "dispatch_permitted": result.dispatch_permitted}

        c.run("S01-3-SUBSTITUTED_BASELINE_REFUSED", c3_substituted_baseline_identity,
              classification="HOST_ONLY_CONNECTED_CALLSITE_EXECUTION")

        # ---------------------------------------------------------------- control 4: contradictory
        def c4_contradictory_baseline_authority() -> dict[str, Any]:
            repo = _disposable(tmp, "c4")
            # Two baselines named at once: the assignment carries a baseline field, and the object is
            # then handed a different one. The check must judge the object it was given.
            assignment = r3_gate.Assignment.from_dict(_assignment_dict(
                repo, head=ENTRY_HEAD, tree=ENTRY_TREE, parent=ENTRY_PARENT, baseline=IMMUTABLE))
            contradictory = r3_gate.Assignment(
                **{**assignment.__dict__, "declared_baseline": ENTRY_HEAD})
            gate = r3_gate.EntryGate(contradictory, repo_root=repo, toolchain_root=None,
                                     run_root=None)
            try:
                gate.require(include_runtime=False)
                raise AssertionError("the gate allowed a contradictory baseline")
            except r3_gate.GateRefused as exc:
                result = exc.result
            assert result.reason_code == "BASELINE_SUBSTITUTED", result.as_dict()
            assert result.failed_check == "common_baseline", result.as_dict()
            obs = {c.check_id: dict(c.observed) for c in result.checks}
            # The three identity roles are reported separately, so they cannot be collapsed.
            assert obs["common_baseline"]["identity_roles"] == list(r3_gate.IDENTITY_ROLES), \
                obs["common_baseline"]
            assert obs["common_baseline"]["immutable_baseline"] == IMMUTABLE, obs["common_baseline"]
            assert obs["common_baseline"]["declared_baseline"] == ENTRY_HEAD, obs["common_baseline"]
            assert obs["common_baseline"]["evaluated_baseline"] == IMMUTABLE, obs["common_baseline"]
            # write_scope never ran, so no ownership conclusion was reached from a bad premise.
            assert "write_scope" not in obs, sorted(obs)
            return {"reason_code": result.reason_code,
                    "failed_check": result.failed_check,
                    "identity_roles": obs["common_baseline"]["identity_roles"],
                    "immutable_baseline": obs["common_baseline"]["immutable_baseline"],
                    "declared_baseline": obs["common_baseline"]["declared_baseline"],
                    "write_scope_reached": "write_scope" in obs}

        c.run("S01-4-CONTRADICTORY_BASELINE_AUTHORITY", c4_contradictory_baseline_authority,
              classification="HOST_ONLY_CONNECTED_CALLSITE_EXECUTION")

        # ---------------------------------------------------------------- control 5: concealment
        def c5_substitution_cannot_conceal_out_of_scope() -> dict[str, Any]:
            """The case the defect enabled: an out-of-scope commit hidden by a later baseline.

            The clone carries one commit that writes outside the A7 root. Assigning the *tip* as the
            baseline makes the changed-path inventory relative to it come out empty - the change
            disappears from the comparison. The immutable baseline still sees it. The gate must
            refuse the assignment, and the comparison it actually runs must still show the path.
            """
            repo = _disposable(tmp, "c5", with_out_of_scope_commit=True)
            tip = _git(repo, "rev-parse", "HEAD")[1].strip()
            # Measured, not assumed: what each baseline would have enumerated.
            _rc, out_immutable = _git(repo, "diff", "--name-only", "-z", IMMUTABLE, "HEAD")
            immutable_paths = [p for p in out_immutable.split("\0") if p]
            _rc, out_tip = _git(repo, "diff", "--name-only", "-z", tip, "HEAD")
            tip_paths = [p for p in out_tip.split("\0") if p]
            hidden = "PRODUCTION_BACKEND_WRITE.txt"
            assert hidden in "\n".join(immutable_paths), immutable_paths[-5:]
            assert tip_paths == [], tip_paths  # the concealment really would have worked
            # Now drive the normal gate with the concealing baseline.
            obs = _drive(repo, baseline=tip)
            assert obs["construction"]["ok"] is False, obs["construction"]
            assert "BASELINE_SUBSTITUTED" in obs["construction"]["error"], obs["construction"]
            # And with the immutable baseline, the gate sees the out-of-scope path and refuses it.
            factual = _drive(repo, baseline=IMMUTABLE)
            gate = factual["gate"] or {}
            checks = {c["check_id"]: c for c in gate.get("checks", [])}
            write_scope = checks.get("write_scope", {})
            assert factual["construction"]["ok"] is True, factual["construction"]
            assert gate["allowed"] is False, gate
            assert write_scope.get("reason_code") == "OUT_OF_SCOPE_CANDIDATE_PATH", write_scope
            assert hidden in "\n".join(write_scope["observed"]["out_of_scope"]), write_scope
            assert write_scope["observed"]["baseline"] == IMMUTABLE, write_scope
            return {"concealing_baseline": tip,
                    "paths_under_concealing_baseline": tip_paths,
                    "paths_under_immutable_baseline_count": len(immutable_paths),
                    "out_of_scope_path": hidden,
                    "concealment_refused_reason": "BASELINE_SUBSTITUTED",
                    "factual_comparison_reason": write_scope.get("reason_code"),
                    "factual_comparison_failed_check": gate.get("failed_check"),
                    "dispatch_permitted": gate.get("dispatch_permitted")}

        c.run("S01-5-SUBSTITUTION_CANNOT_CONCEAL_OUT_OF_SCOPE",
              c5_substitution_cannot_conceal_out_of_scope,
              classification="HOST_ONLY_CONNECTED_CALLSITE_EXECUTION")

        # ---------------------------------------------------------------- control 6: binding
        def c6_candidate_bound_authority_inventory() -> dict[str, Any]:
            """The inventory is bound to the candidate, and cannot be read as another one."""
            repo = _disposable(tmp, "c6")
            inv = r3_gate.candidate_bound_authority_inventory(repo, ENTRY_HEAD)
            assert inv["CANDIDATE_HEAD"] == ENTRY_HEAD, inv
            assert inv["CANDIDATE_TREE"] == ENTRY_TREE, inv["CANDIDATE_TREE"]
            assert inv["IMMUTABLE_COMMON_BASELINE"] == IMMUTABLE, inv
            assert inv["ABSENT"] == [], inv["ABSENT"]
            assert inv["PIN_MISMATCH"] == [], inv["PIN_MISMATCH"]
            assert inv["SELF_REFERENTIAL"] is False, inv
            # A different candidate must not produce the same binding.
            other = r3_gate.candidate_bound_authority_inventory(repo, ENTRY_PARENT)
            assert other["CANDIDATE_HEAD"] != ENTRY_HEAD, other
            assert other["BINDING_SHA256"] != inv["BINDING_SHA256"], "binding is not candidate-bound"
            return {"candidate_head": inv["CANDIDATE_HEAD"], "candidate_tree": inv["CANDIDATE_TREE"],
                    "file_count": inv["FILE_COUNT"], "writable_count": inv["WRITABLE_COUNT"],
                    "read_only_count": inv["READ_ONLY_COUNT"],
                    "inventory_sha256": inv["INVENTORY_SHA256"],
                    "binding_sha256": inv["BINDING_SHA256"],
                    "different_candidate_binding_differs": True}

        c.run("S01-6-CANDIDATE_BOUND_AUTHORITY_INVENTORY",
              c6_candidate_bound_authority_inventory,
              classification="HOST_ONLY_CONNECTED_CALLSITE_EXECUTION")

    summary = c.summary()
    text = json.dumps(summary, indent=2) + "\n"
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(text, encoding="utf-8")
    sys.stdout.write(text)
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
