#!/bin/bash
# A7-CP01-R3: connected authoritative-capable runner entry point.
#
# NON-PRODUCTION. This is the single reviewed entry point for all three execution modes. The
# authoritative mode remains fail closed pending explicit Central R4 authorization; it is no longer
# a bare guard, because the real connected machinery now exists behind it.
#
# Usage:
#   run_a7_r3.sh --host-only                     # host-only stage-1 controls, no runtime dispatch
#   run_a7_r3.sh --readiness  <assignment.json>  # bounded R3 readiness against a qualified runtime
#   run_a7_r3.sh --authoritative <assignment.json>  # refused until Central R4 authorization
#   run_a7_r3.sh --rehearsal  <assignment.json>  # A7-R5: the authoritative exact population under
#                                                # the readiness-grade gate; never certifies
#
# Every mode runs the same mandatory entry gate first. A refusal is fatal; there is no flag that
# skips it.
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PYTHONPATH="$HERE:${A7_PYLIB:-}"
export PYTHONDONTWRITEBYTECODE=1
A7_ROOT="$(cd "$HERE/.." && pwd)"
REPO_ROOT="$(git -C "$A7_ROOT" rev-parse --show-toplevel 2>/dev/null)" || {
    echo "REFUSED: cannot resolve repository root" >&2; exit 65; }

usage() {
    echo "usage: $0 --host-only | --readiness <assignment.json> | --authoritative <assignment.json> | --rehearsal <assignment.json> | --verify-committed <run-id> | --finalize <run-id>" >&2
    exit 64
}

MODE_ARG="${1:-}"
# The assignment is an explicit *.json path. A bare flag must never be mistaken for it, which is
# what happens with positional parsing: "--fault X" was read as the assignment path "--fault".
ASSIGNMENT=""
case "$MODE_ARG" in
    --host-only)     MODE="host-only" ;;
    --readiness)     MODE="readiness" ;;
    --authoritative) MODE="authoritative" ;;
    --rehearsal)     MODE="rehearsal" ;;
    --verify-committed)
        shift
        exec python3 -m a7h.r3_cli --verify-committed "${1:?run id required}" ;;
    --finalize)
        # Phase B. Separate process by design: it must not be able to observe its own producer's
        # in-memory state, only what the authenticated remote and the committed record show.
        shift
        exec python3 -m a7h.r3_cli --finalize "${1:?run id required}" ;;
    *) usage ;;
esac
shift || true
FAULT="${A7_R3_FAULT:-NONE}"
while [ "$#" -gt 0 ]; do
    case "$1" in
        *.json) [ -z "$ASSIGNMENT" ] || { echo "REFUSED: more than one assignment given" >&2; exit 64; }
                ASSIGNMENT="$1"; shift ;;
        --fault)
                [ -n "${2:-}" ] || { echo "REFUSED: --fault needs a finite fault name" >&2; exit 64; }
                FAULT="$2"; shift 2 ;;
        *)      echo "REFUSED: unexpected argument: $1" >&2; exit 64 ;;
    esac
done
export A7_R3_FAULT="$FAULT"

if [ "$MODE" = "authoritative" ] && [ -z "${ASSIGNMENT:-}" ]; then
    # An authoritative invocation must always name its assignment; the gate is not permitted to
    # derive expected identities from the checkout it is supposed to be verifying. The refusal is
    # structured, so "no assignment" is distinguishable from "unbound record" and from "no
    # authority" by the reason code rather than by the exit status alone.
    python3 - <<'PY'
