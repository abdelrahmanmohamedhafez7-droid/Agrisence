#!/usr/bin/env python3
"""A5-CP01-R1-E1 control evaluator (harness component, lane-external).

Signature oracle = EXACT TOKEN EQUALITY. Substring matching is prohibited: the
module signature TOOLING_IDENTITY_MISMATCH_RFC8785 is a strict substring of the
distribution signature TOOLING_IDENTITY_MISMATCH_RFC8785_DIST, so a substring
oracle would report E1-NC02's own accepted signature as a forbidden one.

Dispatch evidence is derived from the execve tracer log, matching WHOLE argv
tokens (never substrings), so an identity-probe argv element such as `-c` or a
substring like `rfc8785` in a package path can never be mistaken for an F01
dispatch.

Usage: e1_evaluate.py CONFIG RUN_DIR OUT_JSON
Exit: 0 = every control as expected, 1 = deviation.
"""
import json
import os
import re
import sys

# The runner's literal success line is "# PREFLIGHT OWNERSHIP PASS: <detail>"
# (spaces). The checkpoint denotes this same fact as PREFLIGHT_OWNERSHIP=PASS.
# Both literal forms are accepted, each by an ANCHORED match, and the verbatim
# line is always recorded so the notation difference stays visible.
POS_LITERAL = re.compile(r"^# PREFLIGHT OWNERSHIP PASS: ", re.M)
POS_NORMALIZED = re.compile(r"\bPREFLIGHT_OWNERSHIP=PASS\b")
FAIL_LITERAL = re.compile(r"^# PREFLIGHT OWNERSHIP FAIL: ", re.M)

TOKEN_SPLIT = re.compile(r"\s+")
TRIM = " \t\r\n#:;,.()[]{}<>\"'"


def tokens(text):
    """Whole-token set: whitespace-delimited, punctuation-trimmed. Exact membership only."""
    out = set()
    for raw in TOKEN_SPLIT.split(text):
        t = raw.strip(TRIM)
        if t:
            out.add(t)
    return out


def classify_exec(line, f01_markers, venv_bin_dirs):
    """Classify one tracer record by EXACT equality of argv basenames.

    Exactness is preserved at the filename level: a token matches a dispatch
    marker only if os.path.basename(token) == marker. Substring tests are used
    only for DIRECTORY containment (is this interpreter inside a selected
    tooling root), never for signature or dispatch identification.
    """
    path = line.split(" path=", 1)[1].split(" ")[0] if " path=" in line else ""
    argv_part = line.split(" argc=", 1)[1].rsplit(" argv_count=", 1)[0] if " argc=" in line else ""
    argv = [a for a in argv_part.split("|") if a]
    names = {os.path.basename(a) for a in argv}
    if names & set(f01_markers):
        return "F01_SUITE_DISPATCH", argv, path
    if os.path.dirname(path) in set(venv_bin_dirs) and "-I" in argv and "-c" in argv:
        return "IDENTITY_PROBE_OR_INLINE", argv, path
    if "run_all_checks.py" in names:
        return "RUNNER_ENTRY", argv, path
    if "exec_tracer" in os.path.basename(path):
        return "TRACER_SELF", argv, path
    return "OTHER", argv, path


