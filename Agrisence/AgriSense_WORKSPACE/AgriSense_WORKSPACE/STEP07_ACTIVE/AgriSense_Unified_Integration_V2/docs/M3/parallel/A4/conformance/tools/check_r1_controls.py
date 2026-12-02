#!/usr/bin/env python3
"""
A4-R1 anti-regression controls: gate-history truthfulness (R01) and B4
classification (R06). STATIC, offline, stdlib-only. Deterministic: no
timestamps, no randomness, no network. All mutation probes run on
lane-private temp copies — the real tree is only ever read.

Categories covered here:
  R01 — rejection of false acceptance statements:
        * "S3 accepted historically at R12"
        * "S4 accepted in isolation at baseline" WITHOUT an accompanying
          NOT-integrated qualification
        * "S5 accepted" without PENDING/dependency qualification
        * A3 preparation acceptance presented as baseline integration
        * wrong A3 SHA literals (transcription errors corrected at R1)
        * inverted S5 prerequisite phrasing (corrected at R1)
        * wrong S3/S4 prerequisite SUBJECTS (C03, A4-FINAL-BOUNDED-PATCH:
          the V4 §6.1 gate table defines S3 = irrigation moisture/method,
          calibrated flow, Rule4, simulation, dose/state, ventilation and
          dual-window/weather/position contracts; S4 = disease model and
          image preprocessing contracts, active crop/version routing,
          label/confidence scale, selective fusion, Rule5 guidance)
    and positive verification of the corrected gate-history wording in
    COORDINATION_PACKET.txt (exact A2/A3 identities + pending marks +
    corrected S3/S4 prerequisite subjects).
  R06 — rejection of B4-as-approved-HTTP-endpoint-or-gateway statements:
        * "B4 HTTP/MQTT/HTTPS endpoint" assertions outside negation
        * "B4 gateway" assertions outside negation
        * invented B4 endpoint name/path detection
    and positive verification that the PLANNED B4 interface records carry
    the proposed in-process isolated-simulation status with explicit
    non-authorizations.

Run:  python3 check_r1_controls.py <a4_dir> <backend_root>
Exit: 0 = all controls PASS and baseline statements compliant;
      1 = any control fails or a prohibited statement is found.
"""
from __future__ import annotations

import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

SIG_S3_FALSE = "R01_S3_FALSE_ACCEPTANCE"
SIG_S4_FALSE = "R01_S4_FALSE_ACCEPTANCE"
SIG_S5_FALSE = "R01_S5_FALSE_ACCEPTANCE"
SIG_A3_FALSE = "R01_A3_PREPARATION_AS_INTEGRATION"
SIG_HISTORY_MISSING = "R01_GATE_HISTORY_WORDING_MISSING"
SIG_B4_HTTP = "R06_B4_HTTP_SURFACE_CLAIM"
SIG_B4_GATEWAY = "R06_B4_GATEWAY_CLAIM"
SIG_B4_INVENTED_PATH = "R06_B4_INVENTED_ENDPOINT_NAME"
SIG_B4_PROPOSED_MISSING = "R06_B4_PROPOSED_STATUS_MISSING"

NEGATORS = ("not ", "no ", "never ", "pending", "unaccepted", "cannot", "must not",
            "does not", "do not", "isn't", "aren't", "instead of", "before",
            "not_an", "remains ")

