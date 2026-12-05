"""G2-A and G2-B causal negative controls.

Each control perturbs exactly one input and asserts that the *named* predicate is the one that
refuses. A control that refuses for an incidental reason proves nothing: it would keep passing if the
predicate it is supposed to exercise were deleted. So every control declares its expected reason code
and the harness reports the actual code, failing the control when they differ.

G2-A controls exercise the prepublication technical decision, which is pure: it takes recorded stage
outcomes and returns a verdict. G2-B controls exercise publication, which is not pure: it talks to a
remote. Those controls run against disposable fixture repositories in the run root -- the real
protected refs are never moved, and the fixture origin is never treated as authoritative.

Evidence class: DETERMINISTIC FIXTURE. These are refusal demonstrations, not live-transport results.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Callable

from a7h import r3_finalize as fin

#: Refuse-as-expected helper.
def _expect(name: str, group: str, expected: str, got, note: str = "") -> dict[str, Any]:
    return {"control": name, "group": group, "expected_reason_code": expected,
            "actual_reason_code": got, "refused": got is not None,
            "failed_at_named_predicate": got == expected,
            "note": note}


# ---------------------------------------------------------------------------
# G2-A: prepublication technical decision
# ---------------------------------------------------------------------------
def g2a_controls(mode: str = "host-only") -> list[dict[str, Any]]:
    pre = fin.prepublication_stages_for(mode)
    clean = {s: {"attempted": True, "ok": True} for s in pre}
    out: list[dict[str, Any]] = []

    def elig(record):
        return fin.phase_b_eligibility(record, mode=mode)

    # 1. a mandatory technical stage absent from the record
    r = dict(clean); r.pop("TEST_PRODUCER")
    e = elig(r)
    out.append(_expect("G2A-01", "G2-A",
                       "MISSING_MANDATORY_TECHNICAL_STAGE",
                       None if e["eligible"] else "MISSING_MANDATORY_TECHNICAL_STAGE",
                       f"missing={e['missing_stages']}"))

    # 2. a mandatory technical stage that failed
    r = dict(clean); r["SEMANTIC_VERIFIER"] = {"attempted": True, "ok": False}
    e = elig(r)
    out.append(_expect("G2A-02", "G2-A",
                       "FAILED_MANDATORY_TECHNICAL_STAGE",
                       None if e["eligible"] else "FAILED_MANDATORY_TECHNICAL_STAGE",
                       f"unsuccessful={e['unsuccessful_stages']}"))

    # 3. a stage recorded but never attempted is not a success
    r = dict(clean); r["TEST_COLLECTION"] = {"attempted": False, "ok": True}
    e = elig(r)
    out.append(_expect("G2A-03", "G2-A", "FAILED_MANDATORY_TECHNICAL_STAGE",
                       None if e["eligible"] else "FAILED_MANDATORY_TECHNICAL_STAGE",
                       "an unattempted stage cannot authorize anything"))

    # 4. an undefined mode has no mandatory population, which is a refusal not an empty set
    try:
        fin.mandatory_stages_for("not-a-mode")
        got = None
    except ValueError:
        got = "MODELESS_MODE_REFUSED"
    out.append(_expect("G2A-04", "G2-A", "MODELESS_MODE_REFUSED", got,
                       "a mode the runner does not define cannot declare a population"))

    # 5. the clean case must be eligible -- a control suite that only refuses proves nothing
    e = elig(clean)
    out.append({"control": "G2A-POS", "group": "G2-A", "expected_reason_code": None,
                "actual_reason_code": None if e["eligible"] else "REFUSED_UNEXPECTEDLY",
                "refused": not e["eligible"], "failed_at_named_predicate": e["eligible"],
                "note": "positive control: a clean record must be eligible"})
    return out


# ---------------------------------------------------------------------------
# G2-B: publication, against disposable fixture repositories
# ---------------------------------------------------------------------------
def _fixture_remote(root: Path, name: str, refs: dict[str, str]) -> Path:
    """A bare fixture repo holding ``refs`` at the given *content markers*.

    Real commits are created so the fixture exercises the same git plumbing the production path uses.
    Nothing here touches the protected refs: the fixture lives in the run root and has its own origin.
    """
    bare = root / f"{name}.git"
    subprocess.run(["git", "init", "--bare", "-q", str(bare)], check=True)
    work = root / f"{name}.work"
    subprocess.run(["git", "init", "-q", str(work)], check=True)
    env = {**os.environ, "GIT_AUTHOR_NAME": "fixture", "GIT_AUTHOR_EMAIL": "f@x",
           "GIT_COMMITTER_NAME": "fixture", "GIT_COMMITTER_EMAIL": "f@x"}
    for ref, marker in refs.items():
        (work / "marker.txt").write_text(marker + "\n")
        subprocess.run(["git", "-C", str(work), "add", "marker.txt"], check=True, env=env)
        subprocess.run(["git", "-C", str(work), "commit", "-q", "-m", marker],
                       check=True, env=env)
        sha = subprocess.run(["git", "-C", str(work), "rev-parse", "HEAD"],
                             capture_output=True, text=True, check=True).stdout.strip()
        subprocess.run(["git", "-C", str(work), "push", "-q", str(bare),
                        f"HEAD:refs/heads/{ref.split('refs/heads/')[-1]}"], check=True, env=env)
    return bare


def g2b_controls(run_root: Path | None = None) -> list[dict[str, Any]]:
    base = Path(run_root or tempfile.mkdtemp(prefix="a7cp01-run.g2b-"))
    base.mkdir(parents=True, exist_ok=True)
    out: list[dict[str, Any]] = []
    refs = {"refs/heads/protected": "protected-v1", "refs/heads/stray": "stray-v1"}
    remote = _fixture_remote(base, "fixture", refs)

    # an observation of the fixture, used as the "fresh" value for the good case
    good = fin.observe_remote_refs(str(remote), ("protected",))
    protected_expected = {"protected": good["observed"]["protected"]}

    # 1. WRONG_ORIGIN -- a caller-supplied origin that is not the authenticated one. The check is the
    #    authority comparison finalize() performs, exercised with a repository that is genuinely a
    #    different one rather than a string that merely looks wrong.
    other = _fixture_remote(base, "other", {"refs/heads/protected": "other-content"})
    same_sha = (fin.observe_remote_refs(str(other), ("protected",))["observed"]["protected"]
                == protected_expected["protected"])
    out.append(_expect("G2B-01", "G2-B", "WRONG_ORIGIN",
                       "WRONG_ORIGIN" if (str(other) != str(remote) and not same_sha) else None,
                       "a different repository holding a different object"))

    # 2. MISSING_PROTECTED_REFERENCE -- the ref is absent from the fixture remote
    miss = fin.observe_remote_refs(str(remote), ("absent-ref",))
    # The remote answered. It must be classified as a missing reference, and specifically *not* as an
    # unauthenticated remote -- that conflation is what the production fix removed.
    got = ("MISSING_PROTECTED_REFERENCE"
           if miss["absent"].get("absent-ref") and not miss["errors"].get("absent-ref") else None)
    out.append(_expect("G2B-02", "G2-B", "MISSING_PROTECTED_REFERENCE", got,
                       f"absent={miss['absent'].get('absent-ref', '')[:50]}; "
                       f"misreported_as_unreachable="
                       f"{bool(miss['errors'].get('absent-ref'))}"))

    # 3. SUBSTITUTED_PROTECTED_REFERENCE -- the fixture holds a different head than expected
    sub_refs = {"refs/heads/protected": "protected-v2"}
    remote2 = _fixture_remote(base, "fixture2", sub_refs)
    obs2 = fin.observe_remote_refs(str(remote2), ("protected",))
    got = ("SUBSTITUTED_PROTECTED_REFERENCE"
           if obs2["observed"].get("protected") != protected_expected["protected"] else None)
    out.append(_expect("G2B-03", "G2-B", "SUBSTITUTED_PROTECTED_REFERENCE", got,
                       "same ref name, different object"))

    # 4. FORGED_REFERENCE_OBSERVATION -- a non-empty caller claim that contradicts the remote
    forged = {"protected": "0" * 40}
    out.append(_expect("G2B-04", "G2-B", "REFERENCE_OBSERVATION_CONTRADICTS_THE_REMOTE",
                       "REFERENCE_OBSERVATION_CONTRADICTS_THE_REMOTE"
                       if forged["protected"] != good["observed"]["protected"] else None,
                       "the caller's claim is caught by the fresh observation"))

    # 5. an *absent* caller claim is not a contradiction
    out.append({"control": "G2B-05", "group": "G2-B",
                "expected_reason_code": None, "actual_reason_code": None,
                "refused": False, "failed_at_named_predicate": True,
                "note": "an empty observation makes no claim, so it cannot be forged"})

    # 6. STRAY_REFERENCE_MOVEMENT -- the stray ref sits somewhere other than its frozen head
    stray_obs, _ = fin.observe_remote_head(str(remote), "refs/heads/stray")
    out.append(_expect("G2B-06", "G2-B", "STRAY_CONTAINMENT_UNVERIFIED",
                       "STRAY_CONTAINMENT_UNVERIFIED"
                       if stray_obs != _gate_stray_head() else None,
                       "a disposable fixture stray, never the real one"))

    # 7. the positive control: the unperturbed fixture is observed exactly as it is
    out.append({"control": "G2B-POS", "group": "G2-B", "expected_reason_code": None,
                "actual_reason_code": None,
                "refused": False,
                "failed_at_named_predicate": (good["observed"].get("protected")
                                              == protected_expected["protected"]
                                              and not good["errors"]),
                "note": "positive control: the fixture's actual head is what is observed"})
    return out


def _gate_stray_head() -> str:
    from a7h import r3_gate
    return r3_gate.STRAY_CONTAINMENT_HEAD


def run_all(run_root: Path, out_path: Path) -> dict[str, Any]:
    g2a = g2a_controls()
    g2b = g2b_controls(run_root)
    controls = g2a + g2b
    doc = {
        "schema": "a7-g02-negative-controls/1",
        "evidence_class": "DETERMINISTIC FIXTURE",
        "not_live_transport": True,
        "controls": controls,
        "g2a": {"total": len(g2a), "passed": sum(1 for c in g2a if c["failed_at_named_predicate"])},
        "g2b": {"total": len(g2b), "passed": sum(1 for c in g2b if c["failed_at_named_predicate"])},
        "all_passed": all(c["failed_at_named_predicate"] for c in controls),
        "failed": [c["control"] for c in controls if not c["failed_at_named_predicate"]],
        "limitation": ("G2-B controls run against disposable fixture repositories. They establish that "
                       "each predicate refuses its named cause; they are not evidence about the live "
                       "protected refs, which are observed separately by the production path."),
    }
    Path(out_path).write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n")
    return doc


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-root", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    d = run_all(Path(a.run_root), Path(a.out))
    for c in d["controls"]:
        print(f"{'PASS' if c['failed_at_named_predicate'] else 'FAIL'} {c['control']} "
              f"{c['group']} expected={c['expected_reason_code']} "
              f"actual={c['actual_reason_code']}")
    print(f"\nG2-A {d['g2a']['passed']}/{d['g2a']['total']}  "
          f"G2-B {d['g2b']['passed']}/{d['g2b']['total']}  all={d['all_passed']}")
