"""Residual B: real, control-specific content checks over evidence artifacts.

Presence and a digest prove only that *some* file exists and that nobody edited it afterwards. They
say nothing about whether the file supports the claim the control makes. Central measured the
accepted run at zero required evidence artifacts and zero control-specific artifact checks, so this
module makes a control's PASS depend on decidable facts inside the artifacts it names.

The evidence these checks read is a boundary journal: newline-delimited JSON records, each with a
``record`` type. Everything here is a pure function of parsed content plus the control's declared
expectations. No check can be satisfied by a status string, and no check infers a fact from a
sibling check having passed.
"""

from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path
from typing import Any, Callable, Iterable

# ---------------------------------------------------------------------------
# loading
# ---------------------------------------------------------------------------
def resolve_artifact(run_dir: Path, rel: str) -> Path | None:
    """The artifact path, or ``None`` when it escapes ``run_dir``.

    An artifact is only ever read from inside the run that claims it. A relative path such as
    ``../../other-run/controls.json`` would otherwise let a control borrow unrelated evidence.
    """
    if not rel:
        return None
    root = run_dir.resolve()
    candidate = (run_dir / rel).resolve()
    if candidate != root and root not in candidate.parents:
        return None
    return candidate


def load_records(path: Path) -> list[dict[str, Any]]:
    """Parse a journal: JSON Lines, or a single JSON array/object for non-journal artifacts."""
    text = path.read_text(encoding="utf-8")
    stripped = text.lstrip()
    if stripped.startswith("[") or stripped.startswith("{"):
        try:
            doc = json.loads(text)
        except json.JSONDecodeError:
            doc = None
        if isinstance(doc, list):
            return [r for r in doc if isinstance(r, dict)]
        if isinstance(doc, dict):
            # A wrapper object such as {"controls": [...]} is not a journal; treat it as one record
            # so field paths still resolve, and as a list when it wraps the records explicitly.
            for key in ("records", "controls", "rows", "entries"):
                if isinstance(doc.get(key), list):
                    return [r for r in doc[key] if isinstance(r, dict)]
            return [doc]
    records: list[dict[str, Any]] = []
    for line in text.splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        if isinstance(item, dict):
            records.append(item)
    return records


def _walk(obj: Any, path: str) -> Any:
    cur = obj
    for part in path.split(".") if path else []:
        if isinstance(cur, dict):
            cur = cur.get(part)
        elif isinstance(cur, list) and part.isdigit():
            idx = int(part)
            cur = cur[idx] if idx < len(cur) else None
        else:
            return None
    return cur


def select(records: Iterable[dict[str, Any]], spec: dict[str, Any]) -> list[dict[str, Any]]:
    """Records of the declared ``record_type``, optionally narrowed by a header equality filter."""
    kind = spec.get("record_type")
    rows = [r for r in records if kind is None or r.get("record") == kind]
    for field, want in (spec.get("where") or {}).items():
        rows = [r for r in rows if _walk(r, field) == want]
    return rows


# ---------------------------------------------------------------------------
# checks: each returns a list of problems; empty means the content supports the claim
# ---------------------------------------------------------------------------
def check_principal(doc: Any, spec: dict[str, Any]) -> list[str]:
    """The authenticated principal must be exactly the synthetic subject, by value."""
    rows = select(doc, spec)
    field = spec.get("field", "decision.trusted.trusted_principal")
    principals = [_walk(r, field) for r in rows]
    if not rows:
        return ["journal holds no record of the declared type"]
    problems = [f"record seq {r.get('seq')} carries no principal at {field}"
                for r in rows if _walk(r, field) in (None, "")]
    want = spec.get("expect")
    if want is not None:
        wrong = sorted({p for p in principals if p not in (None, "") and p != want})
        if wrong or not any(p == want for p in principals):
            problems.append(f"principal(s) {wrong or principals!r} != expected {want!r}")
    for prefix in spec.get("forbid_prefixes") or []:
        bad = sorted({p for p in principals if isinstance(p, str) and p.startswith(prefix)})
        if bad:
            problems.append(f"principal(s) {bad} have forbidden prefix {prefix!r}")
    return problems