# (pattern, signature, note)
FORBIDDEN_S3 = [
    (r"S3 accepted historically at R12", SIG_S3_FALSE,
     "S3 was PARTIAL at R12 (A1 active, not finally accepted)"),
    (r"R12 baseline (?:includes|accepted) S3\b", SIG_S3_FALSE,
     "S3 acceptance at baseline is not a recorded fact"),
]
FORBIDDEN_S4 = [
    (r"S4 accepted in isolation for disease at baseline", SIG_S4_FALSE,
     "the isolated A2 candidate is accepted/frozen but NOT integrated; "
     "integrated S4 acceptance is pending"),
    (r"S4 (?:was |is )?accepted (?:at |in the )?baseline(?!.*not integrated)", SIG_S4_FALSE,
     "bare 'S4 accepted at baseline' without the NOT-integrated qualification"),
    (r"S4 accepted in isolation at baseline(?!.*not integrated)", SIG_S4_FALSE,
     "'accepted in isolation at baseline' must carry the NOT-integrated qualification"),
]
FORBIDDEN_S5 = [
    # 'S5 ... accepted' claims that are NOT immediately qualified by
    # UNACCEPTED/NOT accepted/PENDING/record/dependency within the line.
    # Quoted handoff-gate conditionals ("'S5 accepted, owner authorizes B4'")
    # are gate CRITERIA, not acceptance claims, and are not flagged.
    (r"S5[^\n'\"“”]{0,40}?accepted\b(?!\s*(?:record|is|remains|—|-|, owner))"
     r"(?![^\n]*\b(?:UNACCEPTED|unaccepted|NOT accepted|not accepted|PENDING|pending)\b)",
     SIG_S5_FALSE, "S5 is unaccepted; its prerequisites (S3/S4) precede S5 acceptance"),
]
FORBIDDEN_A3 = [
    (r"A3 (?:lane )?(?:runtime verification )?(?:was |is )?accepted (?:at |in the )?baseline",
     SIG_A3_FALSE, "A3 acceptance is preparatory runtime verification, not baseline integration"),
    (r"697f140e[0-9a-f]* .{0,120}integrated into the (?:immutable )?(?:R12 )?baseline(?!.*not)",
     SIG_A3_FALSE, "the A3 preparation acceptance must never be presented as baseline integration"),
]
FORBIDDEN_B4 = [
    (r"B4 (?:is |being )?(?:an? )?(?:approved )?(?:HTTP|REST|network) (?:ingestion )?(?:endpoint|surface|ingress)"
     r"(?![^.]*\bnot\b)", SIG_B4_HTTP,
     "B4 does NOT authorize an HTTP/network surface"),
    (r"(?:production|live) (?:HTTP )?ingestion endpoint (?:for|of) B4", SIG_B4_HTTP,
     "B4 has no production HTTP endpoint"),
    (r"B4 (?:is |provides? )?(?:an? )?(?:MQTT|HTTPS) (?:broker|server|endpoint|deployment)",
     SIG_B4_HTTP, "MQTT/HTTPS deployment of B4 is not authorized"),
    (r"B4 (?:is |acts? as |provides? )?(?:the )?(?:live )?(?:network )?gateway", SIG_B4_GATEWAY,
     "B4 is not a live network gateway; F04 owns transport"),
]
# invented B4 endpoint: any URL-ish literal claimed as a B4 surface
B4_PATH_LIKE = re.compile(r"/api/[a-z0-9/_-]*b4|/b4/|b4-ingest")

