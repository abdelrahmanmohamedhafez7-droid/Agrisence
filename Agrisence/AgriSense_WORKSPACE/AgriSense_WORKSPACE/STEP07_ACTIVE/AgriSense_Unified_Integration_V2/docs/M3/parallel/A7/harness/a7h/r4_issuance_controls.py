"""A7 R4 owner-signed issuance controls I1-I20.

Each control isolates exactly one property of the issuance half and states the refusal it must
produce. The positive control (I1) is a *fixture* signature: an isolated RSA key generated in the
sandbox, destroyed with the run, and never the owner's key. It proves the verifier accepts a
genuinely signed record; it is not an authorization and dispatches nothing.

The gate-level controls drive ``r3_cli._authoritative_authorized`` through its real callsite with a
record that binds every authority, so a refusal is attributable to the property under test rather
than to an unbound field.

Run:  python3 -m a7h.r4_issuance_controls [output.json]
Exit: 0 only when every control records the refusal it names.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import pathlib
import subprocess
import sys
import tempfile
from typing import Any, Callable

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE.parent) not in sys.path:
    sys.path.insert(0, str(HERE.parent))

from a7h import r3_cli, r3_gate, r4_issuance  # noqa: E402

A7_ROOT = HERE.parent.parent
MANIFEST = (A7_ROOT / "development" / "r3_authoritative_runner_engineering"
            / "requirements_and_control_manifest" / "control_manifest.json")
SCHEMA = "a7-r4-issuance-controls/2"

#: The public-key identities the owner supplied. Recomputed here from the committed material.
EXPECTED_PEM_SHA256 = "f661a2db48374fdc263bebfffac06b1937983165a585a0474d5d1327a78c58df"
EXPECTED_DER_SHA256 = "aae67bd839ad07938bf87c39c0f7db545ace836b3a087c0df1d5d573f42710f4"


class Controls:
    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []

    def run(self, name: str, fn: Callable[[], Any], *, classification: str) -> None:
        try:
            observed = fn()
            self.rows.append({"control": name, "ok": True, "observed": observed,
                              "classification": classification})
        except AssertionError as exc:
            self.rows.append({"control": name, "ok": False,
                              "observed": {"assertion": str(exc)},
                              "classification": classification})
        except Exception as exc:  # recorded, never hidden
            self.rows.append({"control": name, "ok": False,
                              "observed": {"error": f"{type(exc).__name__}: {exc}"},
                              "classification": classification})

    def summary(self) -> dict[str, Any]:
        failed = [r["control"] for r in self.rows if not r["ok"]]
        return {"schema": SCHEMA, "controls": self.rows, "total": len(self.rows),
                "passed": len(self.rows) - len(failed), "failed": failed, "ok": not failed}


def _repo() -> pathlib.Path:
    return pathlib.Path(subprocess.run(["git", "-C", str(HERE), "rev-parse", "--show-toplevel"],
                                       capture_output=True, text=True, check=True).stdout.strip())


def _assignment(repo: pathlib.Path) -> r3_gate.Assignment:
    head = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"],
                          capture_output=True, text=True, check=True).stdout.strip()
    tree = subprocess.run(["git", "-C", str(repo), "rev-parse", f"{head}^{{tree}}"],
                          capture_output=True, text=True, check=True).stdout.strip()
    manifest_sha = hashlib.sha256(MANIFEST.read_bytes()).hexdigest()
    inv = r3_gate.candidate_bound_authority_inventory(repo, head, tree=tree)
    return r3_gate.Assignment(
        repository="abdelrahmanmohamedhafez7-droid/Agrisence",
        origin="https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence.git",
        branch="arena/2992a1da-agrisence",
        publication_target="refs/heads/arena/2992a1da-agrisence",
        candidate_head=head, candidate_tree=tree, candidate_parent="2" * 40,
        write_scope=r3_gate.A7_WRITE_ROOT, mode="authoritative",
        protected_refs=dict(r3_gate.FROZEN_PROTECTED_REFS),
        stray_ref=r3_gate.STRAY_REFERENCE, stray_ref_head=r3_gate.STRAY_CONTAINMENT_HEAD,
        run_id="a7cp01-run.r4-controls",
        population=tuple(r3_cli.selector_specification(
            "authoritative", manifest_path=MANIFEST)["selectors"]))


def _bound_record(a: r3_gate.Assignment, manifest_sha: str, inv_sha: str) -> dict:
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


def _gate(record: dict, a: r3_gate.Assignment, *, runtime: dict) -> tuple[bool, str, dict]:
    """Drive the real authorization callsite with a record signed by an isolated fixture key."""
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
        json.dump(record, fh)
        path = fh.name
    old = os.environ.get(r3_cli.AUTHORITATIVE_AUTHORIZATION_ENV)
    os.environ[r3_cli.AUTHORITATIVE_AUTHORIZATION_ENV] = path
    try:
        # The fixture both signs the record and supplies the pin the verifier reads, so the record
        # the gate reads and the key the verifier trusts are the same isolated key.
        with r4_issuance.fixture_signature(record, runtime=runtime) as fixture:
            pathlib.Path(path).write_text(json.dumps(fixture.record), encoding="utf-8")
            return r3_cli._authoritative_authorized(assignment=a, manifest_path=MANIFEST)
    finally:
        if old is None:
            os.environ.pop(r3_cli.AUTHORITATIVE_AUTHORIZATION_ENV, None)
        else:
            os.environ[r3_cli.AUTHORITATIVE_AUTHORIZATION_ENV] = old
        pathlib.Path(path).unlink(missing_ok=True)


def _direct(record: dict, *, runtime: dict) -> tuple[bool, str, dict]:
    return r4_issuance.verify_issuance(record, runtime=runtime)


def main() -> int:
    repo = _repo()
    a = _assignment(repo)
    manifest_sha = hashlib.sha256(MANIFEST.read_bytes()).hexdigest()
    inv = r3_gate.candidate_bound_authority_inventory(repo, a.candidate_head, tree=a.candidate_tree)
    inv_sha = inv["INVENTORY_SHA256"]
    base = _bound_record(a, manifest_sha, inv_sha)
    runtime = r4_issuance.runtime_identity()

    c = Controls()

    def _signed() -> dict:
        with r4_issuance.fixture_signature(copy.deepcopy(base), runtime=runtime) as fixture:
            return copy.deepcopy(fixture.record)

    # ---------------------------------------------------------------- I1 positive
    def i1() -> dict:
        with r4_issuance.fixture_signature(copy.deepcopy(base), runtime=runtime) as fixture:
            record = copy.deepcopy(fixture.record)
            ok, code, detail = r4_issuance.verify_issuance(record, runtime=runtime)
            assert ok and code == "ISSUANCE_VERIFIED", (code, detail)
            pinned = r4_issuance.pem_fingerprints(fixture.pem)
        assert pinned["der_sha256"] == record["issuance"]["key_fingerprint"], pinned
        return {"reason": code, "signer_id": detail["signer_id"],
                "key_fingerprint": detail["key_fingerprint"],
                "payload_digest": detail["payload_digest"],
                "runtime_sha256": detail["runtime_sha256"],
                "fixture_key": "generated in the sandbox and destroyed; not the owner key"}

    c.run("I1-FIXTURE_SIGNATURE_VERIFIES", i1, classification="ISSUANCE_VERIFIER_ISOLATION")

    # ---------------------------------------------------------------- I2 block absent
    def i2() -> dict:
        record = _signed()
        record.pop("issuance")
        ok, code, _ = _direct(record, runtime=runtime)
        assert not ok and code == r4_issuance.R_BLOCK_ABSENT, code
        return {"reason": code}

    c.run("I2-ISSUANCE_BLOCK_ABSENT", i2, classification="ISSUANCE_REFUSAL")

    # ---------------------------------------------------------------- I3 signature absent
    def i3() -> dict:
        record = _signed()
        record.pop("signature_b64")
        ok, code, _ = _direct(record, runtime=runtime)
        assert not ok and code == r4_issuance.R_SIGNATURE_ABSENT, code
        return {"reason": code}

    c.run("I3-SIGNATURE_ABSENT", i3, classification="ISSUANCE_REFUSAL")

    # ---------------------------------------------------------------- I4 malformed signature
    def i4() -> dict:
        record = _signed()
        record["signature_b64"] = "!!!! not base64 !!!!"
        ok, code, _ = _direct(record, runtime=runtime)
        assert not ok and code == r4_issuance.R_SIGNATURE_MALFORMED, code
        return {"reason": code}

    c.run("I4-SIGNATURE_MALFORMED", i4, classification="ISSUANCE_REFUSAL")

    # ---------------------------------------------------------------- I5 tampered signature
    def i5() -> dict:
        with r4_issuance.fixture_signature(copy.deepcopy(base), runtime=runtime) as fixture:
            record = copy.deepcopy(fixture.record)
            record["signature_b64"] = record["signature_b64"][:-4] + "AAAA"
            ok, code, _ = r4_issuance.verify_issuance(record, runtime=runtime)
        assert not ok and code == r4_issuance.R_SIGNATURE_INVALID, code
        return {"reason": code}

    c.run("I5-SIGNATURE_INVALID_TAMPERED", i5, classification="ISSUANCE_REFUSAL")

    # ---------------------------------------------------------------- I6 bound field changed
    def i6() -> dict:
        with r4_issuance.fixture_signature(copy.deepcopy(base), runtime=runtime) as fixture:
            record = copy.deepcopy(fixture.record)
            record["candidate_head"] = "f" * 40
            ok, code, _ = r4_issuance.verify_issuance(record, runtime=runtime)
        assert not ok and code == r4_issuance.R_SIGNATURE_INVALID, code
        return {"reason": code, "changed": "candidate_head"}

    c.run("I6-SIGNATURE_INVALID_BOUND_FIELD_CHANGED", i6, classification="ISSUANCE_REFUSAL")

    # ---------------------------------------------------------------- I7 signer key mismatch
    def i7() -> dict:
        with r4_issuance.fixture_signature(copy.deepcopy(base), runtime=runtime) as fixture:
            record = copy.deepcopy(fixture.record)
            record["issuance"]["key_fingerprint"] = "0" * 64
            ok, code, _ = r4_issuance.verify_issuance(record, runtime=runtime)
        assert not ok and code == r4_issuance.R_SIGNER_KEY_MISMATCH, code
        return {"reason": code, "changed": "issuance.key_fingerprint"}

    c.run("I7-SIGNER_KEY_MISMATCH_RECORD", i7, classification="ISSUANCE_REFUSAL")

    # ---------------------------------------------------------------- I8 pin signer mismatch
    def i8() -> dict:
        with r4_issuance.fixture_signature(copy.deepcopy(base), runtime=runtime) as fixture:
            record = copy.deepcopy(fixture.record)
            saved = r4_issuance.read_pin
            r4_issuance.read_pin = lambda pin_path=None: (
                {**fixture.pin(), "signer_id": "someone-else"}, None)
            try:
                ok, code, _ = r4_issuance.verify_issuance(record, runtime=runtime)
            finally:
                r4_issuance.read_pin = saved
        assert not ok and code == r4_issuance.R_SIGNER_KEY_MISMATCH, code
        return {"reason": code, "changed": "pin.signer_id"}

    c.run("I8-SIGNER_KEY_MISMATCH_PIN", i8, classification="ISSUANCE_REFUSAL")

    # ---------------------------------------------------------------- I9 key pin mismatch
    def i9() -> dict:
        with r4_issuance.fixture_signature(copy.deepcopy(base), runtime=runtime) as fixture:
            record = copy.deepcopy(fixture.record)
            saved = r4_issuance.read_pin
            r4_issuance.read_pin = lambda pin_path=None: (
                {**fixture.pin(), "key_fingerprint": "0" * 64}, None)
            try:
                ok, code, _ = r4_issuance.verify_issuance(record, runtime=runtime)
            finally:
                r4_issuance.read_pin = saved
        assert not ok and code == r4_issuance.R_KEY_PIN_MISMATCH, code
        return {"reason": code, "changed": "pin.key_fingerprint"}

    c.run("I9-KEY_PIN_MISMATCH", i9, classification="ISSUANCE_REFUSAL")

    # ---------------------------------------------------------------- I10 different key
    def i10() -> dict:
        with r4_issuance.fixture_signature(copy.deepcopy(base), runtime=runtime) as fixture:
            record = copy.deepcopy(fixture.record)
            record["issuance"]["signer_id"] = "someone-else"
            ok, code, _ = r4_issuance.verify_issuance(record, runtime=runtime)
        assert not ok and code == r4_issuance.R_SIGNER_KEY_MISMATCH, code
        return {"reason": code, "changed": "issuance.signer_id"}

    c.run("I10-SIGNER_KEY_MISMATCH_SIGNER_ID", i10, classification="ISSUANCE_REFUSAL")

    # ---------------------------------------------------------------- I11 runtime unpinned
    def i11() -> dict:
        record = _signed()
        ok, code, detail = r4_issuance.verify_issuance(
            record, runtime={"schema": r4_issuance.RUNTIME_SCHEMA})
        assert not ok and code == r4_issuance.R_RUNTIME_UNPINNED, code
        assert detail["observed"]["problems"], detail
        return {"reason": code, "problems": detail["observed"]["problems"]}

    c.run("I11-RUNTIME_UNPINNED", i11, classification="ISSUANCE_REFUSAL")

    # ---------------------------------------------------------------- I12 schema only
    def i12() -> dict:
        record = copy.deepcopy(base)
        record["SCHEMA_ONLY"] = True
        ok, code, _ = _gate(record, a, runtime=runtime)
        assert not ok and code == "RECORD_IS_SCHEMA_ONLY", code
        return {"reason": code}

    c.run("I12-RECORD_IS_SCHEMA_ONLY", i12, classification="CONNECTED_GATE_CALLSITE")

    # ---------------------------------------------------------------- I13 self-declared
    def i13() -> dict:
        record = copy.deepcopy(base)
        record["NOT_AN_AUTHORIZATION"] = True
        ok, code, _ = _gate(record, a, runtime=runtime)
        assert not ok and code == "RECORD_SELF_DECLARES_NOT_AN_AUTHORIZATION", code
        return {"reason": code}

    c.run("I13-RECORD_SELF_DECLARES_NOT_AN_AUTHORIZATION", i13,
          classification="CONNECTED_GATE_CALLSITE")

    # ---------------------------------------------------------------- I14 central claim
    def i14() -> dict:
        with r4_issuance.fixture_signature(
                copy.deepcopy(base), runtime=runtime, central_issuance=True) as fixture:
            record = copy.deepcopy(fixture.record)
            ok, code, _ = r4_issuance.verify_issuance(record, runtime=runtime)
        assert not ok and code == r4_issuance.R_CENTRAL_CLAIM, code
        return {"reason": code, "label": "CENTRAL_ENGINEERING_R4_AUTHORIZATION"}

    c.run("I14-CENTRAL_ISSUANCE_CLAIMED_NOT_ESTABLISHED", i14,
          classification="ISSUANCE_REFUSAL")

    # ---------------------------------------------------------------- I15-17 binding
    def _binding(field: str, value: Any) -> dict:
        record = copy.deepcopy(base)
        record[field] = value
        ok, code, detail = _gate(record, a, runtime=runtime)
        assert not ok and code == "AUTHORIZATION_RECORD_DOES_NOT_BIND_CANDIDATE", (field, code)
        assert detail.get("bindings_checked") == 13, detail.get("bindings_checked")
        return {"reason": code, "field": field, "bindings_checked": detail["bindings_checked"]}

    c.run("I15-RECORD_DOES_NOT_BIND_CANDIDATE_HEAD",
          lambda: _binding("candidate_head", "9" * 40),
          classification="CONNECTED_GATE_CALLSITE")
    c.run("I16-RECORD_DOES_NOT_BIND_RUN_ID",
          lambda: _binding("run_id", "a7cp01-run.someone-else"),
          classification="CONNECTED_GATE_CALLSITE")
    c.run("I17-RECORD_DOES_NOT_BIND_POPULATION",
          lambda: _binding("population", ["tests/test_99_unlisted.py::test_unauthorized"]),
          classification="CONNECTED_GATE_CALLSITE")

    # ---------------------------------------------------------------- I18 committed pin
    def i18() -> dict:
        pin, why = r4_issuance.load_pin()
        assert pin is not None, why
        pem, why = r4_issuance.production_pinned_key()
        assert pem is not None, why
        fingerprints = r4_issuance.pem_fingerprints(pem)
        assert fingerprints == {"pem_sha256": EXPECTED_PEM_SHA256,
                                "der_sha256": EXPECTED_DER_SHA256}, fingerprints
        assert pin["key_fingerprint"] == EXPECTED_DER_SHA256, pin
        assert pin["algorithm"] == r4_issuance.ALGORITHM, pin
        return {"pem_sha256": fingerprints["pem_sha256"],
                "der_sha256": fingerprints["der_sha256"],
                "pin_schema": pin["schema"], "signer_id": pin["signer_id"],
                "pin_matches_recomputed_material": True}

    c.run("I18-COMMITTED_PIN_VALIDATES", i18, classification="KEY_MATERIAL_IDENTITY")

    # ---------------------------------------------------------------- I19 production verifier
    def i19() -> dict:
        """A fixture signature is not the owner's: the production verifier must refuse it."""
        record = _signed()
        ok, code, detail = r4_issuance.verify_issuance(record, runtime=runtime)
        assert not ok and code == r4_issuance.R_SIGNER_KEY_MISMATCH, (code, detail)
        return {"reason": code, "record_key": record["issuance"]["key_fingerprint"],
                "pinned_key": EXPECTED_DER_SHA256}

    c.run("I19-PRODUCTION_VERIFIER_REJECTS_NON_OWNER_SIGNATURE", i19,
          classification="KEY_PIN_INDEPENDENCE")

    # ---------------------------------------------------------------- I20 tampered pin file
    def i20() -> dict:
        pin, why = r4_issuance.load_pin()
        assert pin is not None, why
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
            json.dump({**pin, "pem_sha256": "0" * 64}, fh)
            path = fh.name
        try:
            pem, why = r4_issuance.production_pinned_key(pin_path=pathlib.Path(path))
        finally:
            pathlib.Path(path).unlink(missing_ok=True)
        assert pem is None and "pem_sha256" in str(why), (pem, why)
        return {"reason": "KEY_PIN_MISMATCH:pem_sha256", "detail": why}

    c.run("I20-TAMPERED_PIN_REFUSED", i20, classification="KEY_PIN_INDEPENDENCE")

    summary = c.summary()
    text = json.dumps(summary, indent=2) + "\n"
    if len(sys.argv) > 1:
        pathlib.Path(sys.argv[1]).write_text(text, encoding="utf-8")
    sys.stdout.write(text)
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