def check_topic_identity(doc: Any, spec: dict[str, Any]) -> list[str]:
    """Originating and rewritten receiver topics must both be present and must differ.

    The defect this replaces: one ``topic`` field was read as both the source topic and the trusted
    receiver's topic, so a rewrite was indistinguishable from no rewrite. Both are now required, and
    equality between them is a failure rather than an unexamined coincidence.
    """
    rows = select(doc, spec)
    if not rows:
        return ["journal holds no record of the declared type"]
    origin_field = spec.get("origin_field", "decision.trusted.trusted_source_topic")
    receiver_field = spec.get("receiver_field", "observed.topic")
    problems: list[str] = []
    for r in rows:
        origin, receiver = _walk(r, origin_field), _walk(r, receiver_field)
        if not origin:
            problems.append(f"record seq {r.get('seq')} carries no originating topic")
        if not receiver:
            problems.append(f"record seq {r.get('seq')} carries no rewritten receiver topic")
        if origin and receiver and origin == receiver:
            problems.append(
                f"record seq {r.get('seq')} has one topic serving as both origin and receiver")
    want_origin, want_receiver = spec.get("expect_origin"), spec.get("expect_receiver")
    origins = {_walk(r, origin_field) for r in rows}
    receivers = {_walk(r, receiver_field) for r in rows}
    if want_origin is not None and origins != {want_origin}:
        problems.append(f"originating topics {sorted(map(str, origins))} != expected {want_origin!r}")
    if want_receiver is not None and receivers != {want_receiver}:
        problems.append(
            f"rewritten receiver topics {sorted(map(str, receivers))} != expected {want_receiver!r}")
    # The rewrite must actually move the topic into the trusted namespace.
    prefix = spec.get("expect_receiver_prefix")
    if prefix:
        stray = sorted({t for t in receivers if isinstance(t, str) and not t.startswith(prefix)})
        if stray:
            problems.append(f"receiver topic(s) {stray} are not under {prefix!r}")
    return problems


def check_payload_identity(doc: Any, spec: dict[str, Any]) -> list[str]:
    """Recompute the inner payload digest from the transported bytes and check it against the record.

    What is recomputable, and what is not. ``raw_b64`` holds the *inner* application payload - the
    boundary decodes the envelope before it records - so it authenticates ``raw_sha256`` and
    ``raw_len`` exactly. ``observed.payload_sha256`` and ``observed.payload_len`` describe the wire
    bytes as delivered, and those bytes are not retained: the journal records their digest but not
    the bytes themselves. Hashing the inner payload and comparing it with the wire digest therefore
    proves nothing, and this check is arranged so that it never appears to have done so.
    """
    rows = select(doc, spec)
    if not rows:
        return ["journal holds no record of the declared type"]
    b64_field = spec.get("b64_field", "raw_b64")
    sha_field = spec.get("sha_field", "raw_sha256")
    len_field = spec.get("len_field", "raw_len")
    wire_sha_field = spec.get("wire_sha_field", "observed.payload_sha256")
    wire_len_field = spec.get("wire_len_field", "observed.payload_len")
    want_sha, want_len = spec.get("expect_sha256"), spec.get("expect_length")
    problems: list[str] = []
    checked = 0
    for r in rows:
        seq = r.get("seq")
        b64 = _walk(r, b64_field)
        if not isinstance(b64, str) or not b64:
            problems.append(f"record seq {seq} carries no transported payload bytes")
            continue
        try:
            data = base64.b64decode(b64, validate=True)
        except Exception as exc:
            problems.append(f"record seq {seq} payload is not valid base64: {exc}")
            continue
        digest = hashlib.sha256(data).hexdigest()
        checked += 1
        declared_sha = _walk(r, sha_field)
        if declared_sha in (None, ""):
            problems.append(f"record seq {seq} declares no digest at {sha_field}")
        elif declared_sha != digest:
            problems.append(f"record seq {seq} {sha_field} {declared_sha!r} != recomputed {digest!r}")
        declared_len = _walk(r, len_field)
        if declared_len is None:
            problems.append(f"record seq {seq} declares no length at {len_field}")
        elif int(declared_len) != len(data):
            problems.append(f"record seq {seq} {len_field} {declared_len!r} != recomputed {len(data)}")
        # The wire digests are required to be present and well-formed, and are explicitly *not*
        # recomputed: the bytes they describe are not in the artifact.
        for field in (wire_sha_field, wire_len_field):
            value = _walk(r, field)
            if value in (None, "", {}):
                problems.append(
                    f"record seq {seq} records no wire observation at {field}; the delivered bytes "
                    f"are unattested")
        if want_sha is not None and digest != want_sha:
            problems.append(f"record seq {seq} payload digest {digest!r} != expected {want_sha!r}")
        if want_len is not None and len(data) != int(want_len):
            problems.append(f"record seq {seq} payload length {len(data)} != expected {want_len}")
    if not checked:
        problems.append("no payload was available to hash; the claim is unverified")
    return problems