REQUIRED_PACKET_STATEMENTS = [
    ("71a9df1fabd70e75d938c0ddedcd270b30f7605c",
     "A2 accepted executable identity must appear in the corrected gate history"),
    ("73075c2952d1fc4d42a82735e09a883f5443d150",
     "A2 frozen evidence identity must appear in the corrected gate history"),
    ("697f140e8cdc3cb4715f5704aedce6ba84b636c0",
     "A3 accepted executable identity (A3 closeout TESTED_EXECUTABLE) must appear "
     "verbatim in the corrected gate history — the earlier 697f140ee5373f5e… variant "
     "was a transcription error and must never reappear"),
    ("2c3c4775ab28e1618abb72a4ef64d7e4c1db76c4",
     "A3 frozen evidence identity must appear verbatim in the corrected gate history — "
     "the earlier 2c3c47756845027a… variant was a transcription error and must never "
     "reappear"),
    ("NOT integrated into the immutable R12 baseline",
     "the NOT-integrated qualification for the A2 candidate must be explicit"),
    ("integrated S4 acceptance remains PENDING",
     "integrated S4 acceptance must be marked pending"),
    ("integrated runtime verification remains PENDING",
     "A3 integrated runtime verification must be marked pending"),
    ("S5 consolidated compatibility is UNACCEPTED",
     "S5 must be recorded as unaccepted"),
    ("S3 irrigation moisture/method",
     "the corrected S3 prerequisite SUBJECT must be present (V4 §6.1 gate table: "
     "irrigation moisture/method, calibrated flow, Rule4, simulation, dose/state, "
     "ventilation and dual-window/weather/position contracts) — the earlier "
     "'durable telemetry persistence' subject was wrong and must never reappear"),
    ("S4 disease model and image preprocessing contracts",
     "the corrected S4 prerequisite SUBJECT must be present (V4 §6.1 gate table: "
     "disease model and image preprocessing contracts, active crop/version routing, "
     "label/confidence scale, selective fusion, Rule5 guidance) — the earlier "
     "'trusted device authentication' subject was wrong and must never reappear"),
    ("precede S5 acceptance",
     "the prerequisite DIRECTION must be explicit: the S3/S4 prerequisite subjects "
     "(V4 §6.1 gate-table meanings: S3 irrigation/Rule4/simulation/ventilation "
     "contracts; S4 disease model + image preprocessing contracts) precede S5 "
     "acceptance (S3 → S4 → S5 → owner authorization → B4 execution) — the inverted "
     "'S5 is dependency-gated on' phrasing was a closeout correction and must never "
     "reappear"),
    ("A4 authorizes no B4 production or simulation ingress",
     "the B4 non-authorization must be present"),
]

# F01 anti-regression signatures
SIG_WRONG_SHA = "R01_WRONG_A3_SHA"
SIG_INVERTED_S5 = "R01_INVERTED_S5_PREREQUISITE"
# C03 (A4-FINAL-BOUNDED-PATCH) anti-regression signature
SIG_WRONG_S3S4 = "R01_WRONG_S3S4_SUBJECT"

# Exact wrong A3 SHA literals (transcription errors corrected in the A4-R1
# closeout). They must not appear in ANY current lane artifact; preserved
# historical evidence under evidence/ is exempt from the scan (superseded
# statements there carry superseding attribution).
WRONG_A3_SHA_LITERALS = (
    "697f140ee5373f5e6c698a5244b5509149419c2c",
    "2c3c47756845027a21730c81525746281d1e8461",
)
# The inverted prerequisite phrasing: S5 recorded as "dependency-gated on"
# its prerequisites. Correct direction: prerequisites precede S5 acceptance.
INVERTED_S5_PHRASES = (
    "dependency-gated on durable telemetry persistence",
)
# Exact wrong S3/S4 prerequisite SUBJECT phrases (C03, A4-FINAL-BOUNDED-PATCH):
# the earlier gate history misattributed the S3/S4 prerequisite subjects. The
# V4 §6.1 gate table defines S3 = irrigation moisture/method, calibrated flow,
# Rule4, simulation, dose/state, ventilation and dual-window/weather/position
# contracts; S4 = disease model and image preprocessing contracts, active
# crop/version routing, input MIME/decode/dimensions/RGB transforms,
# label/confidence scale, selective fusion, Rule5 guidance. The wrong subjects
# must not appear in ANY current lane artifact (this file carries them as
# probe data and is SELF_EXEMPT); preserved historical evidence under
# evidence/ is exempt from the scan (superseded statements there carry
# superseding attribution).
WRONG_S3S4_SUBJECT_PHRASES = (
    "S3 durable telemetry persistence",
    "S4 trusted device authentication",
)


def _negated_around(text: str, start: int, end: int) -> bool:
    lo = max(0, start - 160)
    hi = min(len(text), end + 160)
    window = text[lo:hi].lower()
    return any(n in window for n in NEGATORS)


# Files whose CONTENT is prohibited-statement probe data (the control's own
# pattern/fixture strings). They are exempt from the baseline scan and are
# instead exercised through the detection controls; exempting them never
# exempts a lane artifact.
SELF_EXEMPT = {"conformance/tools/check_r1_controls.py"}


