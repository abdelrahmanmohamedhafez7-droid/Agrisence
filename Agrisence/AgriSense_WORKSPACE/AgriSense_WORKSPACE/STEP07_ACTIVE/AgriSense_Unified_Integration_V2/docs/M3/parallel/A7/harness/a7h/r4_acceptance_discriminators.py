"""A7 R4 targeted acceptance discriminators: ordered population binding and strict record / pin
validation (controls P-01..P-16 and S-01..S-15).

These controls exist because the independent review of the consolidated candidate found two
source defects that the I1-I20 issuance controls did not discriminate:

* the authorization predicate compared ``sorted(population)`` with ``sorted(permitted)``, so a
  reordered assignment or a reordered, *correctly signed* record was AUTHORIZED although the
  population digest binds the order;
* the record was parsed with ``json.loads`` (duplicate keys resolved silently), the key pin was
  compared with ``recorded is not None and recorded != observed`` (an absent pin field constrained
  nothing), and ``None`` passed several signer / fingerprint comparisons.

Every population control drives the **real** gate callsite (``r3_cli._authoritative_authorized``)
with a record signed by an isolated fixture key over exactly the mutated content, so a refusal is
attributable to the population binding and never to a signature that no longer matches. The
reordered assignment and the reordered record are tested independently.

Run:  python3 -m a7h.r4_acceptance_discriminators [output.json]
Exit: 0 only when every control records the outcome it names.
"""
from __future__ import annotations

import copy
import dataclasses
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
from a7h import r4_issuance_controls as ic  # noqa: E402

SCHEMA = "a7-r4-acceptance-discriminators/1"
BINDING_REFUSAL = "AUTHORIZATION_RECORD_DOES_NOT_BIND_CANDIDATE"
UNLISTED = "tests/test_99_unlisted.py::test_unauthorized"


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
                              "observed": {"assertion": str(exc)[:600]},
                              "classification": classification})
        except Exception as exc:  # recorded, never hidden
            self.rows.append({"control": name, "ok": False,
                              "observed": {"error": f"{type(exc).__name__}: {exc}"[:600]},
                              "classification": classification})

    def summary(self, extra: dict[str, Any]) -> dict[str, Any]:
        failed = [r["control"] for r in self.rows if not r["ok"]]
        return {"schema": SCHEMA, **extra, "controls": self.rows, "total": len(self.rows),
                "passed": len(self.rows) - len(failed), "failed": failed, "ok": not failed}


def _gate_raw_text(text: str, a: r3_gate.Assignment) -> tuple[bool, str, dict]:
    """Drive the real callsite with exact record bytes (for parse-level controls)."""
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as fh:
        fh.write(text)
        path = fh.name
    old = os.environ.get(r3_cli.AUTHORITATIVE_AUTHORIZATION_ENV)
    os.environ[r3_cli.AUTHORITATIVE_AUTHORIZATION_ENV] = path
    try:
        return r3_cli._authoritative_authorized(assignment=a, manifest_path=ic.MANIFEST)
    finally:
        if old is None:
            os.environ.pop(r3_cli.AUTHORITATIVE_AUTHORIZATION_ENV, None)
        else:
            os.environ[r3_cli.AUTHORITATIVE_AUTHORIZATION_ENV] = old
        pathlib.Path(path).unlink(missing_ok=True)


