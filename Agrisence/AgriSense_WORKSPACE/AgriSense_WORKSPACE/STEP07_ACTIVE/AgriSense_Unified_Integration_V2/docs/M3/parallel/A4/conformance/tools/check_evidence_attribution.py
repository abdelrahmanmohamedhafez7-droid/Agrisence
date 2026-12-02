#!/usr/bin/env python3
"""A4-R1 closeout F05 — non-circular candidate->evidence attribution policy.

POLICY (the lane's evidence chain must never be circular):
  Evidence files under evidence/ may ATTEST to commit identities only when
  the attested commit strictly precedes the evidence in history:
    (1) the attested commit EXISTS in the repository;
    (2) it is an ANCESTOR of the evidence file's last-touching commit
        (attribution flows candidate -> evidence, never evidence -> future);
    (3) the evidence file is NOT CONTAINED in the attested commit's tree
        (evidence that ships inside what it attests to is self-attestation
        and cannot be its own provenance).
  A fixed point — a commit containing evidence that attests to that same
  commit — is cryptographically impossible to WRITE authentically, which is
  exactly why the policy is checkable: any such relation in history means
  the file was EDITED after the fact to point back at a commit that already
  contained it (rule 3), or points at unrelated/future commits (rule 2).

CAPTURE (lane-owned, conservative — only attribution CLAIMS are captured):
  * labeled fields: CANDIDATE_COMMIT= / BASELINE= / TOOLING_COMMIT= /
    CANDIDATE_EXECUTED= / EXPECTED_HEAD= / EXECUTED_AT= / PUBLISHED_HEAD= /
    CORRECTED_HEAD= / ATTESTED_COMMIT= / ATTESTED_HEAD=  followed by a full
    40-hex commit sha;
  * command attestations: --expected-head <40-hex>;
  * prose attestations: "clone of [the] candidate <40-hex>",
    "in commit <40-hex>", "commit <40-hex>".
  Deliberately NOT captured (verified against the real evidence corpus):
  tree identities (CANDIDATE_TREE=, "Tree identity"), external branch
  observations ("A1 `arena/...` @ <40-hex>"), upstream project commits
  ("cyberphone/json-canonicalization @ <40-hex>"), 64-hex sha256 digests
  (boundary-anchored regex cannot match inside them), and 12-hex prefixes.
  Files with no committed history yet (pre-publication edits) are skipped
  with a note — the ownership gate covers publication, this policy covers
  the committed chain.

Controls (A01-A04, disposable isolated repositories; the protected checkout
is only ever READ):
  A01 evidence edited to attest to the commit that already contained it
      -> ATTRIBUTION_CONTAINED_CIRCULAR
  A02 evidence attesting to an unrelated/orphan commit
      -> ATTRIBUTION_NOT_ANCESTOR
  A03 evidence attesting to a nonexistent commit
      -> ATTRIBUTION_MISSING_COMMIT
  A04 the legitimate pattern (evidence attests to a strict ancestor that
      does not contain it) -> PASSES (non-vacuity in the passing direction)

Run:  python3 check_evidence_attribution.py <a4_dir> <repo_root>
Exit: 0 = baseline compliant and all controls behave; 1 = any failure.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SIG_MISSING = "ATTRIBUTION_MISSING_COMMIT"
SIG_NOT_ANCESTOR = "ATTRIBUTION_NOT_ANCESTOR"
SIG_CONTAINED = "ATTRIBUTION_CONTAINED_CIRCULAR"
SIG_UNCOMMITTED = "EVIDENCE_UNCOMMITTED_SKIPPED"

HEX40 = r"(?<![0-9a-fA-F])([0-9a-fA-F]{40})(?![0-9a-fA-F])"

CAPTURE_PATTERNS = [
    # labeled attribution fields (CANDIDATE_TREE is deliberately excluded:
    # a tree identity is not a commit attestation)
    re.compile(r"(?:CANDIDATE_COMMIT|BASELINE|TOOLING_COMMIT|CANDIDATE_EXECUTED"
               r"|EXPECTED_HEAD|EXECUTED_AT|PUBLISHED_HEAD|CORRECTED_HEAD"
               r"|ATTESTED_COMMIT|ATTESTED_HEAD)\s*=\s*" + HEX40),
    # command attestations
    re.compile(r"--expected-head\s+" + HEX40),
    # prose attestations (newline-tolerant; verified NOT to capture external
    # '@ <sha>' observations, tree identities, or upstream project commits)
    re.compile(r"(?:clone of|clone at|in commit|commit)\s+"
               r"(?:the\s+|candidate\s+|corrected\s+HEAD\s+|HEAD\s+)*" + HEX40),
]


class AttrError(Exception):
    pass


def git(repo: Path, *args: str, allowed: tuple[int, ...] = (0,)) -> str:
    p = subprocess.run(["git", "-C", str(repo)] + list(args),
                       capture_output=True, text=True)
    if p.returncode not in allowed:
        raise AttrError(f"git {' '.join(args[:3])}... exit {p.returncode}: {p.stderr.strip()[:160]}")
    return p.stdout


def capture_attributions(text: str) -> list[tuple[str, int]]:
    """Return [(commit, line_number), ...] for every attribution claim.
    Scans the FULL text (prose attestations may wrap across lines, e.g.
    'in commit\\n   <sha>'); line numbers are computed from match offsets."""
    found: list[tuple[str, int]] = []
    for pat in CAPTURE_PATTERNS:
        for m in pat.finditer(text):
            sha = m.group(1).lower()
            lineno = text.count("\n", 0, m.start()) + 1
            found.append((sha, lineno))
    # stable order: by line, then by sha
    found.sort(key=lambda t: (t[1], t[0]))
    return found


def validate_evidence_chain(a4: Path, repo_root: Path) -> tuple[list[str], int, int]:
    """Baseline policy scan. Returns (failures, files_scanned, attributions_checked).
    Read-only over the repository."""
    failures: list[str] = []
    files = scanned = checked = 0
    ev = a4 / "evidence"
    if not ev.is_dir():
        return [f"{SIG_UNCOMMITTED}: no evidence/ directory under {a4}"], 0, 0
    for p in sorted(ev.rglob("*")):
        if not p.is_file() or p.suffix not in (".txt", ".md"):
            continue
        try:
            rel = str(p.resolve().relative_to(repo_root.resolve()))
        except ValueError:
            failures.append(f"{SIG_UNCOMMITTED}: evidence file outside repo root: {p}")
            continue
        files += 1
        text = p.read_text(encoding="utf-8", errors="replace")
        attributions = capture_attributions(text)
        if not attributions:
            continue
        last_touch = git(repo_root, "log", "-1", "--format=%H", "--", rel,
                         allowed=(0, 1)).strip()
        if not last_touch:
            failures.append(f"{SIG_UNCOMMITTED}: {rel} carries attribution claims "
                            "but has no committed history yet (pre-publication state)")
            continue
        scanned += 1
        for sha, lineno in attributions:
            checked += 1
            # (1) existence
            rc = subprocess.run(["git", "-C", str(repo_root), "cat-file", "-e", f"{sha}^{{commit}}"],
                                capture_output=True).returncode
            if rc != 0:
                failures.append(f"{SIG_MISSING}: {rel}:{lineno} attests to {sha[:12]}… which does "
                                "not exist in this repository")
                continue
            # (2) ancestry: attested commit must precede the evidence's last touch
            rc = subprocess.run(["git", "-C", str(repo_root), "merge-base", "--is-ancestor",
                                 sha, last_touch], capture_output=True).returncode
            if rc not in (0, 1):
                raise AttrError(f"merge-base --is-ancestor exit {rc} for {sha[:12]}")
            if rc == 1:
                failures.append(f"{SIG_NOT_ANCESTOR}: {rel}:{lineno} attests to {sha[:12]}… which is "
                                f"NOT an ancestor of the file's last-touching commit {last_touch[:12]}… "
                                "(attribution flows candidate -> evidence, never evidence -> future)")
                continue
            # (3) non-containment: the evidence must not ship inside what it attests
            rc = subprocess.run(["git", "-C", str(repo_root), "cat-file", "-e", f"{sha}:{rel}"],
                                capture_output=True).returncode
            if rc == 0:
                failures.append(f"{SIG_CONTAINED}: {rel}:{lineno} attests to {sha[:12]}… but the "
                                "file is CONTAINED in that commit's tree — circular self-attestation "
                                "(the evidence was edited to point back at a commit that already "
                                "contained it)")
    return failures, files, checked


# ---------------------------------------------------------------------------
# synthetic controls (disposable isolated repositories)
# ---------------------------------------------------------------------------

ENV = {**os.environ,
       "GIT_AUTHOR_NAME": "A4-AttrCtl", "GIT_AUTHOR_EMAIL": "attr@a4.invalid",
       "GIT_COMMITTER_NAME": "A4-AttrCtl", "GIT_COMMITTER_EMAIL": "attr@a4.invalid",
       "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null"}


def sg(repo: Path, *args: str) -> str:
    p = subprocess.run(["git", "-C", str(repo)] + list(args), capture_output=True,
                       env=ENV, text=True)
    assert p.returncode == 0, f"git {args} exit {p.returncode}: {p.stderr[:200]}"
    return p.stdout.strip()


def write_evidence(repo: Path, body: str) -> None:
    d = repo / "evidence" / "a4-ctl"
    d.mkdir(parents=True, exist_ok=True)
    (d / "record.txt").write_text(body + "\n")
    sg(repo, "add", "-A")
    sg(repo, "commit", "-qm", "evidence")


def run_controls() -> list[tuple[str, bool, str]]:
    results = []

    # A04 (legitimate pattern) — evidence attests to a strict ancestor that
    # does not contain it: must PASS.
    repo = Path(tempfile.mkdtemp(prefix="a4-attr-a04-"))
    try:
        sg(repo, "init", "-q", "-b", "main")
        (repo / "seed.txt").write_text("seed\n")
        sg(repo, "add", "-A")
        sg(repo, "commit", "-qm", "candidate")
        c1 = sg(repo, "rev-parse", "HEAD")
        write_evidence(repo, f"CANDIDATE_COMMIT={c1}")
        fails, _, n = validate_evidence_chain(repo, repo)
        results.append(("A04 legitimate ancestor attestation passes",
                        not fails and n == 1,
                        f"failures={fails[:2]} checked={n}"))
    finally:
        shutil.rmtree(repo, ignore_errors=True)

    # A01 circular self-attestation: the evidence file is committed FIRST
    # (attributing nothing), then EDITED to attest to the commit that already
    # contained it -> ATTRIBUTION_CONTAINED_CIRCULAR.
    repo = Path(tempfile.mkdtemp(prefix="a4-attr-a01-"))
    try:
        sg(repo, "init", "-q", "-b", "main")
        (repo / "seed.txt").write_text("seed\n")
        d = repo / "evidence" / "a4-ctl"
        d.mkdir(parents=True)
        (d / "record.txt").write_text("placeholder\n")
        sg(repo, "add", "-A")
        sg(repo, "commit", "-qm", "candidate containing evidence")
        c1 = sg(repo, "rev-parse", "HEAD")
        (d / "record.txt").write_text(f"CANDIDATE_COMMIT={c1}\n")  # edit pointing BACK
        sg(repo, "add", "-A")
        sg(repo, "commit", "-qm", "evidence edited to attest backwards")
        fails, _, n = validate_evidence_chain(repo, repo)
        results.append(("A01 circular back-attestation detected",
                        any(f.startswith(SIG_CONTAINED) for f in fails) and n == 1,
                        f"failures={fails[:1]}"))
    finally:
        shutil.rmtree(repo, ignore_errors=True)

    # A02 unrelated/orphan attestation -> ATTRIBUTION_NOT_ANCESTOR.
    repo = Path(tempfile.mkdtemp(prefix="a4-attr-a02-"))
    try:
        sg(repo, "init", "-q", "-b", "main")
        (repo / "seed.txt").write_text("seed\n")
        sg(repo, "add", "-A")
        sg(repo, "commit", "-qm", "main line")
        # orphan commit on a parentless root (unrelated history)
        tree = sg(repo, "rev-parse", "HEAD^{tree}")
        orphan = subprocess.run(["git", "-C", str(repo), "commit-tree", tree,
                                 "-m", "orphan"], capture_output=True, env=ENV,
                                text=True)
        assert orphan.returncode == 0, orphan.stderr[:200]
        orphan_sha = orphan.stdout.strip()
        write_evidence(repo, f"CANDIDATE_COMMIT={orphan_sha}")
        fails, _, n = validate_evidence_chain(repo, repo)
        results.append(("A02 unrelated-ancestor attestation detected",
                        any(f.startswith(SIG_NOT_ANCESTOR) for f in fails) and n == 1,
                        f"failures={fails[:1]}"))
    finally:
        shutil.rmtree(repo, ignore_errors=True)

    # A03 nonexistent attestation -> ATTRIBUTION_MISSING_COMMIT.
    repo = Path(tempfile.mkdtemp(prefix="a4-attr-a03-"))
    try:
        sg(repo, "init", "-q", "-b", "main")
        (repo / "seed.txt").write_text("seed\n")
        sg(repo, "add", "-A")
        sg(repo, "commit", "-qm", "base")
        write_evidence(repo, "CANDIDATE_COMMIT=" + "f" * 40)
        fails, _, n = validate_evidence_chain(repo, repo)
        results.append(("A03 nonexistent attestation detected",
                        any(f.startswith(SIG_MISSING) for f in fails) and n == 1,
                        f"failures={fails[:1]}"))
    finally:
        shutil.rmtree(repo, ignore_errors=True)

    return results


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    a4 = Path(argv[1]).resolve()
    repo_root = Path(argv[2]).resolve()

    failures, files, checked = validate_evidence_chain(a4, repo_root)
    print(f"attribution baseline: evidence_files={files} attributions_checked={checked} "
          f"failures={len(failures)}")
    for f in failures[:20]:
        print(f"  FAIL: {f}")

    controls = run_controls()
    ctl_fail = [c for c in controls if not c[1]]
    for name, ok, detail in controls:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name} — {detail}")
    print(f"attribution controls: {len(controls) - len(ctl_fail)}/{len(controls)} passed")
    return 1 if (failures or ctl_fail) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))