import json, time
print(json.dumps({
    "mode": "authoritative", "status": "FAIL_CLOSED",
    "reason_code": "AUTHORITATIVE_ASSIGNMENT_REQUIRED",
    "detail": "authoritative execution requires an explicit candidate-bound assignment",
    "final_population_dispatched": False, "dispatched_stages": [],
    "recorded_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}, indent=2))
PY
    exit 64
fi
if [ -n "${ASSIGNMENT:-}" ] && [ ! -f "$ASSIGNMENT" ]; then
    echo "REFUSED: assignment file not found: $ASSIGNMENT" >&2; exit 64
fi
if [ "$MODE" = "rehearsal" ]; then
    # A rehearsal is an explicit, runtime-bound assignment like readiness, and it must never be
    # reachable from an environment that carries an owner authorization record: the two must not be
    # confusable, and a rehearsal is not permitted to consume or even observe an authorization.
    if [ -z "${ASSIGNMENT:-}" ]; then
        echo "REFUSED: rehearsal requires an explicit assignment" >&2; exit 64
    fi
    if [ -n "${A7_CENTRAL_R4_AUTHORIZATION:-}" ]; then
        echo "REFUSED: rehearsal must not run with an authorization record in its environment" >&2
        exit 64
    fi
fi

# ---------------------------------------------------------------------------
# The authoritative gate. This is deliberately NOT merely an environmental guard: the connected
# machinery is complete, and the only thing standing between R3 and R4 is Central's explicit
# authorization record. A caller-set boolean is not accepted, because a boolean is not evidence of
# authorization. The finite trust assumption is documented in R3_AUTHORIZATION.md.
# ---------------------------------------------------------------------------
if [ "$MODE" = "authoritative" ]; then
    # The refusal is a structured record on stdout, not only a message on stderr. A test that
    # observes the exit code alone cannot distinguish "refused for the reserved-authority reason"
    # from "refused because the assignment was missing", and the two have different remedies. The
    # exit code stays 69 and every check below stays fail-closed; only the observability changes.
    if [ -z "${ASSIGNMENT:-}" ]; then
        python3 - <<'PY'
import json, time
print(json.dumps({
    "mode": "authoritative", "status": "FAIL_CLOSED",
    "reason_code": "AUTHORITATIVE_ASSIGNMENT_REQUIRED",
    "detail": "authoritative execution requires an explicit candidate-bound assignment",
    "final_population_dispatched": False, "dispatched_stages": [],
    "recorded_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}, indent=2))
PY
        exit 64
    fi
    if [ -z "${A7_CENTRAL_R4_AUTHORIZATION:-}" ]; then
        python3 - <<'PY'
import json, time
print(json.dumps({
    "mode": "authoritative", "status": "FAIL_CLOSED",
    "reason_code": "FINAL_AUTHORITATIVE_POPULATION_RESERVED_FOR_R4",
    "detail": ("no Central R4 authorization record was supplied; the final authoritative "
               "population is reserved for R4 and is not dispatched"),
    "final_population_dispatched": False, "dispatched_stages": [],
    "recorded_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}, indent=2))
PY
        cat >&2 <<'MSG'
Authoritative execution is FAIL CLOSED.

The connected runner, verifier, evidence gates and publication gates are implemented and are
exercised by the bounded readiness path. Final authoritative acceptance execution requires an
explicit Central R4 authorization record naming the exact candidate, the exact control manifest
digest and the exact required population.

Required at minimum:
  A7_CENTRAL_R4_AUTHORIZATION=<path to the Central authorization record>
and the record must bind this candidate HEAD/tree and the manifest SHA-256. Without it this entry
point refuses, and no caller-supplied flag substitutes for that record.
MSG
        exit 69
    fi
    AUTH_RECORD="$A7_CENTRAL_R4_AUTHORIZATION"
    if [ ! -f "$AUTH_RECORD" ]; then
        python3 - "$AUTH_RECORD" <<'PY'
import json, sys, time
print(json.dumps({
    "mode": "authoritative", "status": "FAIL_CLOSED",
    "reason_code": "AUTHORIZATION_RECORD_NOT_FOUND",
    "detail": f"authorization record not found: {sys.argv[1]}",
    "final_population_dispatched": False, "dispatched_stages": [],
    "recorded_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}, indent=2))
PY
        exit 69
    fi
    # The record must name the candidate actually checked out and the manifest actually present.
    python3 - "$AUTH_RECORD" "$REPO_ROOT" "$HERE" <<'PY'
import json, subprocess, sys, hashlib, time
from pathlib import Path
record_path, repo, harness = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
def refuse(reason, detail, **extra):
    print(json.dumps({"mode": "authoritative", "status": "FAIL_CLOSED",
                      "reason_code": reason, "detail": detail,
                      "final_population_dispatched": False, "dispatched_stages": [],
                      "recorded_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                      **extra}, indent=2))
    raise SystemExit(69)
try:
    record = json.loads(record_path.read_text(encoding="utf-8"))
except (OSError, json.JSONDecodeError) as exc:
    refuse("AUTHORIZATION_RECORD_MALFORMED", f"{type(exc).__name__}: {exc}")
if not isinstance(record, dict):
    refuse("AUTHORIZATION_RECORD_MALFORMED", "the authorization record is not a JSON object")
head = subprocess.run(["git", "-C", repo, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
tree = subprocess.run(["git", "-C", repo, "rev-parse", "HEAD^{tree}"], capture_output=True, text=True).stdout.strip()
manifest = harness.parent / "development/r3_authoritative_runner_engineering" / "requirements_and_control_manifest" / "control_manifest.json"
mdig = hashlib.sha256(manifest.read_bytes()).hexdigest() if manifest.is_file() else None
mismatched = {}
if record.get("candidate_head") != head:
    mismatched["candidate_head"] = {"recorded": record.get("candidate_head"), "actual": head}
if record.get("candidate_tree") != tree:
    mismatched["candidate_tree"] = {"recorded": record.get("candidate_tree"), "actual": tree}
if record.get("control_manifest_sha256") != mdig:
    mismatched["control_manifest_sha256"] = {"recorded": record.get("control_manifest_sha256"), "actual": mdig}
if record.get("authority") != "CENTRAL_ENGINEERING_R4_AUTHORIZATION":
    mismatched["authority"] = {"recorded": record.get("authority"),
                               "actual": "CENTRAL_ENGINEERING_R4_AUTHORIZATION"}
if mismatched:
    refuse("AUTHORIZATION_RECORD_DOES_NOT_BIND_CANDIDATE",
           "the authorization record does not bind this candidate and manifest",
           mismatched=mismatched)
print("authorization record accepted")
PY
    AUTH_EXIT=$?
    [ "$AUTH_EXIT" -eq 0 ] || exit 69
fi

export PYTHONPATH="$HERE:${A7_PYLIB:-}"
export PYTHONDONTWRITEBYTECODE=1
export PYTHONUNBUFFERED=1
export A7_REPO_ROOT="$REPO_ROOT"
export A7_HARNESS_ROOT="$HERE"

exec python3 -m a7h.r3_cli --mode "$MODE" ${ASSIGNMENT:+--assignment "$ASSIGNMENT"}
