"""A7-R5 B4: the independent expected inventory of a published evidence boundary.

The inventory Phase B compares a package against must be fixed and published *before* the comparison
runs, from objects that are not the local package, and its population must be derived by the same
rule the finalizer applies - not by a count, and not by a list maintained by hand. The A7-R4 Phase B
draft inventory omitted ``controls.json`` because its required set and the finalizer's were two
different lists; this module removes the second list.

What it does, in order:

1. fetches the pinned boundary commit from the named authority into a private bare store (nothing is
   read from the local checkout or from any evidence directory on disk);
2. lists every regular blob under the subject's evidence root in the boundary tree and measures each
   one (size and SHA-256 of the fetched blob bytes);
3. reads the boundary's own ``assignment.json`` and ``MANIFEST.sha256`` and the control manifest
   *at the boundary*, and derives the required population with
   ``r3_finalize.required_artifact_names`` - the finalizer's derivation - including the assigned
   selected-control artifacts and ``controls.json``;
4. refuses to write anything unless the three populations are identical: the boundary's blob
   names, the manifest's rows plus the required names, and the required names themselves as a
   subset of the rows. A difference is the finding, printed as such, with exit 1;
5. writes the inventory to the subject's assigned inventory path (``r3_finalize.assigned_inventory_rel``)
   or to ``--output``, exclusively (never over an existing file).

The inventory never names a digest of the result it will later be compared with, and it is never
derived from the package on disk: ``derived_from_the_package_being_judged`` is False by construction.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from a7h import r3_evidence, r3_finalize

SCHEMA = "a7-independent-expected-inventory/1"
_HEX40 = re.compile(r"^[0-9a-f]{40}$")


class InventoryRefused(Exception):
    def __init__(self, code: str, **detail: Any):
        super().__init__(code)
        self.code = code
        self.detail = detail


def _git(store: Path, *args: str, binary: bool = False) -> bytes | str:
    proc = subprocess.run(["git", "-C", str(store), *args], capture_output=True,
                          timeout=600, check=False)
    if proc.returncode:
        raise InventoryRefused("GIT_COMMAND_FAILED", args=list(args),
                               stderr=proc.stderr.decode("utf-8", "replace")[-400:])
    return proc.stdout if binary else proc.stdout.decode("utf-8")


def fetch_boundary(authority: str, commit: str, workdir: Path) -> Path:
    """Fetch exactly the boundary commit from ``authority`` into a fresh private bare store."""
    if not _HEX40.fullmatch(commit):
        raise InventoryRefused("BOUNDARY_COMMIT_NOT_CANONICAL", commit=commit)
    store = workdir / "boundary.git"
    subprocess.run(["git", "init", "--bare", "-q", str(store)], check=True, capture_output=True)
    proc = subprocess.run(["git", "-C", str(store), "fetch", "-q", "--no-tags", authority, commit],
                          capture_output=True, text=True, timeout=900, check=False)
    if proc.returncode:
        raise InventoryRefused("BOUNDARY_FETCH_FAILED", authority=authority, commit=commit,
                               stderr=proc.stderr[-400:])
    shown = str(_git(store, "show", "-s", "--format=%H%n%T%n%P", commit)).splitlines()
    if len(shown) != 3 or shown[0] != commit or len(shown[2].split()) != 1:
        raise InventoryRefused("BOUNDARY_COMMIT_NOT_SINGLE_PARENT", shown=shown)
    return store


def boundary_blobs(store: Path, commit: str, evidence_rel: str) -> dict[str, bytes]:
    """Every regular blob directly under ``evidence_rel`` at ``commit``: name -> bytes."""
    listing = _git(store, "ls-tree", "-r", "-z", commit, "--", evidence_rel + "/", binary=True)
    assert isinstance(listing, bytes)
    prefix = evidence_rel + "/"
    names: dict[str, str] = {}
    for item in listing.split(b"\0"):
        if not item:
            continue
        metadata, path_bytes = item.split(b"\t", 1)
        mode, kind, oid = metadata.split(b" ")
        full = path_bytes.decode("utf-8")
        if mode != b"100644" or kind != b"blob" or not full.startswith(prefix):
            raise InventoryRefused("NONREGULAR_BOUNDARY_ENTRY", entry=full, mode=mode.decode())
        rel = full[len(prefix):]
        if not r3_finalize._canonical_rel(rel):
            raise InventoryRefused("NONCANONICAL_BOUNDARY_ENTRY", entry=full)
        names[rel] = oid.decode()
    if not names:
        raise InventoryRefused("BOUNDARY_HAS_NO_EVIDENCE_AT_SUBJECT", evidence_rel=evidence_rel)
    blobs: dict[str, bytes] = {}
    for rel, oid in names.items():
        data = _git(store, "cat-file", "blob", oid, binary=True)
        assert isinstance(data, bytes)
        blobs[rel] = data
    return blobs


def build_inventory(*, authority: str, boundary_commit: str, boundary_tree: str,
                    run_id: str, execution_candidate: str, mode: str,
                    evidence_rel: str | None = None,
                    control_manifest_rel: str | None = None) -> dict[str, Any]:
    """Derive and cross-check the inventory; raise ``InventoryRefused`` on any disagreement."""
    if not r3_finalize.canonical_run_id(run_id):
        raise InventoryRefused("RUN_ID_NOT_CANONICAL", run_id=run_id)
    historical = run_id == r3_finalize.HISTORICAL_RUN
    if evidence_rel is None:
        evidence_rel = (r3_finalize.HISTORICAL_RUN_REL if historical
                        else f"{r3_finalize.AUTHORITATIVE_EVIDENCE_REL}/{run_id}")
    if control_manifest_rel is None:
        control_manifest_rel = (r3_finalize._A7_REPO_REL + "development/"
                                "r3_authoritative_runner_engineering/requirements_and_control_manifest/"
                                "control_manifest.json")
    with tempfile.TemporaryDirectory(prefix="a7r5-inventory-") as tmp:
        work = Path(tmp)
        store = fetch_boundary(authority, boundary_commit, work)
        tree = str(_git(store, "rev-parse", f"{boundary_commit}^{{tree}}")).strip()
        if tree != boundary_tree:
            raise InventoryRefused("BOUNDARY_TREE_MISMATCH", fetched=tree, pinned=boundary_tree)
        blobs = boundary_blobs(store, boundary_commit, evidence_rel)
        # --- the boundary's own records, read from the fetched objects --------------------------
        if "assignment.json" not in blobs or r3_evidence.MANIFEST_SELF_NAME not in blobs:
            raise InventoryRefused("BOUNDARY_LACKS_ASSIGNMENT_OR_MANIFEST",
                                   present=sorted(blobs)[:40])
        assignment = json.loads(blobs["assignment.json"].decode("utf-8"))
        if assignment.get("run_id") != run_id or assignment.get("candidate_head") != execution_candidate:
            raise InventoryRefused("BOUNDARY_ASSIGNMENT_IS_NOT_THIS_SUBJECT",
                                   assignment_run_id=assignment.get("run_id"),
                                   assignment_candidate=assignment.get("candidate_head"))
        if assignment.get("mode") != mode:
            raise InventoryRefused("BOUNDARY_ASSIGNMENT_MODE_MISMATCH",
                                   assignment_mode=assignment.get("mode"), requested=mode)
        control_ids = list((assignment.get("assigned_population") or {}).get("control_ids") or [])
        if not control_ids:
            raise InventoryRefused("BOUNDARY_ASSIGNMENT_HAS_NO_POPULATION")
        manifest_blob = _git(store, "cat-file", "blob", f"{boundary_commit}:{control_manifest_rel}",
                             binary=True)
        assert isinstance(manifest_blob, bytes)
        consumed = (assignment.get("assigned_population") or {}).get("consumed_manifest_sha256")
        if hashlib.sha256(manifest_blob).hexdigest() != consumed:
            raise InventoryRefused("CONTROL_MANIFEST_AT_BOUNDARY_IS_NOT_THE_CONSUMED_ONE",
                                   at_boundary=hashlib.sha256(manifest_blob).hexdigest(),
                                   consumed=consumed)
        manifest_file = work / "control_manifest.json"
        manifest_file.write_bytes(manifest_blob)
        # --- the three populations -------------------------------------------------------------
        entries, parsed = r3_evidence.parse_manifest(
            blobs[r3_evidence.MANIFEST_SELF_NAME].decode("utf-8"))
        if not parsed.ok:
            raise InventoryRefused("BOUNDARY_MANIFEST_MALFORMED", reason_codes=parsed.as_dict()["reason_codes"])
        manifest_names = {e["path"] for e in entries}
        required = r3_finalize.required_artifact_names(
            mode, strict=True, supervised_packaging=not historical,
            manifest_path=manifest_file, assigned_control_ids=control_ids)
        required_set = set(required)
        boundary_names = set(blobs)
        expected_names = manifest_names | required_set
        problems: dict[str, list[str]] = {}
        if boundary_names != expected_names:
            problems["boundary_vs_manifest_union_required"] = sorted(
                boundary_names ^ expected_names)
        if not required_set.issubset(boundary_names):
            problems["required_absent_from_boundary"] = sorted(required_set - boundary_names)
        if not (required_set - {r3_evidence.MANIFEST_SELF_NAME}).issubset(manifest_names):
            problems["required_absent_from_manifest"] = sorted(
                required_set - {r3_evidence.MANIFEST_SELF_NAME} - manifest_names)
        for e in entries:
            data = blobs.get(e["path"])
            if data is None or hashlib.sha256(data).hexdigest() != e["sha256"] or len(data) != e["bytes"]:
                problems.setdefault("manifest_rows_not_matching_boundary_blobs", []).append(e["path"])
        if problems:
            raise InventoryRefused("POPULATIONS_DISAGREE", **problems,
                                   boundary_count=len(boundary_names),
                                   manifest_count=len(manifest_names), required_count=len(required))
        rows = []
        for rel in sorted(blobs):
            data = blobs[rel]
            rows.append({
                "path": rel,
                "repo_relative_path": f"{evidence_rel}/{rel}",
                "byte_size": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
                "required": rel in required_set,
                "self_referential": rel == r3_evidence.MANIFEST_SELF_NAME,
            })
        digest_of_rows = hashlib.sha256(
            json.dumps(rows, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
        return {
            "schema": SCHEMA,
            "inventory_class": "INDEPENDENT_EXPECTED",
            "run_id": run_id,
            "mode": mode,
            "execution_candidate": execution_candidate,
            "evidence_boundary": {"commit": boundary_commit, "tree": boundary_tree},
            "evidence_root_repo_relative": evidence_rel,
            "artifact_count": len(rows),
            "artifacts": rows,
            "required_artifact_names": list(required),
            "required_count": len(required),
            "inventory_digest_of_artifacts": digest_of_rows,
            "derived_from_fetched_remote": True,
            "fetched_from": authority,
            "derived_from_the_package_being_judged": False,
            "population_rule": (
                "r3_finalize.required_artifact_names(mode, strict=True, supervised_packaging="
                f"{not historical}, assigned selected-control artifacts) - the finalizer's own "
                "derivation - which must equal the boundary's blob names and the manifest's rows "
                "unioned with the required names; a disagreement refuses the inventory"),
            "scope_note": ("fixed and published BEFORE any authenticated comparison ran; measured "
                           "from blobs fetched from the named authority at the pinned boundary, never "
                           "from a local package"),
            "generated_by": "a7h.r5_inventory",
        }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="a7h.r5_inventory")
    ap.add_argument("--authority", required=True, help="the origin URL the boundary is fetched from")
    ap.add_argument("--boundary", required=True, help="<commit>:<tree> of the published boundary")
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--candidate", required=True)
    ap.add_argument("--mode", required=True)
    ap.add_argument("--repo", help="checkout in which to publish at the assigned inventory path")
    ap.add_argument("--output", help="explicit output path (otherwise <repo>/<assigned inventory path>)")
    a = ap.parse_args(argv)
    try:
        commit, _, tree = a.boundary.partition(":")
        inventory = build_inventory(authority=a.authority, boundary_commit=commit, boundary_tree=tree,
                                    run_id=a.run_id, execution_candidate=a.candidate, mode=a.mode)
        if a.output:
            out = Path(a.output)
        elif a.repo:
            rel = r3_finalize.assigned_inventory_rel(inventory["evidence_root_repo_relative"])
            if rel is None:
                raise InventoryRefused("SUBJECT_HAS_NO_ASSIGNED_INVENTORY_PATH")
            out = Path(a.repo) / rel
        else:
            raise InventoryRefused("NO_OUTPUT_ASSIGNED")
        out.parent.mkdir(parents=True, exist_ok=True)
        payload = (json.dumps(inventory, indent=2, sort_keys=True) + "\n").encode("utf-8")
        fd = os.open(str(out), os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
        print(json.dumps({"ok": True, "output": str(out),
                          "sha256": hashlib.sha256(payload).hexdigest(),
                          "artifact_count": inventory["artifact_count"],
                          "required_count": inventory["required_count"]}, indent=2))
        return 0
    except InventoryRefused as exc:
        print(json.dumps({"ok": False, "reason": exc.code, **exc.detail}, indent=2, default=str))
        return 1
    except FileExistsError as exc:
        print(json.dumps({"ok": False, "reason": "OUTPUT_ALREADY_EXISTS", "path": exc.filename}))
        return 1


if __name__ == "__main__":
    sys.exit(main())