def main(argv):
    cfg_path, run_dir, out_path = argv[0], argv[1], argv[2]
    cfg = json.load(open(cfg_path))
    markers = cfg["f01_markers"]
    venv_bin_dirs = [c["tooling_root"] + "/venv/bin" for c in cfg["controls"]]
    results, failures = [], []

    for c in cfg["controls"]:
        cid = c["id"]

        def rd(suffix):
            try:
                with open(f"{run_dir}/{cid}.{suffix}", "r", errors="replace") as fh:
                    return fh.read()
            except FileNotFoundError:
                return None

        so, se, ex, lg = rd("stdout.txt"), rd("stderr.txt"), rd("exit.txt"), rd("execs.log")
        if None in (so, se, ex, lg):
            results.append({"id": cid, "status": "RESULT_MISSING"})
            failures.append(f"{cid}: result/log file missing (logging failure)")
            continue

        combined = so + se
        toks = tokens(combined)
        try:
            exit_code = int(ex.strip())
        except ValueError:
            exit_code = None
            failures.append(f"{cid}: unparsable exit record")

        # ---- expected signature: exact token equality (POS uses the anchored literal)
        if cid == "E1-POS":
            pos_literal_lines = [l for l in combined.splitlines() if l.startswith("# PREFLIGHT OWNERSHIP PASS: ")]
            sig_ok = bool(POS_LITERAL.search(combined) or POS_NORMALIZED.search(combined))
            sig_detail = {"literal_lines": pos_literal_lines[:1],
                          "anchored_literal_match": bool(POS_LITERAL.search(combined)),
                          "normalized_form_match": bool(POS_NORMALIZED.search(combined))}
        else:
            sig_ok = all(t in toks for t in c["expected_tokens"])
            sig_detail = {t: (t in toks) for t in c["expected_tokens"]}

        sub_tokens = [t for t in c["expected_tokens"] if t in toks]
        forbidden_hit = [t for t in c.get("forbidden_tokens", []) if t in toks]
        expected_lines = [l for l in combined.splitlines()
                          if any(t in tokens(l) for t in c["expected_tokens"])] or \
                         [l for l in combined.splitlines() if "PREFLIGHT OWNERSHIP" in l]
        fail_literal = bool(FAIL_LITERAL.search(combined))

        # ---- observed dispatch (whole-token argv classification)
        records = [l for l in lg.splitlines() if l.startswith("EXECVE ")]
        cats = {}
        f01_hits = []
        for line in records:
            cat, av, path = classify_exec(line, markers, venv_bin_dirs)
            cats[cat] = cats.get(cat, 0) + 1
            if cat == "F01_SUITE_DISPATCH":
                f01_hits.append(line)
        no_suite = ("# A4-06 run_all_checks" not in combined) and ("policy=STRICT_ACCEPTANCE" not in combined)
        entry_boundary = (((not fail_literal) if cid == "E1-POS" else fail_literal)
                          and "no acceptance suite executed" in combined)

        checks = {
            "exit_equals_expected": exit_code == c["expected_exit"],
            "expected_signature_exact": bool(sig_ok),
            "forbidden_signature_absent_exact": not forbidden_hit,
            "f01_dispatch_observed_zero": len(f01_hits) == 0,
            "no_aggregate_suite_banner": no_suite,
            "rejection_or_acceptance_at_entry_boundary": entry_boundary,
            "identity_verification_observed": cats.get("IDENTITY_PROBE_OR_INLINE", 0) > 0,
        }
        if c.get("require_no_suite_banner") is False:
            checks["no_aggregate_suite_banner"] = True
        ok = all(checks.values())
        results.append({
            "id": cid, "label": c["label"], "exit": exit_code, "expected_exit": c["expected_exit"],
            "expected_tokens": c["expected_tokens"], "signature_detail": sig_detail,
            "expected_signature_lines": expected_lines[:2],
            "forbidden_signature_hit": forbidden_hit,
            "forbidden_signature_checked": c.get("forbidden_tokens", []),
            "f01_dispatch_observed": len(f01_hits), "f01_hit_samples": f01_hits[:3],
            "exec_records_total": len(records), "exec_categories": cats,
            "suite_dispatch_observed_zero": len(records) - cats.get("IDENTITY_PROBE_OR_INLINE", 0)
                - cats.get("TRACER_SELF", 0) - cats.get("RUNNER_ENTRY", 0) - cats.get("OTHER", 0) == 0,
            "checks": checks, "status": "PASS" if ok else "FAIL",
            "stdout_bytes": len(so), "stderr_bytes": len(se),
        })
        if not ok:
            failures.append(f"{cid}: " + ", ".join(k for k, v in checks.items() if not v))

    summary = {"controls": results, "failure_count": len(failures), "failures": failures,
               "harness_verdict": "PASS" if not failures else "FAIL",
               "oracle": "EXACT_TOKEN_EQUALITY (substring matching prohibited)"}
    with open(out_path, "w") as fh:
        fh.write(json.dumps(summary, indent=1) + "\n")
    print(json.dumps({"failure_count": len(failures), "failures": failures,
                      "harness_verdict": summary["harness_verdict"]}, indent=1))
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