#: What each check can and cannot establish, recorded with every verdict so a satisfied check is never
#: read as a stronger claim than it is.
CHECK_SCOPE = {
    "payload_identity":
        "inner payload bytes recomputed from raw_b64 and matched against raw_sha256/raw_len; the wire "
        "bytes and their observed.payload_sha256/len are not retained by the artifact and are NOT "
        "recomputed",
    "topic_identity":
        "originating and rewritten receiver topics read from the record and required to be present "
        "and distinct; the broker's rewrite itself is not re-executed",
    "principal": "principal read from the accepted trusted context in the record",
    "boundary_decision": "admission and stage read from the record's own decision",
    "journal_occurrence": "occurrences counted in the artifact; absence is only meaningful where the "
                          "journal was readable",
    "puback": "reason code read from the record, not captured from the wire by this check",
    "profile": "profile read from the record",
    "retention": "elapsed/limit relation read from the record",
    "reconnect": "session identities compared within the record",
}


def check_boundary_decision(doc: Any, spec: dict[str, Any]) -> list[str]:
    """A refusal must name the stage that produced it; a bare ``False`` explains nothing."""
    rows = select(doc, spec)
    if not rows:
        return ["journal holds no record of the declared type"]
    admitted_field = spec.get("admitted_field", "decision.admitted")
    stage_field = spec.get("stage_field", "decision.stage")
    want = spec.get("expect_admitted")
    want_stage = spec.get("expect_stage")
    problems: list[str] = []
    for r in rows:
        admitted = _walk(r, admitted_field)
        stage = _walk(r, stage_field)
        if admitted is None:
            problems.append(f"record seq {r.get('seq')} records no admission outcome")
            continue
        if want is not None and admitted is not want:
            problems.append(
                f"record seq {r.get('seq')} admitted {admitted!r} != expected {want!r}")
        if admitted is False and not stage:
            problems.append(
                f"record seq {r.get('seq')} refuses without an attributable boundary stage")
        if want_stage is not None and stage != want_stage:
            problems.append(f"record seq {r.get('seq')} stage {stage!r} != expected {want_stage!r}")
    return problems


def check_journal_occurrence(doc: Any, spec: dict[str, Any]) -> list[str]:
    """Count the records of the declared type and compare with the declared count.

    Zero is a legitimate expectation - "the receiver never saw it" - but only when the journal was
    readable and the absence was counted, so an unreadable or empty journal cannot silently satisfy
    a claim of absence.
    """
    rows = select(doc, spec)
    if not doc:
        return ["journal is empty; absence cannot be distinguished from a failed journal"]
    want = spec.get("expect_count")
    if want is not None and len(rows) != int(want):
        return [f"journal holds {len(rows)} record(s) of the declared type, expected {want}"]
    if spec.get("expect_nonempty") and not rows:
        return ["journal holds no record of the declared type"]
    return []


def check_puback(doc: Any, spec: dict[str, Any]) -> list[str]:
    """The PUBACK reason code must be the one the claim depends on.

    135 is an authorization refusal, 16 is "no matching subscribers", and 0 is broker acceptance of
    the publish. Treating any of them as interchangeable is exactly the mistake this keeps visible.
    """
    rows = select(doc, spec)
    if not rows:
        return ["journal holds no record of the declared type"]
    field = spec.get("field", "puback_reason_code")
    want = spec.get("expect")
    forbidden = set(spec.get("forbid") or [])
    problems: list[str] = []
    codes = []
    for r in rows:
        code = _walk(r, field)
        if code is None:
            problems.append(f"record seq {r.get('seq')} carries no PUBACK reason code")
            continue
        codes.append(code)
        if want is not None and int(code) != int(want):
            problems.append(f"record seq {r.get('seq')} PUBACK {code!r} != expected {want!r}")
        if int(code) in forbidden:
            problems.append(f"record seq {r.get('seq')} PUBACK {code!r} is forbidden here")
    if want is not None and not codes:
        problems.append("no PUBACK reason code was available to check")
    return problems