def main() -> int:
    repo = ic._repo()
    a = ic._assignment(repo)
    manifest_sha = hashlib.sha256(ic.MANIFEST.read_bytes()).hexdigest()
    inv = r3_gate.candidate_bound_authority_inventory(repo, a.candidate_head, tree=a.candidate_tree)
    inv_sha = inv["INVENTORY_SHA256"]
    base = ic._bound_record(a, manifest_sha, inv_sha)
    runtime = r4_issuance.runtime_identity()
    permitted = list(a.population)
    c = Controls()

    def refused_for_population(ok: bool, code: str, detail: dict, *, needle: str, label: str) -> dict:
        assert ok is False, (ok, code)
        assert code == BINDING_REFUSAL, f"refused for {code}, not for the population binding"
        problems = detail.get("problems") or []
        hits = [p for p in problems if needle in p and label in p]
        assert hits, {"needle": needle, "label": label, "problems": problems}
        assert detail.get("bindings_checked") == 13, detail.get("bindings_checked")
        return {"reason": code, "named_problem": hits[0], "problem_count": len(problems),
                "bindings_checked": detail["bindings_checked"]}

    # ------------------------------------------------------------------ population: positive
    def p01() -> dict:
        ok, code, detail = ic._gate(copy.deepcopy(base), a, runtime=runtime)
        assert ok is True and code == "AUTHORIZED", (code, detail.get("problems"))
        pop = detail["bindings"]["population"]
        assert pop["comparison"].startswith("ordered equality"), pop["comparison"]
        assert pop["expected"] == permitted and pop["recorded"] == permitted, "not ordered lists"
        return {"reason": code, "selector_count": len(permitted),
                "population_sha256": r3_cli.population_digest(permitted),
                "comparison": pop["comparison"], "signed_by": "isolated fixture key"}

    c.run("P-01-EXACT_ORDERED_SIGNED_RECORD_AUTHORIZED", p01,
          classification="ORDERED_POPULATION_POSITIVE")

    # ------------------------------------------------------------------ population: record order
    def record_mut(mutate: Callable[[list], list]) -> tuple[bool, str, dict]:
        record = copy.deepcopy(base)
        record["population"] = mutate(list(record["population"]))
        return ic._gate(record, a, runtime=runtime)

    def assignment_mut(mutate: Callable[[list], list]) -> tuple[bool, str, dict]:
        mutated = dataclasses.replace(a, population=tuple(mutate(list(a.population))))
        return ic._gate(copy.deepcopy(base), mutated, runtime=runtime)

    def swap01(pop: list) -> list:
        pop[0], pop[1] = pop[1], pop[0]
        return pop

    def dup_last(pop: list) -> list:
        pop[-1] = pop[0]
        return pop

    def subst(pop: list) -> list:
        pop[len(pop) // 2] = UNLISTED
        return pop

    RECORD = "the authorization record's population"
    ASSIGN = "the assignment's population"

    c.run("P-02-RECORD_REVERSED_SIGNED_REFUSED_FOR_ORDER",
          lambda: refused_for_population(*record_mut(lambda p: list(reversed(p))),
                                         needle="different order", label=RECORD),
          classification="ORDERED_POPULATION_RECORD")
    c.run("P-03-RECORD_ADJACENT_SWAP_SIGNED_REFUSED_FOR_ORDER",
          lambda: refused_for_population(*record_mut(swap01), needle="different order",
                                         label=RECORD),
          classification="ORDERED_POPULATION_RECORD")
    c.run("P-04-RECORD_DUPLICATE_SELECTOR_REFUSED",
          lambda: refused_for_population(*record_mut(dup_last), needle="duplicate", label=RECORD),
          classification="ORDERED_POPULATION_RECORD")
    c.run("P-05-RECORD_MISSING_SELECTOR_REFUSED",
          lambda: refused_for_population(*record_mut(lambda p: p[:-1]), needle="omits",
                                         label=RECORD),
          classification="ORDERED_POPULATION_RECORD")
    c.run("P-06-RECORD_EXTRA_SELECTOR_REFUSED",
          lambda: refused_for_population(*record_mut(lambda p: p + [UNLISTED]), needle="adds",
                                         label=RECORD),
          classification="ORDERED_POPULATION_RECORD")
    c.run("P-07-RECORD_SUBSTITUTED_SELECTOR_REFUSED",
          lambda: refused_for_population(*record_mut(subst), needle="substitutes", label=RECORD),
          classification="ORDERED_POPULATION_RECORD")

    # ------------------------------------------------------------------ population: assignment order
    c.run("P-08-ASSIGNMENT_REVERSED_RECORD_EXACT_SIGNED_REFUSED_FOR_ORDER",
          lambda: refused_for_population(*assignment_mut(lambda p: list(reversed(p))),
                                         needle="different order", label=ASSIGN),
          classification="ORDERED_POPULATION_ASSIGNMENT")
    c.run("P-09-ASSIGNMENT_ADJACENT_SWAP_SIGNED_REFUSED_FOR_ORDER",
          lambda: refused_for_population(*assignment_mut(swap01), needle="different order",
                                         label=ASSIGN),
          classification="ORDERED_POPULATION_ASSIGNMENT")
    c.run("P-10-ASSIGNMENT_DUPLICATE_SELECTOR_REFUSED",
          lambda: refused_for_population(*assignment_mut(dup_last), needle="duplicate",
                                         label=ASSIGN),
          classification="ORDERED_POPULATION_ASSIGNMENT")
    c.run("P-11-ASSIGNMENT_MISSING_SELECTOR_REFUSED",
          lambda: refused_for_population(*assignment_mut(lambda p: p[:-1]), needle="omits",
                                         label=ASSIGN),
          classification="ORDERED_POPULATION_ASSIGNMENT")
    c.run("P-12-ASSIGNMENT_SUBSTITUTED_SELECTOR_REFUSED",
          lambda: refused_for_population(*assignment_mut(subst), needle="substitutes",
                                         label=ASSIGN),
          classification="ORDERED_POPULATION_ASSIGNMENT")

    # ------------------------------------------------------------------ population: digest
    def p13() -> dict:
        """A record whose digest is internally consistent with its own reordered list is still
        refused: the digest must equal the authority's canonical digest, not the record's own."""
        record = copy.deepcopy(base)
        record["population"] = list(reversed(record["population"]))
        record["population_sha256"] = r3_cli.population_digest(record["population"])
        ok, code, detail = ic._gate(record, a, runtime=runtime)
        out = refused_for_population(ok, code, detail, needle="different order", label=RECORD)
        digest_problems = [p for p in detail["problems"] if "population digest" in p
                           or "(population_sha256)" in p]
        assert digest_problems, detail["problems"]
        out["digest_problems"] = digest_problems
        return out

    c.run("P-13-SELF_CONSISTENT_REORDERED_DIGEST_REFUSED", p13,
          classification="ORDERED_POPULATION_DIGEST")

    def p14() -> dict:
        record = copy.deepcopy(base)
        record["population"] = ",".join(record["population"])  # not a list
        ok, code, detail = ic._gate(record, a, runtime=runtime)
        assert ok is False and code == BINDING_REFUSAL, code
        hits = [p for p in detail["problems"] if "not an ordered list" in p]
        assert hits, detail["problems"]
        return {"reason": code, "named_problem": hits[0]}

    c.run("P-14-RECORD_POPULATION_NOT_A_LIST_REFUSED", p14,
          classification="ORDERED_POPULATION_RECORD")

    def p15() -> dict:
        spec = r3_cli.selector_specification("authoritative", manifest_path=ic.MANIFEST)
        selectors = list(spec["selectors"])
        manifest = json.loads(ic.MANIFEST.read_text(encoding="utf-8"))
        manifest_nodes = [c["pytest_node_id"] for c in manifest["controls"]]
        assert len(selectors) == 165, len(selectors)
        assert len(set(selectors)) == 165, "duplicate selectors in the specification"
        assert selectors == permitted, "assignment population is not the specification order"
        modules = sorted({s.split("::", 1)[0] for s in selectors})
        assert len(modules) == 21, modules
        return {"selector_count": len(selectors), "module_count": len(modules),
                "order_equals_manifest_control_order": selectors == manifest_nodes,
                "population_sha256": r3_cli.population_digest(selectors),
                "manifest_sha256": manifest_sha}

    c.run("P-15-165_ORDERED_SELECTORS_21_MODULES_PRESERVED", p15,
          classification="POPULATION_IDENTITY")

    def p16() -> dict:
        """Sorted-equal but order-different populations hash differently: the digest binds order."""
        reordered = list(reversed(permitted))
        assert sorted(reordered) == sorted(permitted)
        d1 = r3_cli.population_digest(permitted)
        d2 = r3_cli.population_digest(reordered)
        assert d1 != d2
        return {"authority_digest": d1, "reordered_digest": d2}

    c.run("P-16-POPULATION_DIGEST_IS_ORDER_SENSITIVE", p16, classification="POPULATION_IDENTITY")

    # ------------------------------------------------------------------ strict record parsing
    def signed_text() -> str:
        with r4_issuance.fixture_signature(copy.deepcopy(base), runtime=runtime) as fixture:
            return json.dumps(fixture.record)

    def s01() -> dict:
        text = signed_text()
        assert text.startswith("{")
        dup = '{"run_id": "a7cp01-run.other", ' + text[1:]  # duplicate top-level key
        ok, code, detail = _gate_raw_text(dup, a)
        assert ok is False and code == "AUTHORIZATION_RECORD_MALFORMED", code
        assert "DUPLICATE_KEY:run_id" in detail.get("error", ""), detail
        return {"reason": code, "error": detail["error"]}

    c.run("S-01-DUPLICATE_TOP_LEVEL_KEY_REFUSED", s01, classification="STRICT_RECORD_PARSE")

    def s02() -> dict:
        text = signed_text()
        marker = '"issuance": {'
        assert marker in text
        dup = text.replace(marker, marker + '"signer_id": "someone-else", ', 1)
        ok, code, detail = _gate_raw_text(dup, a)
        assert ok is False and code == "AUTHORIZATION_RECORD_MALFORMED", code
        assert "DUPLICATE_KEY:signer_id" in detail.get("error", ""), detail
        return {"reason": code, "error": detail["error"]}

    c.run("S-02-DUPLICATE_NESTED_ISSUANCE_KEY_REFUSED", s02, classification="STRICT_RECORD_PARSE")

    def s03() -> dict:
        ok, code, detail = _gate_raw_text("[" + signed_text() + "]", a)
        assert ok is False and code == "AUTHORIZATION_RECORD_MALFORMED", code
        assert "TOP_LEVEL_NOT_OBJECT" in detail.get("error", ""), detail
        return {"reason": code, "error": detail["error"]}

    c.run("S-03-TOP_LEVEL_ARRAY_REFUSED", s03, classification="STRICT_RECORD_PARSE")

    def s04() -> dict:
        ok, code, detail = r4_issuance.verify_issuance(["not", "an", "object"], runtime=runtime)  # type: ignore[arg-type]
        assert ok is False and code == r4_issuance.R_RECORD_MALFORMED, code
        return {"reason": code, "detail": detail}

    c.run("S-04-VERIFIER_REFUSES_NON_OBJECT_RECORD", s04, classification="STRICT_RECORD_PARSE")

    # ------------------------------------------------------------------ issuance metadata types
    def resigned(mutate: Callable[[dict], None]) -> tuple[bool, str, dict]:
        """Mutate the issuance block and re-sign with the fixture key so the signature is valid over
        the mutated content: the refusal must come from the type check, not from the signature."""
        with r4_issuance.fixture_signature(copy.deepcopy(base), runtime=runtime) as fixture:
            record = copy.deepcopy(fixture.record)
            mutate(record)
            record["signature_b64"] = fixture.sign(record)
            return r4_issuance.verify_issuance(record, runtime=runtime)

    def expect_malformed(result: tuple[bool, str, dict], field: str) -> dict:
        ok, code, detail = result
        assert ok is False and code == r4_issuance.R_ISSUANCE_MALFORMED, (code, detail)
        assert detail.get("field") == field, detail
        return {"reason": code, "field": field, "problem": detail.get("problem")}

    c.run("S-05-ISSUANCE_KEY_FINGERPRINT_ABSENT_REFUSED",
          lambda: expect_malformed(resigned(lambda r: r["issuance"].pop("key_fingerprint")),
                                   "key_fingerprint"),
          classification="ISSUANCE_METADATA_TYPES")
    c.run("S-06-ISSUANCE_KEY_FINGERPRINT_NULL_REFUSED",
          lambda: expect_malformed(resigned(lambda r: r["issuance"].__setitem__(
              "key_fingerprint", None)), "key_fingerprint"),
          classification="ISSUANCE_METADATA_TYPES")
    c.run("S-07-ISSUANCE_CENTRAL_ISSUANCE_STRING_REFUSED",
          lambda: expect_malformed(resigned(lambda r: r["issuance"].__setitem__(
              "central_issuance", "false")), "central_issuance"),
          classification="ISSUANCE_METADATA_TYPES")
    c.run("S-08-ISSUANCE_POST_REVIEW_INT_REFUSED",
          lambda: expect_malformed(resigned(lambda r: r["issuance"].__setitem__(
              "central_post_review_pending", 1)), "central_post_review_pending"),
          classification="ISSUANCE_METADATA_TYPES")
    c.run("S-09-ISSUANCE_ISSUED_UTC_NULL_REFUSED",
          lambda: expect_malformed(resigned(lambda r: r["issuance"].__setitem__(
              "issued_utc", None)), "issued_utc"),
          classification="ISSUANCE_METADATA_TYPES")
    c.run("S-10-ISSUANCE_DELEGATED_BY_ABSENT_REFUSED",
          lambda: expect_malformed(resigned(lambda r: r["issuance"].pop("delegated_by")),
                                   "delegated_by"),
          classification="ISSUANCE_METADATA_TYPES")

    # ------------------------------------------------------------------ key pin completeness
    def with_pin(drop: tuple[str, ...]) -> tuple[bool, str, dict]:
        with r4_issuance.fixture_signature(copy.deepcopy(base), runtime=runtime) as fixture:
            record = copy.deepcopy(fixture.record)
            saved = r4_issuance.read_pin
            r4_issuance.read_pin = lambda pin_path=None: (
                {k: v for k, v in fixture.pin().items() if k not in drop}, None)
            try:
                return r4_issuance.verify_issuance(record, runtime=runtime)
            finally:
                r4_issuance.read_pin = saved

    def expect_incomplete(result: tuple[bool, str, dict], field: str) -> dict:
        ok, code, detail = result
        assert ok is False and code == r4_issuance.R_KEY_PIN_INCOMPLETE, (code, detail)
        assert detail.get("field") == field, detail
        return {"reason": code, "field": field}

    c.run("S-11-PIN_WITHOUT_KEY_FINGERPRINT_REFUSED",
          lambda: expect_incomplete(with_pin(("key_fingerprint",)), "key_fingerprint"),
          classification="KEY_PIN_COMPLETENESS")
    c.run("S-12-PIN_WITHOUT_SIGNER_ID_REFUSED",
          lambda: expect_incomplete(with_pin(("signer_id",)), "signer_id"),
          classification="KEY_PIN_COMPLETENESS")
    c.run("S-13-PIN_WITHOUT_ALGORITHM_REFUSED",
          lambda: expect_incomplete(with_pin(("algorithm",)), "algorithm"),
          classification="KEY_PIN_COMPLETENESS")

    def s14() -> dict:
        """The committed production pin, with one required field removed, is refused by the
        production reader (not merely by the fixture seam)."""
        pin, why = r4_issuance.load_pin()
        assert pin is not None, why
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
            json.dump({k: v for k, v in pin.items() if k != "der_sha256"}, fh)
            path = fh.name
        try:
            pem, why = r4_issuance.production_pinned_key(pin_path=pathlib.Path(path))
        finally:
            pathlib.Path(path).unlink(missing_ok=True)
        assert pem is None and str(why).startswith(r4_issuance.R_KEY_PIN_INCOMPLETE), (pem, why)
        complete, why2 = r4_issuance.production_pinned_key()
        assert complete is not None, why2
        return {"incomplete_pin_refusal": why, "committed_pin_complete": True,
                "committed_pin_fields": sorted(r4_issuance.REQUIRED_PIN_FIELDS)}

    c.run("S-14-COMMITTED_PIN_MINUS_FIELD_REFUSED_BY_PRODUCTION_READER", s14,
          classification="KEY_PIN_COMPLETENESS")

    # ------------------------------------------------------------------ verifier executable
    def s15() -> dict:
        with r4_issuance.fixture_signature(copy.deepcopy(base), runtime=runtime) as fixture:
            record = copy.deepcopy(fixture.record)
            other = "/usr/bin/openssl"
            measured = runtime["openssl"]["path"]
            assert os.path.realpath(other) != os.path.realpath(measured), "no distinct executable"
            ok, code, detail = r4_issuance.verify_issuance(record, runtime=runtime, openssl=other)
            assert ok is False and code == r4_issuance.R_VERIFIER_UNMEASURED, (code, detail)
            # A runtime whose measured digest no longer matches the bytes at the path is refused.
            swapped = copy.deepcopy(runtime)
            swapped["openssl"]["path"] = other
            ok2, code2, detail2 = r4_issuance.verify_issuance(record, runtime=swapped)
            assert ok2 is False and code2 == r4_issuance.R_VERIFIER_UNMEASURED, (code2, detail2)
            ok3, code3, detail3 = r4_issuance.verify_issuance(record, runtime=runtime)
            assert ok3 is True and detail3["openssl"] == measured, (code3, detail3)
        return {"requested_other_executable": code, "substituted_bytes_at_path": code2,
                "positive_openssl_used": detail3["openssl"], "measured_path": measured,
                "measured_sha256": runtime["openssl"]["sha256"]}

    c.run("S-15-SAME_MEASURED_OPENSSL_EXECUTABLE_ENFORCED", s15,
          classification="VERIFIER_EXECUTABLE_IDENTITY")

    head = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"],
                          capture_output=True, text=True).stdout.strip()
    summary = c.summary({"candidate_head": head, "candidate_tree": a.candidate_tree,
                         "manifest_sha256": manifest_sha, "inventory_sha256": inv_sha,
                         "selector_count": len(permitted),
                         "population_sha256": r3_cli.population_digest(permitted),
                         "runtime_openssl": runtime["openssl"]})
    text = json.dumps(summary, indent=2) + "\n"
    if len(sys.argv) > 1:
        pathlib.Path(sys.argv[1]).write_text(text, encoding="utf-8")
    sys.stdout.write(text)
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
