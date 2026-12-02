#!/usr/bin/env python3
"""A4-03 F01 reference conformance driver (lane-local; read-only validator reuse).

Reuses the EXISTING accepted validator `iot/f01_contracts.py` (loaded read-only
by file path; it imports only stdlib + `rfc8785`) against:

  Part 1 — every repository vector in contracts/f01/vectors/v1 and /v2,
           validated with each vector's own selected_version and the trusted
           expected deployment Deployment('simulation','lab-sim'), compared
           against the vector's recorded expected_outcome.
  Part 2 — Python-side JCS digest re-verification for accepted vectors:
           sha256(rfc8785.dumps(content)) vs the vector sha256, plus an exact
           string comparison against canonical_content_utf8 (representation
           differences are recorded, not hidden).
  Part 3 — A4-added synthetic negative probes (clearly labeled; NOT repository
           vectors) exercising: duplicate keys, unsafe integer, NaN constant,
           naive timestamp, cross-version selection (no silent
           upgrade/downgrade), deployment identity mismatch, oversized raw
           document (>65,536 bytes), invalid UTF-8 bytes.

No second canonicalization authority is created: JCS comes from the installed
`rfc8785` package (same library the backend validator uses) and the Node
verifier run is recorded separately in evidence/a4-03/node-vector-verification.txt.

Run with the lane-isolated venv interpreter:
  /tmp/a4-venv/bin/python run_f01_reference_checks.py <backend_root> <a4_dir>
Exit: 0 = all expectations matched, 1 = at least one mismatch (recorded, never hidden).
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

RESULTS: dict = {"manifest": {}, "part1_vectors": [], "part2_digest": [], "part3_probes": []}


def load_validator(backend_root: Path):
    path = backend_root / "iot" / "f01_contracts.py"
    spec = importlib.util.spec_from_file_location("a4_f01_contracts_readonly", path)
    mod = importlib.util.module_from_spec(spec)
    # dataclasses introspects sys.modules[cls.__module__]; register BEFORE exec.
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def main(argv):
    no_evidence = "--no-evidence" in argv[1:]
    pos = [a for a in argv[1:] if not a.startswith("--")]
    if len(pos) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    backend = Path(pos[0]).resolve()
    a4 = Path(pos[1]).resolve()
    try:
        import rfc8785  # noqa: F401
    except ImportError as exc:
        RESULTS["manifest"]["rfc8785_status"] = f"UNAVAILABLE: {exc}"
        print("BLOCKED: rfc8785 unavailable in this interpreter; record as unexecuted checks", file=sys.stderr)
        _write(a4)
        return 1
    m = load_validator(backend)
    Deployment = m.Deployment
    ContractRejected = m.ContractRejected
    validate_message = m.validate_message
    DEP = Deployment("simulation", "lab-sim")

    RESULTS["manifest"] = {
        "artifact": "f01-reference-check-results.json",
        "lane": "A4",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "validator_reused_read_only": "iot/f01_contracts.py (baseline d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d)",
        "validator_sha256": hashlib.sha256((backend / "iot" / "f01_contracts.py").read_bytes()).hexdigest(),
        "rfc8785_version": getattr(sys.modules.get("rfc8785"), "__version__", "unknown"),
        "python": sys.version.split()[0],
        "note": ("OFFLINE structural conformance only. NOT a live protocol, NOT transport authorization, "
                 "NOT C/C++/ESP32 target-language evidence (Gate C NOT_VERIFIED)."),
    }

    # ---------------- Part 1: repository vectors ----------------
    p1_pass = p1_fail = 0
    for vdir in ("v1", "v2"):
        data = json.loads((backend / "contracts" / "f01" / "vectors" / vdir / "vectors.json").read_text())
        for vec in data["vectors"]:
            vid = f"{vdir}:{vec['id']}"
            rec = {"vector_id": vid, "selected_version": vec["selected_version"],
                   "expected_outcome": vec["expected_outcome"],
                   "rejection_category": vec.get("rejection_category")}
            try:
                validate_message(vec["wire_json"], expected_deployment=DEP,
                                 expected_protocol_version=vec["selected_version"])
                actual = "accept"
                rec["rejection_reason"] = None
            except ContractRejected as exc:
                actual = "reject"
                rec["rejection_reason"] = str(exc)
            except Exception as exc:  # unexpected exception type — record honestly
                actual = f"UNEXPECTED_ERROR:{type(exc).__name__}"
                rec["rejection_reason"] = str(exc)
            rec["actual_outcome"] = actual
            rec["pass"] = (actual == vec["expected_outcome"])
            p1_pass += rec["pass"]
            p1_fail += not rec["pass"]
            RESULTS["part1_vectors"].append(rec)

    # ---------------- Part 2: Python JCS digest re-verification ----------------
    p2_match = p2_mismatch = p2_repr_diff = 0
    for vdir in ("v1", "v2"):
        data = json.loads((backend / "contracts" / "f01" / "vectors" / vdir / "vectors.json").read_text())
        for vec in data["vectors"]:
            if vec["expected_outcome"] != "accept" or vec.get("canonical_content_utf8") is None:
                continue
            content = json.loads(vec["wire_json"])["content"]
            canon_bytes = rfc8785.dumps(content)
            digest = hashlib.sha256(canon_bytes).hexdigest()
            digest_ok = digest == vec["sha256"]
            canon_str = canon_bytes.decode("utf-8")
            repr_ok = canon_str == vec["canonical_content_utf8"]
            p2_match += digest_ok
            p2_mismatch += not digest_ok
            p2_repr_diff += (not repr_ok)
            RESULTS["part2_digest"].append({
                "vector_id": f"{vdir}:{vec['id']}",
                "sha256_match": digest_ok,
                "canonical_string_exact_match": repr_ok,
                "computed_sha256": digest,
                "vector_sha256": vec["sha256"],
            })

    # ---------------- Part 3: A4-added synthetic negative probes ----------------
    v2data = json.loads((backend / "contracts" / "f01" / "vectors" / "v2" / "vectors.json").read_text())
    base_telemetry = next(v for v in v2data["vectors"] if v["id"] == "telemetry")
    base_raw = base_telemetry["wire_json"]

    def probe(pid, description, raw, expected_version="f01-msg/3.0", expected_deployment=DEP, expect="reject"):
        try:
            validate_message(raw, expected_deployment=expected_deployment,
                             expected_protocol_version=expected_version)
            actual = "accept"
            reason = None
        except ContractRejected as exc:
            actual = "reject"
            reason = str(exc)
        except Exception as exc:
            actual = f"UNEXPECTED_ERROR:{type(exc).__name__}"
            reason = str(exc)
        RESULTS["part3_probes"].append({
            "probe_id": pid, "added_by": "A4 (synthetic; NOT a repository vector)",
            "description": description, "expected": expect, "actual": actual,
            "rejection_reason": reason, "pass": actual == expect,
        })

    # 3.1 duplicate JSON object key (raw text manipulation; parser must reject)
    dup = base_raw.replace('"sequence":7', '"sequence":7,"sequence":7', 1)
    probe("a4-probe-duplicate-key", "duplicate 'sequence' key injected into raw wire JSON", dup)
    # 3.2 unsafe integer (2^53+1)
    unsafe = base_raw.replace('"sequence":7', '"sequence":9007199254740993', 1)
    probe("a4-probe-unsafe-integer", "sequence set to 2^53+1 (outside safe integer range)", unsafe)
    # 3.3 non-finite constant NaN
    nan = base_raw.replace('"value":25', '"value":NaN', 1)
    probe("a4-probe-nonfinite-nan", "telemetry value replaced with NaN constant", nan)
    # 3.4 naive timestamp (no explicit offset)
    naive = base_raw.replace('"sent_at":"2026-01-02T10:00:00Z"', '"sent_at":"2026-01-02T10:00:00"', 1)
    probe("a4-probe-naive-timestamp", "sent_at without explicit UTC offset", naive)
    # 3.5 cross-version selection: v3 payload against default (v1) expectation
    probe("a4-probe-v3-payload-selected-v1", "f01-msg/3.0 payload validated with expected v1 (no silent upgrade/downgrade)",
          base_raw, expected_version=m.PROTOCOL_VERSION)
    # 3.5b v1 payload against explicit v3 expectation
    v1data = json.loads((backend / "contracts" / "f01" / "vectors" / "v1" / "vectors.json").read_text())
    v1_telemetry = next((v for v in v1data["vectors"]
                         if v["selected_version"] == "f01-msg/1.0" and v["expected_outcome"] == "accept"), None)
    if v1_telemetry is not None:
        probe("a4-probe-v1-payload-selected-v3", "f01-msg/1.0 payload validated with expected v3 (explicit selection only)",
              v1_telemetry["wire_json"], expected_version=m.PROTOCOL_VERSION_V3)
    # 3.6 deployment identity mismatch
    probe("a4-probe-deployment-mismatch", "accepted telemetry validated against a different expected deployment",
          base_raw, expected_deployment=Deployment("simulation", "other-lab"))
    # 3.7 oversized raw document (> 65,536 bytes); the bound fires in parse_strict_json
    # before any structure validation, so padding need not re-sign the digest.
    oversized = base_raw[:-1] + ',"pad":"' + "x" * 70000 + '"}'
    probe("a4-probe-oversized-document", "raw document padded beyond MAX_DOCUMENT_BYTES=65536", oversized)
    # 3.8 invalid UTF-8 bytes
    try:
        validate_message(b'\xff\xfe' + base_raw.encode("utf-8"), expected_deployment=DEP,
                         expected_protocol_version="f01-msg/3.0")
        actual, reason = "accept", None
    except ContractRejected as exc:
        actual, reason = "reject", str(exc)
    except Exception as exc:
        actual, reason = f"UNEXPECTED_ERROR:{type(exc).__name__}", str(exc)
    RESULTS["part3_probes"].append({
        "probe_id": "a4-probe-invalid-utf8", "added_by": "A4 (synthetic; NOT a repository vector)",
        "description": "raw bytes begin with invalid UTF-8 sequence 0xff 0xfe",
        "expected": "reject", "actual": actual, "rejection_reason": reason, "pass": actual == "reject",
    })

    # ---------------- summary ----------------
    total_fail = p1_fail + sum(1 for x in RESULTS["part2_digest"] if not x["sha256_match"]) \
        + sum(1 for x in RESULTS["part3_probes"] if not x["pass"])
    RESULTS["manifest"]["summary"] = {
        "part1_vectors_total": len(RESULTS["part1_vectors"]),
        "part1_pass": p1_pass, "part1_fail": p1_fail,
        "part2_digest_comparisons": len(RESULTS["part2_digest"]),
        "part2_sha256_match": p2_match, "part2_sha256_mismatch": p2_mismatch,
        "part2_canonical_string_representation_diffs": p2_repr_diff,
        "part3_probes_total": len(RESULTS["part3_probes"]),
        "part3_pass": sum(1 for x in RESULTS["part3_probes"] if x["pass"]),
        "total_failures": total_fail,
    }
    if not no_evidence:
        _write(a4)
    print(json.dumps(RESULTS["manifest"]["summary"], indent=2))
    return 1 if total_fail else 0


def _write(a4: Path):
    ev = a4 / "evidence" / "a4-03"
    ev.mkdir(parents=True, exist_ok=True)
    (ev / "f01-reference-check-results.json").write_text(json.dumps(RESULTS, indent=2) + "\n")
    lines = ["# A4-03 F01 reference check run — " + datetime.now(timezone.utc).isoformat(timespec="seconds")]
    s = RESULTS["manifest"].get("summary")
    if s:
        lines.append(json.dumps(s, indent=2))
    for rec in RESULTS["part1_vectors"]:
        if not rec["pass"]:
            lines.append(f"MISMATCH {rec['vector_id']}: expected {rec['expected_outcome']} actual {rec['actual_outcome']} reason={rec.get('rejection_reason')}")
    for rec in RESULTS["part3_probes"]:
        if not rec["pass"]:
            lines.append(f"PROBE_FAIL {rec['probe_id']}: expected {rec['expected']} actual {rec['actual']} reason={rec.get('rejection_reason')}")
    for rec in RESULTS["part2_digest"]:
        if not rec["sha256_match"]:
            lines.append(f"DIGEST_MISMATCH {rec['vector_id']}")
        if not rec["canonical_string_exact_match"]:
            lines.append(f"REPR_DIFF {rec['vector_id']}: sha256 matches but canonical string representation differs (recorded, not hidden)")
    (ev / "f01-reference-check-run.txt").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    sys.exit(main(sys.argv))