def check_profile(doc: Any, spec: dict[str, Any]) -> list[str]:
    rows = select(doc, spec)
    if not rows:
        return ["journal holds no record of the declared type"]
    field = spec.get("field", "mode")
    want = spec.get("expect")
    values = {_walk(r, field) for r in rows}
    problems = [f"record seq {r.get('seq')} carries no profile at {field}"
                for r in rows if _walk(r, field) in (None, "")]
    if want is not None and values != {want}:
        problems.append(f"profiles {sorted(map(str, values))} != expected {want!r}")
    return problems


def check_retention(doc: Any, spec: dict[str, Any]) -> list[str]:
    """Retention must be an elapsed/limit relation, not a boolean someone asserted."""
    rows = select(doc, spec)
    if not rows:
        return ["journal holds no record of the declared type"]
    elapsed_field = spec.get("elapsed_field", "elapsed_s")
    limit_field = spec.get("limit_field", "limit_s")
    want_expired = spec.get("expect_expired")
    problems: list[str] = []
    for r in rows:
        elapsed, limit = _walk(r, elapsed_field), _walk(r, limit_field)
        if not isinstance(elapsed, (int, float)) or not isinstance(limit, (int, float)):
            problems.append(f"record seq {r.get('seq')} carries no comparable elapsed/limit values")
            continue
        if want_expired is not None and (elapsed > limit) is not want_expired:
            problems.append(
                f"record seq {r.get('seq')} elapsed={elapsed} limit={limit} does not express "
                f"expired={want_expired}")
    return problems


def check_reconnect(doc: Any, spec: dict[str, Any]) -> list[str]:
    """Reconnection must be evidenced by distinct session identities, not by a counter alone."""
    rows = select(doc, spec)
    if not rows:
        return ["journal holds no record of the declared type"]
    field = spec.get("field", "decision.trusted.trusted_session_id")
    ids = [_walk(r, field) for r in rows]
    problems = [f"record seq {r.get('seq')} carries no session identity"
                for r in rows if _walk(r, field) in (None, "")]
    want = spec.get("expect_distinct")
    if want is not None and len({i for i in ids if i}) != int(want):
        problems.append(
            f"distinct session identities {len({i for i in ids if i})} != expected {want}")
    return problems


CHECKS: dict[str, Callable[[Any, dict[str, Any]], list[str]]] = {
    "principal": check_principal,
    "topic_identity": check_topic_identity,
    "payload_identity": check_payload_identity,
    "boundary_decision": check_boundary_decision,
    "journal_occurrence": check_journal_occurrence,
    "puback": check_puback,
    "profile": check_profile,
    "retention": check_retention,
    "reconnect": check_reconnect,
}


def run_artifact_checks(run_dir: Path, rel: str,
                        checks: list[dict[str, Any]]) -> tuple[list[str], list[str]]:
    """Apply ``checks`` to one artifact. Returns ``(problems, unknown_check_names)``.

    An unknown check name is a problem, never a skip: a typo in the manifest must not quietly reduce
    a control's evidence to nothing.
    """
    path = resolve_artifact(run_dir, rel)
    if path is None:
        return ["artifact path escapes the run directory"], []
    if not path.is_file():
        return ["artifact is absent"], []
    try:
        records = load_records(path)
    except Exception as exc:  # a required artifact that cannot be parsed is not evidence
        return [f"artifact is not readable as records: {type(exc).__name__}: {exc}"], []
    problems: list[str] = []
    unknown: list[str] = []
    for spec in checks:
        name = spec.get("check")
        fn = CHECKS.get(name)
        if fn is None:
            unknown.append(str(name))
            continue
        problems.extend(f"{name}: {p}" for p in fn(records, spec))
    return problems, unknown
