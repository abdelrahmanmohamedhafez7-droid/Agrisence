"""A7 Gate 1: every declared contract must be satisfiable and must refuse a false PASS.

A semantic contract is only worth what it rejects. A contract no honest record could satisfy would
fail every real run; a contract that an unrelated PASS-shaped record satisfies is decoration. This
module proves both directions for every contract the generator declares, by driving the *real*
verifier - not a copy of its rules - so a rule added without being wired up is caught here.

It is deliberately **not** a ``tests/test_*.py`` module. The control manifest is derived from source
scans of that directory, so placing these controls there would have added 86 controls to a fleet whose
size Gate 1 has to preserve at 165, and would have raised an aggregate count instead of completing a
named deliverable. It follows the same shape as the other standalone control suites
(``r3_r3_d_controls``, ``r3_r4_s05_controls``): it emits its own record and reports its own result.

Classification: DETERMINISTIC_FIXTURE_PATH. Records are built in this process from the contracts
themselves; no broker, namespace or run is executed, and nothing here is connected-transport evidence.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Callable

if __package__ in (None, ""):  # allow `python3 path/to/r3_g1_contract_controls.py`
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from a7h import r3_control_manifest as man  # noqa: E402
from a7h import r3_verify as verify  # noqa: E402

CONTRACTS = man.CONTRACTS


def _put(obs: dict, path: str, val: Any) -> None:
    parts = path.split(".")
    cur = obs
    for part in parts[:-1]:
        nxt = cur.get(part)
        if not isinstance(nxt, dict):
            nxt = {}
            cur[part] = nxt
        cur = nxt
    cur[parts[-1]] = val


def _fill(obs: dict, path: str, val: Any) -> None:
    """Record a value only where the record is still silent on that path."""
    if verify._lookup(obs, path) in (None, "", [], {}):
        _put(obs, path, val)


def _rows_for(rule: dict) -> list[dict]:
    row_field = rule.get("row_field")
    want = rule.get("want")
    where_field = rule.get("where_row_field")
    where_value = rule.get("where_value")
    row = {"vector_id": "fixture_row", row_field: want}
    if where_field:
        row[where_field] = where_value
        # a second row the filter excludes, carrying the opposite value: the rule must not pass by
        # examining only the rows that please it.
        return [row, {"vector_id": "fixture_excluded", where_field: f"not_{where_value}",
                      row_field: (not want) if isinstance(want, bool) else None}]
    return [row]


def satisfying_record(cid: str) -> dict:
    """A record that meets the contract, built from the contract's own declaration."""
    sem = CONTRACTS[cid]["semantics"]
    obs: dict = {}
    for rule in sem.get("semantic_rules") or []:
        kind = rule.get("rule")
        field = rule.get("field") or ""
        if kind == "observed_false":
            _fill(obs, field, False)
        elif kind == "observed_true":
            _fill(obs, field, True)
        elif kind == "observed_present":
            _fill(obs, field, "present")
        elif kind == "non_admission":
            _fill(obs, field, False)
        elif kind in ("empty_collection", "collection_empty"):
            _fill(obs, field, [])
        elif kind == "nonempty_collection":
            _fill(obs, field, ["fixture_item"])
        elif kind == "nonempty_record":
            _fill(obs, field, {"fixture": "present"})
        elif kind == "collection_contains":
            current = verify._lookup(obs, field)
            items = list(current) if isinstance(current, list) else []
            if rule.get("item") not in items:
                items.append(rule.get("item"))
            _put(obs, field, items)
        elif kind == "collection_is_sorted":
            _fill(obs, field, [1, 2, 3])
        elif kind == "collection_is_strict_subset":
            _fill(obs, field, ["a", "b"])
            _fill(obs, rule.get("of_field", ""), ["a", "b", "c"])
        elif kind == "fields_equal":
            left = verify._lookup(obs, rule.get("left_field", ""))
            if left in (None, "", [], {}):
                left = ["fixture_node"]
                _put(obs, rule.get("left_field", ""), left)
            _put(obs, rule.get("right_field", ""), list(left) if isinstance(left, list) else left)
        elif kind == "fields_differ":
            _fill(obs, rule.get("left_field", ""), "left")
            _put(obs, rule.get("right_field", ""), "right")
        elif kind in ("every_row_field_is", "declared_totals_match_rows"):
            _put(obs, field or rule.get("rows_field", "rows"), _rows_for(rule))
        elif kind == "declared_sum_matches_total":
            parts = list(rule.get("parts") or [])
            for index, part in enumerate(parts):
                _put(obs, part, index + 1)
            _put(obs, rule.get("total_field", ""), sum(range(1, len(parts) + 1)))
        elif kind == "exit_is_nonzero":
            _fill(obs, field, 1)
        elif kind == "text_names_field":
            current = verify._lookup(obs, field)
            text = current if isinstance(current, str) else ""
            if rule.get("names", "") not in text:
                _put(obs, field, f"{text} {rule.get('names')}".strip())
        elif kind == "text_does_not_name_field":
            _fill(obs, field, "a_different_field")
        elif kind == "text_starts_with":
            _fill(obs, field, f"{rule.get('prefix')}:FIXTURE_STAGE")
        elif kind == "json_field_is":
            existing = verify._lookup(obs, field)
            prefix, merged = "", {}
            if isinstance(existing, str):
                if "{" not in existing:
                    prefix = existing.strip()
                else:
                    prefix = existing[:existing.index("{")].strip()
                    try:
                        merged = json.loads(existing[existing.index("{"):existing.rindex("}") + 1])
                    except ValueError:
                        merged = {}
            elif isinstance(existing, dict):
                merged = dict(existing)
            merged[rule.get("json_field")] = rule.get("want")
            merged.setdefault("mode", "authoritative")
            _put(obs, field, (prefix + " " + json.dumps(merged)).strip())
        elif kind == "rejection_requires_stage":
            _fill(obs, field, False)
            _fill(obs, rule.get("stage_field", "stage"),
                  (rule.get("allowed_stages") or ["stage"])[0])
        elif kind == "admitted_requires_stage":
            _fill(obs, rule.get("admission_field", "admitted"), True)
            _fill(obs, rule.get("stage_field", "stage"), rule.get("required_stage"))
        elif kind == "absence_requires_positive_control":
            _fill(obs, field, True)
            _fill(obs, rule.get("positive_control_field", ""), True)
        elif kind == "reconciliation_names_both_sides":
            _fill(obs, field, 51)
            _fill(obs, rule.get("right_field", ""), 20)
        elif kind == "failure_is_the_expected_refusal":
            _fill(obs, field, rule.get("expect_type"))
        elif kind == "puback_is_authorization_denial":
            _fill(obs, field, [135])
        # ---- rules added in the finite semantic closeout -------------------------------
        elif kind == "exit_is_strictly_nonzero_integer":
            _fill(obs, field, 1)
        elif kind == "observed_minimum":
            _fill(obs, field, rule.get("minimum") or 1)
        elif kind == "expiry_qualification_preserved":
            # A record that preserves the qualification: the expiring class was delivered live, the
            # disposition names the overwrite confounder, and it does NOT claim causal isolation.
            _put(obs, rule.get("early_delivery_field", "early_delivery"),
                 {"stage": "trusted_context.transport_policy_retain", "admitted": False})
            _put(obs, rule.get("disposition_field", "disposition"), {
                "expiring_class_delivered_live": True,
                "causal_isolation_achieved": False,
                # M04. The two qualification flags are separate observations on the record now, not
                # only a label inside the rule, so the builder declares them too. A builder that
                # emitted a record the contract would reject is a broken fixture, not a defect in
                # the contract.
                "SAME_TOPIC_OVERWRITE_CONFOUNDING": True,
                "CAUSAL_BROKER_EXPIRY_NOT_ESTABLISHED_BY_THIS_EXPERIMENT": True,
                "classification": rule.get("unestablished"),
                "reason": ("only the latest retained envelope per rewritten topic is stored, so a "
                           "later publish supersedes the expiring one"),
                "source_basis": {"consequence": "the retained value stored is the latest publish"},
            })
        elif kind == "case_substitution_detected":
            # A genuine substitution: equal cardinality, differing identities, correct accepted and
            # substituted refused for the substituted-case reason.
            _put(obs, rule.get("left_field", "good_nodes"), ["tests/x.py::t[A-1]", "tests/x.py::t[B-2]"])
            _put(obs, rule.get("right_field", "swapped_nodes"), ["tests/x.py::t[A-1]", "tests/x.py::t[C-3]"])
            _put(obs, rule.get("accepted_verdict_field", "good"), {"ok": True, "violations": []})
            # M05-B. The refusal must name exactly the identities that differ. The builder emitted a
            # single subjectless violation, which the corrected reconciliation correctly rejects as
            # "the refusal does not name exactly the missing case identities".
            _put(obs, rule.get("refused_verdict_field", "swapped"),
                 {"ok": False, "violations": [
                     {"code": rule.get("refused_reason"),
                      "subject": "tests/x.py::t[B-2]"},
                     {"code": "UNEXPECTED_TEST_NODE", "subject": "tests/x.py::t[C-3]"}]})
    for key in sem.get("required_present") or []:
        _fill(obs, key, "present")
    for key in sem.get("required_absent") or []:
        _put(obs, key, None)
    for key, want in (sem.get("required_observations") or {}).items():
        _put(obs, key, want)
    for key, minimum in (sem.get("required_minimum") or {}).items():
        current = verify._lookup(obs, key)
        if not isinstance(current, (int, float)) or current < minimum:
            _put(obs, key, minimum)
    for rule in sem.get("semantic_rules") or []:
        if rule.get("rule") == "row_count_equals_field":
            declared = verify._lookup(obs, rule.get("count_field", ""))
            count = declared if isinstance(declared, int) and declared > 0 else 1
            _put(obs, rule.get("rows_field", "rows"),
                 [{"vector_id": f"fixture_row_{i}"} for i in range(count)])
    return obs


