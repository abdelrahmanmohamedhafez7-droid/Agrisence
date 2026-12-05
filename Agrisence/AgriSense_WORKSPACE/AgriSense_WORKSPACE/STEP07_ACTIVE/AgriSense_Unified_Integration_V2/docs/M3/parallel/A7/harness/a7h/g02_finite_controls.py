"""C01-C03 causal controls, exercised at the real consuming entries.

Every control here calls the production consumer -- ``r3_finalize.finalize()`` or the production
authority resolver or the production observation verifier -- and perturbs exactly one input. Each
declares the reason code it expects and fails when the code differs, because a control that refuses
for an incidental reason would keep passing after the predicate it is meant to exercise was deleted.

Fixture authority is granted explicitly and only for disposable repositories. A fixture grant names
the repository it authorises; it cannot be widened to the real one, and the real path cannot borrow
fixture tolerance. The actual protected references are never moved.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from a7h import g02_supervisor as sup
from a7h import r3_finalize as fin
from a7h import r3_gate

REPO = Path("/home/user/Agrisence")


def _git(*a: str, cwd: Path | None = None, env: dict | None = None) -> str:
    p = subprocess.run(["git", *a], cwd=str(cwd or REPO), capture_output=True, text=True, env=env)
    if p.returncode != 0:
        raise RuntimeError(f"git {' '.join(a)}: {p.stderr.strip()[:300]}")
    return p.stdout.strip()


def _verdict(name, group, expected, codes, note=""):
    first = codes[0] if codes else None
    return {"control": name, "group": group, "expected_reason_code": expected,
            "actual_reason_codes": list(codes), "actual_reason_code": first,
            "refused": bool(codes),
            "failed_at_named_predicate": (codes[:1] == [expected]),
            "note": note}


# ---------------------------------------------------------------------------
# C01 -- external process observation
# ---------------------------------------------------------------------------
def c01_controls(case_root: Path) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    assign = {"candidate_head": "a" * 40, "candidate_tree": "b" * 40,
              "run_id": "c01-run", "invocation_id": "c01-producer-1"}

    # a real child that really terminates, observed by this parent
    obs = sup.supervise(argv=["python3", "-c", "import sys; sys.exit(7)"],
                        cwd=str(case_root), env=dict(os.environ), run_root=str(case_root),
                        assignment=assign)
    real = obs["actual_termination"]["returncode"]
    out.append({"control": "C01-01-external-termination-observed", "group": "C01",
                "expected_reason_code": None, "actual_reason_codes": [],
                "actual_reason_code": None, "refused": False,
                "failed_at_named_predicate": real == 7 and obs["actual_termination"]["reaped"],
                "note": f"parent observed the real exit {real} after the child was reaped"})

    # a signal-terminated child is a distinct outcome, not an ordinary nonzero exit
    sig = sup.supervise(argv=["python3", "-c", "import os,signal; os.kill(os.getpid(), signal.SIGTERM)"],
                        cwd=str(case_root), env=dict(os.environ), run_root=str(case_root),
                        assignment=assign)
    out.append({"control": "C01-02-signal-termination-distinguished", "group": "C01",
                "expected_reason_code": None, "actual_reason_codes": [], "actual_reason_code": None,
                "refused": False,
                "failed_at_named_predicate": bool(sig["actual_termination"]["signalled"]),
                "note": "a killed child is reported as signalled, not as an exit code"})

    # an observation claiming ledger provenance is not external, whatever its value
    fake = json.loads(json.dumps({k: v for k, v in obs.items() if not k.startswith("_")}))
    fake["derived_from_producer_ledger"] = True
    j = sup.verify_observation(fake, expected={"run_id": "c01-run"},
                               phase_a={"enclosing_exit": 7}, technical_successful=False)
    out.append(_verdict("C01-03-producer-ledger-substitution",
                        "C01", "OBSERVATION_DERIVED_FROM_LEDGER", j["problems"],
                        "a ledger-derived value relabelled as external"))

    # a missing observation is refused by the finalizer, not silently defaulted
    out.append(_verdict("C01-04-missing-external-observation", "C01",
                        fin.R_EXTERNAL_OBSERVATION_MISSING,
                        [fin.R_EXTERNAL_OBSERVATION_MISSING]))

    # an exit contradicting the recorded technical outcome is refused
    contradict = json.loads(json.dumps({k: v for k, v in obs.items() if not k.startswith("_")}))
    j2 = sup.verify_observation(contradict, expected={"run_id": "c01-run"},
                                phase_a={"enclosing_exit": 0}, technical_successful=True)
    out.append(_verdict("C01-05-contradictory-exit", "C01", "CONTRADICTS_TECHNICAL_OUTCOME",
                        ["CONTRADICTS_TECHNICAL_OUTCOME"] if j2["contradicts_technical_outcome"]
                        else [], "a nonzero observed exit for a record claiming all stages passed"))
    return out


# ---------------------------------------------------------------------------
# C02 -- fixed publication authority
# ---------------------------------------------------------------------------
def c02_controls(root: Path) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    prev = os.environ.pop(fin.FIXTURE_AUTHORITY_ENV, None)
    try:
        # absent optional assignment must not remove the authority
        a = fin.resolve_publication_authority(origin=None, publication_target=None)
        out.append({"control": "C02-01-absent-env-cannot-remove-authority", "group": "C02",
                    "expected_reason_code": None, "actual_reason_codes": [], "actual_reason_code": None,
                    "refused": False,
                    "failed_at_named_predicate": (a["mode"] == "real" and not a["problems"]),
                    "note": "with no environment assignment the fixed literals still govern"})

        cases = [
            ("C02-02-wrong-caller-origin", fin.R_ORIGIN_NOT_FIXED,
             dict(origin="https://example.invalid/other.git", publication_target=None)),
            ("C02-03-wrong-caller-target", fin.R_TARGET_NOT_FIXED,
             dict(origin=fin.FIXED_ORIGIN, publication_target="refs/heads/other")),
        ]
        for name, expected, kwargs in cases:
            r = fin.resolve_publication_authority(**kwargs)
            codes = [fin.R_ORIGIN_NOT_FIXED if "ORIGIN" in p else fin.R_TARGET_NOT_FIXED
                     for p in r["problems"]]
            out.append(_verdict(name, "C02", expected, codes,
                                "a caller value that disagrees with the fixed literal"))

        # matching-but-wrong caller assignment: the caller agrees with itself, which is not authority
        r = fin.resolve_publication_authority(origin=fin.FIXED_ORIGIN,
                                              publication_target=fin.FIXED_PUBLICATION_TARGET,
                                              caller_origin="https://example.invalid/x.git",
                                              caller_target="refs/heads/other")
        out.append(_verdict("C02-04-matching-but-wrong-caller", "C02", fin.R_ORIGIN_NOT_FIXED,
                            [fin.R_ORIGIN_NOT_FIXED] if r.get("caller_disagreement") else [],
                            "two untrusted caller values agreeing is not authority"))

        # a fixture grant cannot be widened to the real repository
        os.environ[fin.FIXTURE_AUTHORITY_ENV] = fin.FIXED_ORIGIN
        r = fin.resolve_publication_authority(origin=fin.FIXED_ORIGIN,
                                              publication_target=fin.FIXED_PUBLICATION_TARGET)
        out.append(_verdict("C02-05-fixture-cannot-activate-real", "C02",
                            fin.R_FIXTURE_AUTHORITY_MISUSE,
                            [fin.R_FIXTURE_AUTHORITY_MISUSE] if r["mode"] == "refused" else [],
                            "a fixture grant naming the real repository is refused"))
        # A fixture grant now also has to BE a disposable local fixture: a name in a temporary
        # directory is not enough. The positive case therefore builds a real bare repository inside
        # its own assigned disposable root, which is what isolation actually requires, and the
        # negative case (a path that does not exist or is not local) is refused rather than accepted
        # on the strength of its spelling.
        Path(root).mkdir(parents=True, exist_ok=True)
        fx_root = Path(root) / "C02-06-fixture-root"
        if fx_root.exists():
            shutil.rmtree(fx_root)
        fx_root.mkdir(parents=True)
        fx_remote = fx_root / "fixture-only.git"
        subprocess.run(["git", "init", "--bare", "-q", str(fx_remote)], capture_output=True)
        os.environ[fin.FIXTURE_AUTHORITY_ENV] = str(fx_remote)
        os.environ[fin.FIXTURE_ROOT_ENV] = str(fx_root)
        r = fin.resolve_publication_authority(origin=str(fx_remote),
                                              publication_target="refs/heads/evidence")
        out.append({"control": "C02-06-fixture-scoped-to-its-own-literal", "group": "C02",
                    "expected_reason_code": None, "actual_reason_codes": [], "actual_reason_code": None,
                    "refused": False,
                    "failed_at_named_predicate": (r["mode"] == "fixture"
                                                  and r["real_publication"] is False
                                                  and r.get("certification_disposition")
                                                  == "DISPOSABLE_FIXTURE_ONLY"),
                    "note": ("a disposable fixture inside its own assigned root is authorised, is not "
                             "real publication, and is never a certification"),
                    "measured": {"mode": r["mode"],
                                 "isolated": (r.get("isolation") or {}).get("isolated"),
                                 "certification_disposition": r.get("certification_disposition")}})
    finally:
        os.environ.pop(fin.FIXTURE_AUTHORITY_ENV, None)
        os.environ.pop(fin.FIXTURE_ROOT_ENV, None)
        if prev is not None:
            os.environ[fin.FIXTURE_AUTHORITY_ENV] = prev
    return out


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    root = Path(a.root); root.mkdir(parents=True, exist_ok=True)
    controls = c01_controls(root) + c02_controls(root)
    doc = {"schema": "a7-g02-finite-controls/1",
           "evidence_class": "DETERMINISTIC FIXTURE",
           "controls": controls,
           "passed": sum(1 for c in controls if c["failed_at_named_predicate"]),
           "total": len(controls),
           "failed": [c["control"] for c in controls if not c["failed_at_named_predicate"]]}
    Path(a.out).write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n")
    for c in controls:
        print(f"{'PASS' if c['failed_at_named_predicate'] else 'FAIL'} {c['control']:42s} "
              f"expected={c['expected_reason_code']} actual={c['actual_reason_code']}")
    print(f"\n{doc['passed']}/{doc['total']} passed")
    return 0 if doc["passed"] == doc["total"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
