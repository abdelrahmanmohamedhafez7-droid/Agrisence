"""G2 consumer-only final closeout: causal controls for F01, F02 and F03.

Every control here changes exactly one named predicate and then runs the *actual* consuming
entrypoint - ``r3_finalize.finalize`` and ``g02_supervisor.verify_observation``. Nothing is a
scripted stand-in for the consumer: if a control refuses, it refuses because the real code refused
at the predicate the control is about.

The fixture is the accepted connected witness's packaging harness (``g02_binding_controls``): a
disposable local bare repository seeded from the checkout, so no real protected reference is moved
and no network publication happens. A fixture never certifies, and F02 is precisely about that
sentence being true at the top-level result rather than only in prose.

These controls exist because three predicates were *optional or self-satisfying*. Each control is
paired with the defect it detects, so a control that stops refusing is evidence the defect returned.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

from a7h import g02_binding_controls as base
from a7h import g02_supervisor as sup
from a7h import r3_finalize as fin

A7 = base.A7
REPO = base.REPO


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inventory_doc(run_dir: Path, work: Path, boundary: str, tree: str, ident: dict) -> dict:
    """The expected inventory, with canonical repository-relative paths.

    The finalizer resolves the evidence root relative to the *repository* it was given, which in a
    fixture is the cloned work tree. Rows therefore have to be stated relative to that same root;
    computing them from some other ancestor produces paths that are correct-looking and not
    canonical, which the F03 predicate correctly refuses.
    """
    root = run_dir.relative_to(work).as_posix()
    required = list(dict.fromkeys(list(fin.mode_required_artifacts(ident["mode"]))
                                  + ["assignment.json", "external_termination_observation.json"]))
    rows = []
    for f in sorted(run_dir.iterdir()):
        if not f.is_file() or f.name.startswith("INVENTORY"):
            continue
        rows.append({"path": f.name,
                     "repo_relative_path": f"{root}/{f.name}",
                     "byte_size": f.stat().st_size,
                     "sha256": _sha(f),
                     "required": f.name in required,
                     "self_referential": f.name == "MANIFEST.sha256"})
    return {"schema": "a7-independent-expected-inventory/1",
            "inventory_class": "INDEPENDENT_EXPECTED",
            "run_id": ident["run_id"],
            "execution_candidate": ident["candidate"],
            "evidence_boundary": {"commit": boundary, "tree": tree},
            "evidence_root_repo_relative": root,
            "required_artifact_names": required, "required_count": len(required),
            "artifact_count": len(rows), "artifacts": rows,
            "derived_from_fetched_remote": False}


def publish_inventory(case: Path, work: Path, run_dir: Path, remote: Path,
                      boundary: str, tree: str, ident: dict,
                      *, name: str = "INVENTORY.json",
                      mutate=None) -> tuple[str, Path, str]:
    """Publish a pinned inventory as its own commit and return (commit, path, repo_relpath)."""
    doc = inventory_doc(run_dir, work, boundary, tree, ident)
    if mutate is not None:
        doc = mutate(doc) or doc
    target = case / name
    target.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n")
    commit = base.publish(work, run_dir, remote, extra={name: target.read_bytes()})
    return commit, target, f"{run_dir.relative_to(work).as_posix()}/{name}"


def finalize(work, remote, run_dir, ident, inv_path, boundary, inv_commit, inv_relpath, *,
             mode=None, digest=None, pins=None, observation=None) -> dict[str, Any]:
    """Run the real finalizer with the full mandatory pin set, then per-control overrides."""
    os.environ[fin.FIXTURE_AUTHORITY_ENV] = str(remote)
    os.environ[fin.FIXTURE_ROOT_ENV] = str(Path(remote).parent)
    assignment_path = run_dir / "assignment.json"
    raw = assignment_path.read_bytes()
    assignment = json.loads(raw.decode("utf-8"))
    observation_path = run_dir / fin.EXTERNAL_OBSERVATION_NAME
    external = json.loads(observation_path.read_text()) if observation_path.is_file() else None
    if observation is not None:
        external = observation

    kwargs: dict[str, Any] = dict(
        run_dir=run_dir, evidence_dir=run_dir, repo=work, origin=str(remote),
        publication_target="refs/heads/evidence",
        expected_candidate=ident["candidate"], expected_tree=ident["tree"],
        expected_run_id=ident["run_id"], expected_invocation_id=ident["invocation_id"],
        protected_refs=base.r3_gate.FROZEN_PROTECTED_REFS,
        stray_containment_head=base.r3_gate.STRAY_CONTAINMENT_HEAD,
        expected_mode=mode or ident["mode"], expected_parent=ident["parent"],
        expected_supervisor_invocation=ident["supervisor_invocation"],
        expected_boundary=boundary,
        assignment=assignment,
        assignment_raw_bytes=raw,
        expected_assignment_sha256=digest or _sha(assignment_path),
        independent_inventory_path=inv_path,
        expected_inventory_sha256=_sha(Path(inv_path)),
        expected_inventory_commit=inv_commit,
        expected_inventory_repo_relpath=inv_relpath,
        control_manifest_path=(A7 / "development/r3_authoritative_runner_engineering"
                               / "requirements_and_control_manifest/control_manifest.json"),
        assigned_control_ids=list(((assignment.get("assigned_population") or {})
                                   .get("control_ids") or [])),
        assigned_selector_mapping=dict(((assignment.get("assigned_population") or {})
                                        .get("control_to_selector") or {})),
        external_observation=external,
    )
    kwargs.update(pins or {})
    return fin.finalize(**kwargs)


def verdict(name, expected, result, note="") -> dict[str, Any]:
    codes = list(result.get("reason_codes") or [])
    return {"control": name, "expected_reason_code": expected,
            "actual_reason_codes": codes, "actual_reason_code": codes[0] if codes else None,
            "refused": bool(codes), "finalized": bool(result.get("finalized")),
            "certified": result.get("certified"),
            "certification_scope": result.get("certification_scope"),
            "failed_at_named_predicate": (codes[:1] == [expected]) if expected else not codes,
            "note": note}


def run_controls(template: Path, root: Path) -> list[dict[str, Any]]:
    root.mkdir(parents=True, exist_ok=True)
    ident = base.identity(template)
    phase_a = json.loads((template / "phase_a_outcome.json").read_text())
    expected_identity = {"candidate": ident["candidate"], "run_id": ident["run_id"],
                         "invocation_id": ident["invocation_id"], "mode": ident["mode"]}
    out: list[dict[str, Any]] = []

    def fresh(name, *, before=None):
        case, remote, work, run_dir = base.build_case(root, name, template)
        if before is not None:
            before(run_dir)
        boundary = base.publish(work, run_dir, remote)
        tree = base._git("rev-parse", f"{boundary}^{{tree}}", cwd=work)
        return case, remote, work, run_dir, boundary, tree

    def complete(name, *, before=None, inv_name="INVENTORY.json", mutate=None):
        case, remote, work, run_dir, boundary, tree = fresh(name, before=before)
        ic, ip, ir = publish_inventory(case, work, run_dir, remote, boundary, tree, ident,
                                       name=inv_name, mutate=mutate)
        return remote, work, run_dir, ip, (boundary, tree), ic, ir

    # ================= F01: the assignment is bound by raw bytes =========================
    remote, work, run_dir, inv, bnd, ic, ir = complete("F01-00-baseline")
    r = finalize(work, remote, run_dir, ident, inv, bnd, ic, ir)
    out.append(verdict("F01-00-fixture-baseline-finalizes", None, r,
                       "the unperturbed fixture finalizes inside fixture scope"))

    r = finalize(work, remote, run_dir, ident, inv, bnd, ic, ir,
                 pins={"expected_assignment_sha256": None})
    out.append(verdict("F01-a-missing-pinned-assignment-digest",
                       fin.R_ASSIGNMENT_DIGEST_REQUIRED, r,
                       "an absent pin refuses instead of disabling the predicate"))

    r = finalize(work, remote, run_dir, ident, inv, bnd, ic, ir,
                 pins={"expected_assignment_sha256": "0" * 64})
    out.append(verdict("F01-b-wrong-pinned-assignment-digest", fin.R_ASSIGNMENT_MISMATCH, r))

    # F01-c: THE RESTYLE. Re-indenting changes the file's bytes but not its canonical dict. A digest
    # over json.dumps(sort_keys=True) is identical here, so the old check passed; a digest over the
    # raw bytes is not, so the new one refuses. This is the control that distinguishes the two.
    case, remote, work, run_dir, boundary, tree = fresh("F01-c-restyled-assignment")
    asg_path = run_dir / "assignment.json"
    original_bytes = asg_path.read_bytes()
    original_dict = json.loads(original_bytes.decode("utf-8"))
    asg_path.write_text(json.dumps(original_dict, indent=4, sort_keys=False) + "\n")
    restyled_bytes = asg_path.read_bytes()
    reserialised_same = (json.dumps(original_dict, indent=2, sort_keys=True)
                         == json.dumps(json.loads(restyled_bytes.decode("utf-8")),
                                       indent=2, sort_keys=True))
    boundary = base.publish(work, run_dir, remote)
    tree = base._git("rev-parse", f"{boundary}^{{tree}}", cwd=work)
    ic_c, inv_c, ir_c = publish_inventory(case, work, run_dir, remote, boundary, tree, ident)
    r = finalize(work, remote, run_dir, ident, inv_c, (boundary, tree), ic_c, ir_c,
                 digest=hashlib.sha256(original_bytes).hexdigest())
    out.append({**verdict("F01-c-restyled-assignment-refused-by-raw-bytes",
                          fin.R_ASSIGNMENT_MISMATCH, r),
                "measured": {"bytes_differ": restyled_bytes != original_bytes,
                             "reserialises_to_the_same_dict": reserialised_same,
                             "raw_sha256_original": hashlib.sha256(original_bytes).hexdigest(),
                             "raw_sha256_restyled": hashlib.sha256(restyled_bytes).hexdigest()},
                "note": ("the bytes changed while the canonical re-serialisation did not; the "
                         "raw-byte binding refuses and the previous digest would have accepted")})

    remote, work, run_dir, inv, bnd, ic, ir = complete("F01-d-no-prespawn-attestation")
    obs = json.loads((run_dir / "external_termination_observation.json").read_text())
    obs.pop("assignment_sha256_before_spawn", None)
    r = finalize(work, remote, run_dir, ident, inv, bnd, ic, ir, observation=obs)
    out.append(verdict("F01-d-observation-lacks-prespawn-attestation",
                       fin.R_EXTERNAL_OBSERVATION_INVALID, r))

    obs2 = json.loads((run_dir / "external_termination_observation.json").read_text())
    obs2["assignment_sha256_before_spawn"] = "a" * 64
    r = finalize(work, remote, run_dir, ident, inv, bnd, ic, ir, observation=obs2)
    out.append(verdict("F01-e-prespawn-attestation-disagrees-with-pin",
                       fin.R_ASSIGNMENT_MISMATCH, r))

    # ================= F01: strict termination types =====================================
    def obs_problems(observation):
        return list(sup.verify_observation(observation, expected=expected_identity,
                                           phase_a=phase_a,
                                           technical_successful=False)["problems"])

    def verify_case(term, name):
        o = json.loads((template / "external_termination_observation.json").read_text())
        o["actual_termination"] = dict(o["actual_termination"], **term)
        return name, obs_problems(o)

    for term, name, expect in [
        ({"returncode": True}, "F01-f-boolean-returncode-is-not-an-exit-code",
         ["TERMINATION_STATUS_ABSENT"]),
        ({"reaped": 1}, "F01-g-reaped-must-be-boolean",
         ["TERMINATION_FIELD_NOT_BOOLEAN:reaped"]),
        ({"succeeded": "no"}, "F01-h-succeeded-must-be-boolean",
         ["TERMINATION_FIELD_NOT_BOOLEAN:succeeded"]),
        ({"signalled": True}, "F01-i-signalled-needs-signal-and-negative-code",
         ["TERMINATION_SIGNAL_VALUE_INVALID"]),
        ({"signal": 9}, "F01-j-signal-present-while-not-signalled",
         ["TERMINATION_SIGNAL_PRESENT_WITHOUT_SIGNAL_FLAG"]),
        ({"succeeded": True}, "F01-k-succeeded-disagrees-with-code",
         ["TERMINATION_SUCCEEDED_DISAGREES_WITH_CODE"]),
        ({"returncode": -15, "signalled": True, "signal": 15, "succeeded": True},
         "F01-l-signalled-but-claims-succeeded", ["TERMINATION_SIGNALLED_BUT_SUCCEEDED"]),
    ]:
        n, problems = verify_case(term, name)
        out.append({"control": n, "injected": term, "problems": problems,
                    "expected_problem_any": expect,
                    "found_expected": any(c in problems for c in expect),
                    "refused": bool(problems)})

    o_real = json.loads((template / "external_termination_observation.json").read_text())
    real_problems = obs_problems(o_real)
    out.append({"control": "F01-m-real-exit-1-is-still-accepted",
                "expected_problem_any": [], "found_expected": not real_problems,
                "refused": bool(real_problems), "problems": real_problems,
                "measured": o_real["actual_termination"],
                "note": ("the accepted historical observation - returncode 1, reaped, not "
                         "signalled, not succeeded - must not be refused by the stricter types")})

    # ================= F02: a fixture never certifies ====================================
    remote, work, run_dir, inv, bnd, ic, ir = complete("F02-00-fixture-scope")
    r = finalize(work, remote, run_dir, ident, inv, bnd, ic, ir)
    out.append({**verdict("F02-a-fixture-finalizes-without-certifying", None, r),
                "measured": {"finalized": r.get("finalized"), "certified": r.get("certified"),
                             "certification_scope": r.get("certification_scope"),
                             "real_publication": r.get("real_publication")},
                "note": ("a disposable fixture may finalize in its own scope; certified must be "
                         "false at the top-level result, not only in nested metadata")})

    os.environ[fin.FIXTURE_AUTHORITY_ENV] = str(remote)
    os.environ[fin.FIXTURE_ROOT_ENV] = str(Path(remote).parent)
    authority = fin.resolve_publication_authority(origin=str(remote),
                                                  publication_target="refs/heads/evidence")
    out.append({"control": "F02-b-authority-under-a-fixture-grant-is-fixture",
                "measured": authority,
                "found_expected": authority.get("mode") == "fixture",
                "note": "a fixture grant never yields real authority"})

    # ================= F03: authenticated pinned inventory ==============================
    r = finalize(work, remote, run_dir, ident, inv, bnd, ic, ir)
    out.append({**verdict("F03-00-pinned-inventory-accepted", None, r),
                "measured": r.get("independent_inventory")})

    r = finalize(work, remote, run_dir, ident, inv, bnd, ic, ir,
                 pins={"expected_inventory_sha256": None})
    out.append(verdict("F03-a-inventory-unpinned", fin.R_INVENTORY_UNPINNED, r))

    r = finalize(work, remote, run_dir, ident, inv, bnd, ic, ir,
                 pins={"expected_inventory_sha256": "b" * 64})
    out.append(verdict("F03-b-inventory-digest-disagrees-with-fetched-bytes",
                       fin.R_INVENTORY_DIGEST, r))

    r = finalize(work, remote, run_dir, ident, inv, bnd, ic, ir,
                 pins={"expected_inventory_commit": "c" * 40})
    out.append({**verdict("F03-c-inventory-commit-does-not-exist", None, r),
                "found_expected": bool(r.get("reason_codes")),
                "note": "the pin must name bytes that exist at that commit"})

    def alias_row(doc):
        row = next(a for a in doc["artifacts"] if a["path"] == "screening.json")
        dup = dict(row)
        dup["repo_relative_path"] = f"{doc['evidence_root_repo_relative']}/elsewhere/screening.json"
        doc["artifacts"].append(dup)
        doc["artifact_count"] = len(doc["artifacts"])
        return doc

    remote2, work2, run_dir2, inv2, bnd2, ic2, ir2 = complete(
        "F03-d-basename-alias", inv_name="INVENTORY_d.json", mutate=alias_row)
    r = finalize(work2, remote2, run_dir2, ident, inv2, bnd2, ic2, ir2)
    out.append(verdict("F03-d-basename-alias-row-refused",
                       fin.R_INVENTORY_PATH_NOT_CANONICAL, r,
                       "a same-basename row from another directory is not this file"))

    def traversal(doc):
        for a in doc["artifacts"]:
            if a["path"] == "screening.json":
                a["repo_relative_path"] = f"{doc['evidence_root_repo_relative']}/../screening.json"
        return doc

    remote3, work3, run_dir3, inv3, bnd3, ic3, ir3 = complete(
        "F03-e-traversal", inv_name="INVENTORY_e.json", mutate=traversal)
    r = finalize(work3, remote3, run_dir3, ident, inv3, bnd3, ic3, ir3)
    out.append(verdict("F03-e-traversal-path-refused", fin.R_INVENTORY_PATH_NOT_CANONICAL, r))

    def no_size(doc):
        for a in doc["artifacts"]:
            if a["path"] == "screening.json":
                a.pop("byte_size", None)
        return doc

    remote4, work4, run_dir4, inv4, bnd4, ic4, ir4 = complete(
        "F03-f-no-size", inv_name="INVENTORY_f.json", mutate=no_size)
    r = finalize(work4, remote4, run_dir4, ident, inv4, bnd4, ic4, ir4)
    out.append(verdict("F03-f-row-without-finalised-size", fin.R_REMOTE_ARTIFACT_SIZE, r))

    def bool_size(doc):
        for a in doc["artifacts"]:
            if a["path"] == "screening.json":
                a["byte_size"] = True
        return doc

    remote5, work5, run_dir5, inv5, bnd5, ic5, ir5 = complete(
        "F03-g-bool-size", inv_name="INVENTORY_g.json", mutate=bool_size)
    r = finalize(work5, remote5, run_dir5, ident, inv5, bnd5, ic5, ir5)
    out.append(verdict("F03-g-boolean-size-is-not-a-measurement",
                       fin.R_REMOTE_ARTIFACT_SIZE, r,
                       "bool is an int subclass, so True looked like a measurement"))

    def bad_digest(doc):
        for a in doc["artifacts"]:
            if a["path"] == "collection.txt":
                a["sha256"] = "not-a-digest"
        return doc

    remote6, work6, run_dir6, inv6, bnd6, ic6, ir6 = complete(
        "F03-h-bad-digest", inv_name="INVENTORY_h.json", mutate=bad_digest)
    r = finalize(work6, remote6, run_dir6, ident, inv6, bnd6, ic6, ir6)
    out.append(verdict("F03-h-row-without-valid-digest",
                       fin.R_INVENTORY_ROW_UNMEASURED, r))

    def no_required(doc):
        doc.pop("required_artifact_names", None)
        return doc

    remote7, work7, run_dir7, inv7, bnd7, ic7, ir7 = complete(
        "F03-i-no-required", inv_name="INVENTORY_i.json", mutate=no_required)
    r = finalize(work7, remote7, run_dir7, ident, inv7, bnd7, ic7, ir7)
    out.append(verdict("F03-i-required-field-missing",
                       fin.R_INVENTORY_UNREQUIRED_FIELD, r))

    def other_run(doc):
        doc["run_id"] = "a7cp01-run.NOTTHISRUN"
        return doc

    remote8, work8, run_dir8, inv8, bnd8, ic8, ir8 = complete(
        "F03-j-other-run", inv_name="INVENTORY_j.json", mutate=other_run)
    r = finalize(work8, remote8, run_dir8, ident, inv8, bnd8, ic8, ir8)
    out.append(verdict("F03-j-inventory-describes-another-run",
                       fin.R_INVENTORY_UNREQUIRED_FIELD, r))

    # ================= F03: the exact required population ==============================
    remote9, work9, run_dir9, inv9, bnd9, ic9, ir9 = complete("F03-k-population")
    asg = json.loads((run_dir9 / "assignment.json").read_text())

    pop = dict(asg["assigned_population"])
    pop["control_ids"] = list(pop["control_ids"])[:-1]
    dropped = dict(asg, assigned_population=pop)
    r = finalize(work9, remote9, run_dir9, ident, inv9, bnd9, ic9, ir9,
                 pins={"assignment": dropped,
                       "assigned_control_ids": pop["control_ids"],
                       "assigned_selector_mapping": dict(pop["control_to_selector"])})
    out.append({**verdict("F03-k-population-missing-one-identifier",
                          fin.R_SELECTOR_POPULATION, r),
                "measured": {"assigned_count": len(pop["control_ids"])}})

    pop2 = dict(asg["assigned_population"])
    mapping = dict(pop2["control_to_selector"])
    k0 = sorted(mapping)[0]
    mapping[k0] = "not_the_selectors_it_was_assigned"
    pop2["control_to_selector"] = mapping
    swapped = dict(asg, assigned_population=pop2)
    r = finalize(work9, remote9, run_dir9, ident, inv9, bnd9, ic9, ir9,
                 pins={"assignment": swapped,
                       "assigned_control_ids": list(pop2["control_ids"]),
                       "assigned_selector_mapping": mapping})
    out.append({**verdict("F03-l-same-count-wrong-mapping", fin.R_SELECTOR_POPULATION, r),
                "measured": {"count_unchanged": len(mapping), "altered": k0},
                "note": "56 correct labels with one wrong mapping is a different population"})

    return out