def violations_for(cid: str, observed: dict) -> list[str]:
    """Run the real verifier's per-control semantic check on one record."""
    spec = {"control_id": cid, "pytest_node_id": "tests/fixture.py::fixture", "mandatory": True,
            "semantics": CONTRACTS[cid]["semantics"], "required_evidence_artifacts": []}
    verdict = verify.Verdict()
    verify._verify_one(spec, {"control_id": cid, "status": "PASS", "observed": observed},
                       run_dir=Path("/nonexistent-fixture"), verdict=verdict)
    return [v.code for v in verdict.violations]


def _drop_stated_field(base: dict, key: str) -> dict:
    record = json.loads(json.dumps(base))
    parts = key.split(".")
    cur = record
    for part in parts[:-1]:
        cur = cur.get(part) if isinstance(cur, dict) else None
    if isinstance(cur, dict):
        cur.pop(parts[-1], None)
    return record


def controls() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for cid in sorted(CONTRACTS):
        base = satisfying_record(cid)
        codes = violations_for(cid, base)
        rows.append({
            "CONTROL_ID": f"G1-CONTRACT-SATISFIABLE::{cid}",
            "PASSED": codes == [],
            "CLASSIFICATION": "DETERMINISTIC_FIXTURE_PATH",
            "OBSERVATIONS": {"contract": cid, "violation_codes": codes,
                             "expected": "an honest record is accepted"},
            "DETAIL": "a contract no honest record could satisfy would fail every real run",
        })

        sem = CONTRACTS[cid]["semantics"]
        hostile: list[tuple[str, dict]] = [
            ("no_observations", {}),
            ("unrelated_pass_shaped_record",
             {"status": "PASS", "passed": True, "result": "PASS", "note": "all good"}),
        ]
        for key in list(sem.get("required_observations") or {})[:4]:
            hostile.append((f"missing:{key}", _drop_stated_field(base, key)))
        refused, accepted = [], []
        for label, record in hostile:
            (refused if violations_for(cid, record) else accepted).append(label)
        rows.append({
            "CONTROL_ID": f"G1-CONTRACT-REFUSES-FALSE-PASS::{cid}",
            "PASSED": bool(refused) and not accepted,
            "CLASSIFICATION": "DETERMINISTIC_FIXTURE_PATH",
            "OBSERVATIONS": {"contract": cid, "refused": refused, "accepted": accepted,
                             "refused_count": len(refused)},
            "DETAIL": "a contract a PASS-shaped record satisfies is decoration, not a contract",
        })
    return rows


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    rows = controls()
    passed = sum(1 for r in rows if r["PASSED"])
    payload = {"suite": "r3_g1_contract_controls", "control_count": len(rows), "passed": passed,
               "contracts_checked": len(CONTRACTS), "controls": rows}
    if argv:
        Path(argv[0]).write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n",
                                 encoding="utf-8")
    else:
        print(json.dumps({k: payload[k] for k in ("suite", "control_count", "passed",
                                                  "contracts_checked")}, indent=2))
    return 0 if passed == len(rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