def scan_text(text: str, patterns: list[tuple[str, str, str]], rel: str = "") -> list[str]:
    fails = []
    if rel in SELF_EXEMPT:
        return fails
    for pattern, sig, note in patterns:
        for m in re.finditer(pattern, text):
            if not _negated_around(text, m.start(), m.end()):
                fails.append(f"{sig}: {m.group(0)!r} — {note}")
    return fails


def scan_tree(a4: Path, patterns: list[tuple[str, str, str]], skip_dirs: set[str]) -> list[str]:
    """Scan every text artifact in the lane EXCEPT preserved historical
    evidence (frozen V3/V4 quotes and historical logs may legitimately
    contain superseded statements; they carry superseding attribution)."""
    fails = []
    for p in sorted(a4.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(a4)
        if rel.parts and rel.parts[0] in skip_dirs:
            continue
        if p.suffix not in (".md", ".json", ".txt", ".py", ".js", ".cjs", ".html", ".css"):
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for f in scan_text(text, patterns, rel=str(rel).replace("\\", "/")):
            fails.append(f"{rel}: {f}")
    return fails


def packet_positive_check(a4: Path) -> list[str]:
    fails = []
    text = (a4 / "COORDINATION_PACKET.txt").read_text(encoding="utf-8")
    for needle, why in REQUIRED_PACKET_STATEMENTS:
        if needle not in text:
            fails.append(f"{SIG_HISTORY_MISSING}: COORDINATION_PACKET.txt lacks {needle!r} — {why}")
    return fails


def wrong_sha_and_direction_scan_tree(a4: Path, skip_dirs: set[str]) -> list[str]:
    """F01 anti-regression: the corrected A3 identities must be the ONLY A3 SHA
    literals anywhere in current lane artifacts, and the prerequisite direction
    must read 'prerequisites precede S5 acceptance' — never the inverted
    'S5 is dependency-gated on …' phrasing. Scans the same tree surface as
    scan_tree (evidence/ exempt; this file exempt from phrase probes since the
    literals are probe data here)."""
    fails = []
    for p in sorted(a4.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(a4)
        rel_s = str(rel).replace("\\", "/")
        if rel.parts and rel.parts[0] in skip_dirs:
            continue
        if rel_s in SELF_EXEMPT:
            continue
        if p.suffix not in (".md", ".json", ".txt", ".py", ".js", ".cjs", ".html", ".css"):
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for bad in WRONG_A3_SHA_LITERALS:
            if bad in text:
                fails.append(f"{SIG_WRONG_SHA}: {rel_s} contains wrong A3 SHA literal {bad[:16]}… "
                             f"— corrected identities are 697f140e8cdc3cb4… / 2c3c4775ab28e161…")
        for phrase in INVERTED_S5_PHRASES:
            if phrase in text:
                fails.append(f"{SIG_INVERTED_S5}: {rel_s} contains inverted prerequisite phrasing "
                             f"{phrase!r} — correct direction: S3/S4 prerequisites precede S5 acceptance")
        for bad in WRONG_S3S4_SUBJECT_PHRASES:
            if bad in text:
                fails.append(f"{SIG_WRONG_S3S4}: {rel_s} contains wrong S3/S4 prerequisite "
                             f"subject {bad!r} — corrected subjects are the V4 §6.1 gate-table "
                             "meanings (S3 irrigation/Rule4/simulation/ventilation contracts; "
                             "S4 disease model + image preprocessing contracts)")
    return fails


def b4_interface_records_check(a4: Path) -> list[str]:
    fails = []
    inv = json.loads((a4 / "interface-inventory.json").read_text(encoding="utf-8"))
    planned = inv.get("planned_interfaces", inv.get("planned", []))
    if isinstance(inv, dict):
        for key in inv:
            if isinstance(inv[key], list) and inv[key] and isinstance(inv[key][0], dict):
                for rec in inv[key]:
                    if "B4" in str(rec.get("name", "")) and rec.get("status") == "PLANNED":
                        blob = json.dumps(rec).lower()
                        if "in-process" not in blob or "isolated simulation" not in blob:
                            fails.append(f"{SIG_B4_PROPOSED_MISSING}: interface-inventory.json B4 PLANNED record "
                                         "lacks the proposed in-process isolated-simulation classification")
                        if "does not authorize" not in blob:
                            fails.append(f"{SIG_B4_PROPOSED_MISSING}: B4 PLANNED record lacks explicit "
                                         "non-authorizations (production HTTP endpoint / gateway / MQTT / "
                                         "HTTPS / hardware / credentials)")
                        for m in B4_PATH_LIKE.finditer(json.dumps(rec)):
                            fails.append(f"{SIG_B4_INVENTED_PATH}: invented B4 endpoint literal {m.group(0)!r} "
                                         "in the PLANNED record — no B4 endpoint name/path may be invented")
    matrix = json.loads((a4 / "interface-status-matrix.json").read_text(encoding="utf-8"))
    rows = matrix.get("matrix", matrix.get("rows", []))
    for row in rows:
        if "B4" in str(row.get("route_id", row.get("id", ""))):
            status = row.get("status")
            if status != "PLANNED":
                fails.append(f"{SIG_B4_PROPOSED_MISSING}: matrix B4 row status is {status!r}, must be PLANNED")
            if row.get("method") is not None or row.get("path") is not None:
                fails.append(f"{SIG_B4_INVENTED_PATH}: matrix B4 row claims an HTTP surface "
                             "(method/path must be null for a planned non-HTTP service)")
    return fails


def run_control(fn) -> tuple[bool, str]:
    try:
        fn()
        return True, ""
    except ControlFailure as e:
        return False, str(e)


class ControlFailure(Exception):
    pass


def expect_detected(patterns: list[tuple[str, str, str]], text: str, want_sig: str) -> None:
    fails = scan_text(text, patterns)
    if not any(f.startswith(want_sig) for f in fails):
        raise ControlFailure(f"{want_sig} NOT raised for probe text")


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    a4 = Path(argv[1]).resolve()
    backend = Path(argv[2]).resolve()
    # preserved historical evidence (frozen quotes) is exempt; A5-CP01 appends
    # the A5 lane evidence directory (candidate transcripts re-quote historical
    # statements verbatim, exactly like evidence/)
    skip_dirs = {"evidence", "a5-evidence"}

    # --- baseline scans (must be COMPLIANT) ---
    baseline_fails = (
        scan_tree(a4, FORBIDDEN_S3, skip_dirs)
        + scan_tree(a4, FORBIDDEN_S4, skip_dirs)
        + scan_tree(a4, FORBIDDEN_S5, skip_dirs)
        + scan_tree(a4, FORBIDDEN_A3, skip_dirs)
        + scan_tree(a4, FORBIDDEN_B4, skip_dirs)
        + packet_positive_check(a4)
        + b4_interface_records_check(a4)
        + wrong_sha_and_direction_scan_tree(a4, skip_dirs)
    )

    controls: list[tuple[str, str, callable]] = [
        ("Z01 false S3 acceptance statement detected",
         SIG_S3_FALSE,
         lambda: expect_detected(FORBIDDEN_S3, "S3 accepted historically at R12 baseline, integrated.",
                                 SIG_S3_FALSE)),
        ("false S4 baseline acceptance statement detected",
         SIG_S4_FALSE,
         lambda: expect_detected(FORBIDDEN_S4, "S4 accepted in isolation at baseline for disease.",
                                 SIG_S4_FALSE)),
        ("false S5 acceptance statement detected",
         SIG_S5_FALSE,
         lambda: expect_detected(FORBIDDEN_S5, "S5 is accepted; B4 may proceed.",
                                 SIG_S5_FALSE)),
        ("A3 preparation-as-integration statement detected",
         SIG_A3_FALSE,
         lambda: expect_detected(FORBIDDEN_A3,
                                 "A3 was accepted at baseline; the lane is integrated into R12.",
                                 SIG_A3_FALSE)),
        ("B4 HTTP endpoint claim detected",
         SIG_B4_HTTP,
         lambda: expect_detected(FORBIDDEN_B4,
                                 "B4 is an HTTP ingestion endpoint on port 8000.",
                                 SIG_B4_HTTP)),
        ("B4 gateway claim detected",
         SIG_B4_GATEWAY,
         lambda: expect_detected(FORBIDDEN_B4,
                                 "B4 is the live network gateway for telemetry.",
                                 SIG_B4_GATEWAY)),
        ("invented B4 endpoint path detected",
         SIG_B4_INVENTED_PATH,
         expect_invented_path),
        ("negated/qualified statements NOT flagged (no false positives)",
         "NO_FALSE_POSITIVE",
         lambda: expect_no_flag(
             "B4 does NOT authorize a production HTTP ingestion endpoint; S4 remains integrated-pending; "
             "S5 is unaccepted; the A3 lane is accepted in preparation, not integrated.")),
        ("handoff-gate conditional phrasing (quoted gate criterion) not flagged",
         "NO_FALSE_POSITIVE",
         lambda: expect_no_flag(
             "Execution gate (handoff): 'S5 accepted, owner authorizes B4'. S5 is currently UNACCEPTED.")),
        ("packet gate-history wording present with exact identities",
         SIG_HISTORY_MISSING,
         lambda: require_empty(packet_positive_check(a4), "packet wording check failed")),
        ("B4 PLANNED interface records carry proposed in-process classification",
         SIG_B4_PROPOSED_MISSING,
         lambda: require_empty(b4_interface_records_check(a4), "B4 record check failed")),
        ("baseline scans compliant (no prohibited statements in lane artifacts)",
         "BASELINE_COMPLIANT",
         lambda: require_empty(baseline_fails,
                               "baseline scan failures: " + "; ".join(baseline_fails[:5]))),
        ("temp-copy mutation: tampered packet fails positive check",
         SIG_HISTORY_MISSING,
         lambda: tampered_packet_control(a4, backend)),
        ("wrong A3 SHA literal detected on temp copy (F01)",
         SIG_WRONG_SHA,
         lambda: wrong_sha_control(a4, skip_dirs, WRONG_A3_SHA_LITERALS[0], SIG_WRONG_SHA)),
        ("inverted S5 prerequisite phrasing detected on temp copy (F01)",
         SIG_INVERTED_S5,
         lambda: wrong_sha_control(a4, skip_dirs, INVERTED_S5_PHRASES[0], SIG_INVERTED_S5)),
        ("wrong S3/S4 prerequisite subject detected on temp copy (C03)",
         SIG_WRONG_S3S4,
         lambda: wrong_sha_control(a4, skip_dirs, WRONG_S3S4_SUBJECT_PHRASES[0], SIG_WRONG_S3S4)),
        ("wrong S3/S4 prerequisite subject (second literal) detected on temp copy (C03)",
         SIG_WRONG_S3S4,
         lambda: wrong_sha_control(a4, skip_dirs, WRONG_S3S4_SUBJECT_PHRASES[1], SIG_WRONG_S3S4)),
        ("corrected A3 SHA literals pass the wrong-SHA scanner (non-vacuity)",
         "NO_FALSE_POSITIVE",
         lambda: expect_no_wrong_sha_hit(
             "accepted executable 697f140e8cdc3cb4715f5704aedce6ba84b636c0, frozen evidence HEAD "
             "2c3c4775ab28e1618abb72a4ef64d7e4c1db76c4; prerequisites precede S5 acceptance")),
        ("corrected S3/S4 subjects pass the subject scanner (non-vacuity)",
         "NO_FALSE_POSITIVE",
         lambda: expect_no_wrong_sha_hit(
             "V4 §6.1 gate table: S3 irrigation moisture/method, calibrated flow, Rule4, "
             "simulation, dose/state, ventilation and dual-window/weather/position contracts; "
             "S4 disease model and image preprocessing contracts, active crop/version routing, "
             "label/confidence scale, selective fusion, Rule5 guidance precede S5 acceptance")),
    ]

    passed = 0
    for name, sig, fn in controls:
        ok, detail = run_control(fn)
        passed += ok
        mark = "PASS" if ok else "FAIL"
        print(f"  [{mark}] {name}" + (f" — {detail}" if detail else ""))
    total = len(controls)
    print(f"R1 anti-regression controls: {passed}/{total} passed; baseline failures: {len(baseline_fails)}")
    for f in baseline_fails[:20]:
        print(f"  FAIL: {f}")
    return 0 if passed == total and not baseline_fails else 1


def expect_invented_path() -> None:
    text = 'The B4 HTTP endpoint is /api/v1/b4/ingest (f01-msg/3.0).'
    found = [m.group(0) for m in B4_PATH_LIKE.finditer(text)]
    if not found:
        raise ControlFailure(f"{SIG_B4_INVENTED_PATH} NOT raised for probe text")
    for f in scan_text(text, FORBIDDEN_B4):
        if not f.startswith(SIG_B4_HTTP):
            raise ControlFailure(f"unexpected signature {f}")


def expect_no_flag(text: str) -> None:
    for patterns in (FORBIDDEN_S3, FORBIDDEN_S4, FORBIDDEN_S5, FORBIDDEN_A3, FORBIDDEN_B4):
        fails = scan_text(text, patterns)
        if fails:
            raise ControlFailure(f"false positive on qualified text: {fails[0]}")


def require_empty(fails: list[str], msg: str) -> None:
    if fails:
        raise ControlFailure(msg)


def tampered_packet_control(a4: Path, backend: Path) -> None:
    """On a temp copy, remove the corrected identities from the packet; the
    positive check must then fail (the control is not vacuous)."""
    with tempfile.TemporaryDirectory(prefix="a4-r1-tamper-") as td:
        copy = Path(td) / "A4"
        shutil.copytree(a4, copy)
        packet = copy / "COORDINATION_PACKET.txt"
        text = packet.read_text(encoding="utf-8")
        packet.write_text(text.replace("71a9df1fabd70e75d938c0ddedcd270b30f7605c",
                                       "0" * 40), encoding="utf-8")
        fails = packet_positive_check(copy)
        if not fails:
            raise ControlFailure(f"{SIG_HISTORY_MISSING} NOT raised on tampered packet copy")


def wrong_sha_control(a4: Path, skip_dirs: set[str], literal: str, want_sig: str) -> None:
    """F01 non-vacuity: inject a wrong literal into a temp copy of a current
    lane artifact; the wrong-SHA/direction scanner must raise the anchored
    signature (the control is not vacuous)."""
    with tempfile.TemporaryDirectory(prefix="a4-r1-f01-") as td:
        copy = Path(td) / "A4"
        shutil.copytree(a4, copy)
        victim = copy / "future-design" / "WP-05-f05-iot-integration-acceptance.md"
        if not victim.is_file():
            victim = copy / "COORDINATION_PACKET.txt"
        text = victim.read_text(encoding="utf-8")
        victim.write_text(text + "\n" + literal + "\n", encoding="utf-8")
        fails = wrong_sha_and_direction_scan_tree(copy, skip_dirs)
        if not any(f.startswith(want_sig) for f in fails):
            raise ControlFailure(f"{want_sig} NOT raised after injecting {literal[:16]}… into temp copy")


def expect_no_wrong_sha_hit(text: str) -> None:
    """The corrected literals must NOT trip the wrong-SHA/inverted scanner."""
    with tempfile.TemporaryDirectory(prefix="a4-r1-f01-ok-") as td:
        copy = Path(td) / "A4"
        copy.mkdir(parents=True)
        (copy / "COORDINATION_PACKET.txt").write_text(text, encoding="utf-8")
        fails = wrong_sha_and_direction_scan_tree(copy, {"evidence"})
        if fails:
            raise ControlFailure(f"false positive on corrected wording: {fails[0]}")


if __name__ == "__main__":
    sys.exit(main(sys.argv))