"""R3 literal reference identity guard.

Central requires that the approved publication branch be identified by literal
byte equality, never by spelling normalization, prefix matching or similarity
matching. That is because two remote branches differ by a single letter and mean
opposite things:

    refs/heads/arena/b7904c38-agrisence   APPROVED   (ends  'ence')
    refs/heads/arena/b7904c38-agrisense   FORBIDDEN  (ends  'ense')

Every string below is a literal constant. Nothing is derived.
"""
from __future__ import annotations

import subprocess
import sys

# ---- literal constants. Do not compute, normalize or fuzzy-match these. ----
APPROVED_REF = "refs/heads/arena/b7904c38-agrisence"
FORBIDDEN_REF = "refs/heads/arena/b7904c38-agrisense"
EXPECTED_ORIGIN = "https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence.git"

EXPECTED_ENTRY_HEAD = "8e4f85579ee13c35f3b2419c4b6788969ae5d4aa"
FORBIDDEN_HEAD = "91ff1cf386e38d273f0c7384ac6c4472c480eabb"

FROZEN_REFS = {
    "refs/heads/arena/39adb68d-agrisence": "41db190a46bd7427c0077035df8d13c0ceb34a22",
    "refs/heads/arena/33eb9825-agrisence": "73075c2952d1fc4d42a82735e09a883f5443d150",
    "refs/heads/arena/eb780cb6-agrisence": "2c3c4775ab28e1618abb72a4ef64d7e4c1db76c4",
    "refs/heads/arena/ab4efc72-agrisence": "40ed0c3f1f4e78f7914dbf7fd4ad4ca44febe2d9",
    "refs/heads/parallel/a5-offline-tooling": "40e6eb71f4ffa1e720a82bcff31dd6ed13ae07dd",
    "refs/heads/arena/797cdd6a-agrisence": "0b811b56c9562f3ae88758ce0630d3b4ad4f0a7c",
    "refs/heads/arena/d047b5b9-agrisence": "bca1ad5a580492f15c9b2f5df672aeb0fb3bbe0d",
    "refs/heads/parallel/central-integration": "41db190a46bd7427c0077035df8d13c0ceb34a22",
    "refs/heads/parallel/a7-secure-transport": "d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d",
    "refs/heads/arena/b7904c38-agrisense": "91ff1cf386e38d273f0c7384ac6c4472c480eabb",
}


class RefGuardError(RuntimeError):
    pass


def guard_literal(ref: str) -> str:
    """Accept ONLY the exact approved byte string.

    Rejects the forbidden ref explicitly, and rejects anything else rather than
    attempting to resolve it. There is deliberately no normalization step: no
    case folding, no whitespace stripping, no prefix test, no edit distance.
    """
    if ref == FORBIDDEN_REF:
        raise RefGuardError(
            f"REFUSED: {ref!r} is the FORBIDDEN branch (unauthorized duplicate). "
            f"The approved branch differs by one letter: {APPROVED_REF!r}")
    if ref != APPROVED_REF:
        raise RefGuardError(
            f"REFUSED: {ref!r} is not the approved literal ref {APPROVED_REF!r}. "
            f"No normalization, prefix or similarity matching is performed.")
    return ref


def guard_origin(url: str) -> str:
    if url != EXPECTED_ORIGIN:
        raise RefGuardError(f"REFUSED origin {url!r} != {EXPECTED_ORIGIN!r}")
    return url


def _ls_remote(cwd: str, refs: list[str]) -> dict[str, str]:
    out = subprocess.run(["git", "-C", cwd, "ls-remote", "origin", *refs],
                         capture_output=True, text=True, check=True).stdout
    got = {}
    for line in out.splitlines():
        sha, _, name = line.partition("\t")
        got[name.strip()] = sha.strip()
    return got


def verify_all(cwd: str) -> dict:
    origin = subprocess.run(["git", "-C", cwd, "remote", "get-url", "origin"],
                            capture_output=True, text=True, check=True).stdout.strip()
    guard_origin(origin)

    got = _ls_remote(cwd, [APPROVED_REF, FORBIDDEN_REF])
    approved = got.get(APPROVED_REF)
    forbidden = got.get(FORBIDDEN_REF)

    if forbidden != FORBIDDEN_HEAD:
        raise RefGuardError(
            f"FORBIDDEN BRANCH MOVED: {FORBIDDEN_REF} = {forbidden!r}, "
            f"expected {FORBIDDEN_HEAD!r}. Stop and report.")

    frozen = _ls_remote(cwd, list(FROZEN_REFS))
    drift = {r: (frozen.get(r), want) for r, want in FROZEN_REFS.items()
             if frozen.get(r) != want}
    return {
        "origin": origin,
        "approved_ref": APPROVED_REF,
        "approved_remote_head": approved,
        "forbidden_ref": FORBIDDEN_REF,
        "forbidden_remote_head": forbidden,
        "forbidden_unchanged": forbidden == FORBIDDEN_HEAD,
        "frozen_total": len(FROZEN_REFS),
        "frozen_identical": len(FROZEN_REFS) - len(drift),
        "frozen_drift": drift,
    }


if __name__ == "__main__":
    try:
        r = verify_all(sys.argv[1] if len(sys.argv) > 1 else ".")
    except RefGuardError as e:
        print(f"  GUARD FAILED: {e}")
        raise SystemExit(3)
    for k, v in r.items():
        print(f"  {k}: {v}")
