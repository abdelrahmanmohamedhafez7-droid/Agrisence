# A4 Integration Preparation Report — AgriSense AI V1

Lane: **A4 — backend-facing integration preparation** (independent executor).
Baseline: `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d` (`parallel/integration-preparation`).
Execution branch: `arena/ab4efc72-agrisence`. Report date: 2026-12-02 (UTC).
All work is confined to `docs/M3/parallel/A4/` (PATH_OWNERSHIP enforced; see
`path-ownership-manifest.txt` and `conformance/run_all_checks.py` suite P7).

## Mandatory status markers

| Marker | Value |
|---|---|
| FLUTTER_PACKAGE_DRAFT | `packages/flutter/` is a DRAFT offline contract package — not a production client, no Dart code, no live backend |
| EMBEDDED_PACKAGE_DRAFT | `packages/embedded/` is a DRAFT offline protocol package — reference reuse only, no firmware, no pins |
| OPENAPI_ACTUAL_OR_STATIC | **STATIC** — `OPENAPI_STATUS=STATIC_INVENTORY_ONLY`; no isolated supported FastAPI runtime existed in the sandbox; no OpenAPI document was generated or claimed |
| GUI_PROTOTYPE_FIXTURE_ONLY | `gui-prototype/` is an isolated static HTML/CSS/JS prototype over lane-local fixtures; zero network I/O; framework/location approval (V4 §7.3 / M4-B05) still pending owner |
| F01_REFERENCE_CONFORMANCE | Accepted F01 reference conformance re-verified at this baseline: python rfc8785 vectors 108/108 + digest 69/69 + probes 9/9; node JCS verifiers v1 47/7, v2 51/3 (pinned cyberphone canonicalizer, no second canonicalization authority) |
| FUTURE_DESIGN_CROSSWALK | `future-design/` — 12 work packages × 14 sections, 69 hash-verified baseline citations, deterministic rebuild |
| LIVE_ENDPOINT_STATUS | No live endpoint was probed or claimed. 61 R12 routes are STATIC_SOURCE_IDENTIFIED only; 12 PLANNED and 5 BLOCKED capabilities recorded; no fake live endpoints anywhere in lane artifacts |
| PENDING_EXTERNAL_CLIENTS | Flutter and ESP32-CAM client integration PENDING (external sources unavailable to this lane); nothing claimed as interoperability-tested |
| PENDING_SHARED_CONTRACT_FREEZE | Shared contract freeze PENDING — no accepted-contract change was implemented here; `shared-change-requests.md` currently records NONE genuine |
| EXACT_SOURCE_SHA | `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d`; frozen plans verified: V3 `46d4a1d4…`, V4 `61d2ec02…` |
| PATH_OWNERSHIP | PASS — every changed/added path is under the lane prefix; 25 protected dependency blobs verified unchanged via `git hash-object` against A4-01 recorded fingerprints |
| NO_DOWNSTREAM_IMPLEMENTATION | No B4/F02-C/F03/F04/F05/M3-G/M5 code exists in this lane; `future-design/` contains plans only |
| PHYSICAL_ACTUATION | `NOT_AUTHORIZED` — enforced by checker forbidden-claim scans (negative control N8 proves detection) |
| MERGE | `NOT_AUTHORIZED` — no lane merge/tag/release declaration is made or implied |

## Dispositions (A4-CP00 … A4-06)

### A4-CP00 — read-only entry verification: CLOSED
HEAD==baseline verified at entry; V3/V4 frozen-plan SHA-256 verified; branch identity
confirmed (`arena/ab4efc72-agrisence` from `d57dfd05…`). Evidence: `evidence/a4-cp00/`.

### A4-01 — authoritative backend interface inventory: CLOSED
`interface-inventory.json` / `interface-inventory.md` / `interface-status-matrix.json`
(61 routes × per-route fields: method, path, entrypoint file, decorator line, handler
symbol, request/response models, status + evidence_status kept separate), plus
12 PLANNED and 5 BLOCKED capability records, 11 reference assets, 25 shared-dependency
git-blob fingerprints. Static AST-style discovery (`extract_route_inventory.py`) +
manual reconciliation. Route-to-source cross-check is re-executable by the A4-06 runner
(P1: every route's static path segments must literally occur in its entrypoint source;
api_version must cite the app's actual declared FastAPI version).
`OPENAPI_STATUS=STATIC_INVENTORY_ONLY` — rationale recorded in the inventory manifest.

### A4-02 — Flutter integration package: CLOSED (DRAFT)
`packages/flutter/` (77 files: PACKAGE_MANIFEST.json plus the 76 artifacts it
hash-covers — the manifest excludes itself by design; A4-R1 reconciled the
stale '76 artifacts' wording against this measured split): README, PACKAGE_MANIFEST.json (hash-covered),
endpoint inventory (57 entries), 11 JSON schemas with `x-source` provenance, 52
positive/negative fixtures 1:1 against `EXPECTED_OUTCOMES.json`, `state-mapping.json`
(8 required states × subsystems), journey-map J1–J6, retry/idempotency + auth/tenant
limitations docs, `auth-tenant-limitations.md`. Offline contract conformance:
**893 checks / 0 failures** (`check_flutter_fixtures.py`; 817 at CP06 — the F05
closeout added 76 `PACKAGE_FILE_NOT_IN_MANIFEST` reverse-coverage checks, one per
manifest-listed artifact, so an unlisted package file can never pass silently),
re-run green by A4-06 (P2) and by the A4-R1 closeout (P2 + manifest-coverage
self-test 5/5).
No Dart code, no competing backend, no live URLs (LIVE_URL scan enforced).

### A4-03 — Embedded package: CLOSED (DRAFT)
`packages/embedded/` reusing the accepted F01 v1/v2/v3 references exclusively:
identity/scopes/bindings/boot/session, telemetry/heartbeat schemas, JCS/SHA-256 vectors
(RFC 8785 via the pinned cyberphone canonicalizer — **no second canonicalization
authority**), duplicate/replay/gap semantics anchored to `iot/f02_schema.py`
(`iot_sequence_gap`; recorded limitation: F01 has no cross-message ordering enforcement),
sensor quantity/unit/quality mapping respecting the fixed-hardware science limits
(no tank % from floats, flow volume≠rate, lux≠PPFD, MQ135≠CO2, servo command≠position,
pump command≠delivered volume, JPEG receipt≠inference), logical pump/vent A/B resource
ids with `binding_revision` matching. No firmware, pins, or invention.
Package conformance **165/0**; F01 reference conformance re-verified (see marker table).

### A4-04 — engineering GUI prototype: CLOSED (FIXTURE_ONLY)
`gui-prototype/` — runnable offline static HTML/CSS/JS (no framework, no build step,
works from `file://`): **12 views** per the handoff (onboarding, quality/freshness,
history, journeys J1–J6, soil/climate, irrigation advice, irrigation accounting,
windows A/B, camera/disease/Rule5, alerts — PLANNED stated explicitly, registry/lifecycle
preview-only, system health). Persistent sticky FIXTURE-ONLY banner; scenario runner
(J1–J6 presets + 7 fault scenarios, highlight-only, navigates to first affected view);
every control an explicit SIMULATION PREVIEW (`PHYSICAL_ACTUATION=NOT_AUTHORIZED`);
accessible (skip link, landmarks, aria-live, focus-visible, reduced-motion) and
responsive. Bundle generated deterministically by `build_gui_bundle.py` exclusively
from lane-local canonical fixtures + read-only baseline references (60 sources
sha256-recorded). Zero network constructs (token scan enforced).
Static conformance **563/0**; self-test negative controls 4/4 detected; Node DOM-stub
runtime smoke **81/0** rendering all 12 views; live preview served for review.

### A4-05 — downstream design/test plans: CLOSED
`future-design/` — 12 work packages (B4, F02-C, F03, F04, F05, M3-G01…G06, M5), each
with the identical **14 sections**, 69 citations hash-verified against the clean
baseline at build time, deterministic rebuild (byte-identical). Handoff §A4-05
"Outputs now" obligations transcribed into the Test-obligations section of each
package; execution gates recorded verbatim from the handoff table. **Naming
distinction enforced**: future M3-G01/G02 (V4 §6.7 gates) are explicitly distinguished
from A1-lane-internal "G01/G02" labels (WP-06 §13, WP-07 §13, README). No executable
production change (NO_DOWNSTREAM_IMPLEMENTATION); accepted B1/B2/B3.1 not redesigned.

### A4-06 — conformance and delivery: CLOSED
Primary command (offline, stdlib-only; SKIP-graded only for the optional /tmp F01
tooling):

```bash
python3 <a4>/conformance/run_all_checks.py <a4_dir> <backend_root>
```

Recorded run at CP06: **passed=21 failed=0 skipped=0** — evidence
`evidence/a4-06/run-all-checks-run.txt` (historical; superseded by the A4-R1
and closeout measurements below). Suites at CP06: P1 inventory cross-check (incl. 25
protected blobs unchanged), P2 flutter 817/0, P3 embedded 165/0, P4 F01 reference
conformance (python 108/108+69/69+9/9; node v1 47/7, v2 51/3), P5 GUI static 563/0 +
self-test 4/4 + smoke 81/0, P6 future-design 12×14 verified, P7 lane ownership +
credential scan, P8 source-evidence-manifest self-consistency.

**Negative controls (all 8 mandated categories, each must FAIL with the anchored
defect signature):** N1 nonexistent-route-as-implemented → `ENDPOINT_NOT_IN_INVENTORY`;
N2 unsupported-as-success → `EXPECT_MISMATCH`; N3 invalid-fixtures → `JSON_SYNTAX`;
N4 version-mismatch → `VERSION_MISMATCH`; N5 modified-vectors → node verifier digest
failure; N6 GUI/fixture-mismatch → regeneration `STALE or tampered`; N7
unauthorized-paths → lane enforcement rejects; N8 wrong-physical-authority-claims →
forbidden-claim scan fails. All 8 detected (P5b adds 4 GUI-specific controls).

## A4-R1 Final Preparation Correction (bounded corrective checkpoint)

Scope: R01–R06 corrective changes only, confined to the lane prefix; existing
implementation preserved; frozen V3/V4 plans and all historical evidence under
`evidence/` PRESERVED unchanged (wrong statements inside preserved evidence
remain as recorded history with superseding attribution in this report and the
coordination packet). Baseline `d57dfd05…`; execution branch
`arena/ab4efc72-agrisence`.

### R01 — gate-history truthfulness (corrected at generation sources)
Corrected recorded state: S3 at R12 = PARTIAL (A1 active, not finally accepted);
the isolated A2 disease candidate = accepted + frozen as separate candidate
identities (accepted executable `71a9df1fabd70e75d938c0ddedcd270b30f7605c`,
frozen evidence HEAD `73075c2952d1fc4d42a82735e09a883f5443d150`) but NOT
integrated into the immutable R12 baseline — integrated S4 acceptance PENDING;
the A3 lane = accepted + frozen in preparation (accepted executable
`697f140e8cdc3cb4715f5704aedce6ba84b636c0`, frozen evidence HEAD
`2c3c4775ab28e1618abb72a4ef64d7e4c1db76c4`) — preparatory runtime verification
only, integrated runtime verification PENDING; S5 = UNACCEPTED; its recorded
prerequisites (V4 §6.1 gate table: S3 irrigation moisture/method, calibrated
flow, Rule4, simulation, dose/state, ventilation and dual-window/weather/
position contracts; S4 disease model and image preprocessing contracts,
active crop/version routing, label/confidence scale, selective fusion, Rule5
guidance) precede S5 acceptance, and S5 acceptance precedes owner
authorization for B4 execution (order: S3 → S4 → S5 → owner authorization →
B4 execution); B4 = proposed in-process ingestion service, A4 authorizes no
B4 production or simulation ingress. (The A4-R1 closeout corrected two
transcribed A3 SHA literals and the inverted S5 prerequisite phrasing; the
corrected full identities are pinned by `check_r1_controls.py` anti-regression
scanners. A4-FINAL-BOUNDED-PATCH additionally corrected the S3/S4 prerequisite
SUBJECTS to the V4 §6.1 gate-table meanings — S3 = irrigation moisture/method,
calibrated flow, Rule4, simulation, dose/state, ventilation and
dual-window/weather/position contracts; S4 = disease model and image
preprocessing contracts, active crop/version routing, label/confidence scale,
selective fusion, Rule5 guidance; the earlier wrong subjects are pinned as
anti-regression literals by `check_r1_controls.py` and must never reappear —
the R1 anti-regression suite now measures 19/19 at this candidate: +2 wrong
subject detections + 1 corrected-subject non-false-positive; runner P13.) Fixed at the generation sources
(`COORDINATION_PACKET.txt` S3_S4_S5_GATES; `build_future_design.py` WP-01 s3/s5/s6/s13,
WP-05 s13, WP-08 s13) and regenerated deterministically (byte-identical second
rebuild verified). Inspected paths with the false statements:
`COORDINATION_PACKET.txt:19` (pre-correction), `conformance/tools/build_future_design.py`
WP-05 §13 (pre-correction), generated `future-design/WP-01/05/06/08/11/12-*.md`
+ `crosswalk.json` (regenerated). Anti-regression: `conformance/tools/check_r1_controls.py`
(16/16 PASS after the F01 closeout added the wrong-A3-SHA scanner, the
inverted-S5-prerequisite scanner and their non-vacuity control — 13/13 at R01;
runner P13) rejects false S3/S4/S5 acceptance statements and
A3-preparation-as-integration statements, verifies the corrected packet wording
with the exact A2/A3 identities, and proves non-vacuity on a tampered temp copy.

### R02 — fail-closed Git ownership
`conformance/tools/git_ownership.py` (lane-owned validator) +
`check_ownership_controls.py` (33/33 PASS on disposable isolated repos after the
F02 closeout extended the controls to C19–C24 — worktree lstat symlink/special-file/
mode surfaces, staged-mode, detached-HEAD fail-closed, mandatory origin remote —
22/22 at R02; runner
P11). Four NUL-delimited change sets (BASE...HEAD committed, --cached staged,
worktree unstaged, untracked others); per-command exit checks; repo identity /
branch / baseline-ancestry / candidate identity verification; renames rejected
in BOTH directions (--no-renames raw -z); deletions, staged-only changes,
untracked files, file-mode anomalies, symlinks, gitlinks, traversal escapes all
rejected with anchored signatures. NO mutations in the protected checkout — all
controls run in system-temp disposable repos. Integrated into the runner as P15
(ownership gate over the real repo state, runnable with `--expected-branch` /
`--expected-head` pins for candidate and evidence publication) and negative
control N11.

### R03 — durable tooling + strict offline policy
`conformance/tools/provision_tooling.py` (lane-private configurable tooling
root via `--tooling-root` / `A4_TOOLING_ROOT`, no hardcoded /tmp; pinned Python
3.11.2 + rfc8785 0.1.4 wheel sha256 `520d690b…448` + cyberphone canonicalizer
@`32a48195…` sha256 `f9f498b5…` + Node v22.22.3; hash-verified fetch;
tooling-manifest.json) + `strict_policy.py` + `check_tooling_controls.py`
(11/11 PASS incl. TOOLING_MISSING_VENV, hash mismatch, identity mismatch,
STRICT_MANDATORY_SKIP, STRICT_MANDATORY_CHECKER_FAILURE, evidence
missing/invalid; runner P12). STRICT_ACCEPTANCE vs PARTIAL_DIAGNOSTIC are
never interchangeable: the runner now defaults to PARTIAL_DIAGNOSTIC (explicit
reason required for any SKIP) and `--strict` fails on ANY skip/fail with
`STRICT_ACCEPTANCE_FAILED`. No second JCS authority exists (the pinned
canonicalizer is the only one). Unresolvable dependency = blocker + strict
fail. Fresh restoration from an empty root was verified end-to-end during
control development.

### R04 — static interface + fixture conformance
`conformance/tools/check_route_registration.py` (runner P9): actual
registrations re-derived from the immutable R12 source by re-running
`extract_route_inventory.py`; per-route reconciliation of method, exact path,
handler symbol, entrypoint, owning app, registration mechanism, prefix/mounting,
API version, canonical-vs-standalone, schema inclusion; BOTH-direction
completeness with measured totals (no hardcoded counts); disease-whitelist
mounting verified (exactly 4 routes); standalone disease app confirmed NOT
mounted into the canonical app; Rule5 + Team Core Rule1–4 authority markers
verified; 12/12 registration controls (X00–X11); 2 unresolvable dynamic
constructs recorded, not guessed (`literal_path_set`; `routes_append` at
`api/app.py:2678`). `conformance/tools/check_fixture_semantics.py` (runner
P10): fixture semantics verified in 6 SEPARATED evidence categories (JSON
syntax/schema validity; static source-derived constraints; source-derived
server validation; historical backend tests as recorded references; illustrative
fixture mocks with provenance; runtime NOT exercised); envelope keys taken from
actual handler returns — ENFORCED by the F04 closeout: every mock's response
envelope is verified key-for-key against the literal handler return shapes
(`ENVELOPE_SPEC`, signatures `MOCK_ENVELOPE_KEYS_VIOLATION` /
`MOCK_ENVELOPE_LITERAL_MISMATCH` / `MOCK_EXPECT_STATUS_MISMATCH`), and mock
`expect_status` values are verified against the handler-declared status;
no universal-schema claim; the exact JSON Schema subset
enforced by the lane validator is documented and probe-measured
(`$ref, additionalProperties, anyOf, const, enum, exclusiveMaximum,
exclusiveMinimum, items, maxItems, maximum, minItems, minLength, minimum,
oneOf, pattern, properties, required, type`), unsupported keywords are detected
and reported, never silently ignored (`format` used 5× is an annotation
keyword, explicitly reported as NOT enforced); 11/11 semantic controls (Y01–Y06
at R04; the F04 closeout added Y07–Y11 enforcing the handler-derived response
envelopes and expect-status literals);
stricter proposed contracts are never documented as actual R12 behavior.
Boundary respected: static/offline only — no FastAPI startup, no OpenAPI
generation, no e2e, no interop claims.

### R05 — artifact manifest
`source-evidence-manifest.json` reconciled: the historical
`evidence/a4-06/run-all-checks-run.txt:21` "37 artifacts verified" log line is
PRESERVED unchanged; the live manifest MEASURED 144 entries at the R05 candidate
(58 at CP06; 149 after the R1 evidence publication; 150 after the F05 closeout
added `conformance/tools/check_evidence_attribution.py`; the
stale flutter/internal counts were reconciled: `packages/flutter/` = 77 files,
PACKAGE_MANIFEST.json hash-covers the other 76 and excludes itself by design).
No self-referential entry; no future-evidence hashes required; an omitted
required file FAILS. `conformance/tools/check_manifest_controls.py` (runner
P14; 11/11 PASS): missing required file, unlisted live artifact, missing nested
entries, invalid hash, invalid size, duplicate identity, unsafe traversal,
unexpected exclusion, self-referential inclusion, flat-only manifest, measured
totals + preserved historical log.

### R06 — B4 classification
B4 is recorded EXACTLY as a proposed trusted IN-PROCESS isolated-simulation v3
ingestion service/interface (exact raw bytes; trusted server-owned simulation
context; explicit f01-msg/3.0 selection; authorization before replay+dedup;
durable atomic telemetry/heartbeat persistence; immutable evidence). It does
NOT authorize a production HTTP endpoint, live network gateway, MQTT/HTTPS
deployment, hardware control, or production credentials; F04 owns later
transport/gateway. Corrected at generation sources (`build_interface_inventory.py`
PLANNED_INTERFACES + BLOCKED_CAPABILITIES → regenerated
`interface-inventory.json/.md`, `interface-status-matrix.json`, GUI
`bundle.js`), plus direct edits to non-generated flutter artifacts
(`reading.schema.json`, `flutter-endpoint-inventory.json`, `README.md`,
`auth-tenant-limitations.md`). No B4 endpoint name or HTTP path was invented;
proposed status preserved; B4 not implemented; F04/F05 prerequisites
preserved. Static controls rejecting B4-as-approved-HTTP-endpoint-or-gateway
live in `check_r1_controls.py` (7 of the 13 R01-era controls; 16 total after the
F01 closeout added the wrong-A3-SHA / inverted-S5 scanners, none of them
B4-related; runner P13).

### A4-R1 measured results
*(This subsection records the R01–R06 closeout as frozen in `evidence/a4-r1/`
— its counts are historical by design. The F01–F05 closeout hardening is
recorded in the next subsection with its own measured run.)*

Primary command (offline, stdlib-only + node):
`python3 <a4>/conformance/run_all_checks.py <a4> <backend> [--strict]`
=> 31 suites+controls PASSED / 0 FAILED / 0 SKIPPED, exit 0 in BOTH policies
(PARTIAL_DIAGNOSTIC and STRICT_ACCEPTANCE: `STRICT_ACCEPTANCE: passed — 0
mandatory failures, 0 mandatory skips`). Component counts are MEASURED, not
forced: flutter 817/0; embedded 165/0; GUI static 563/0 + self-test 4/4 + node
smoke 81/0; future-design 12×14 sections, 69 citations; F01 python 108/108 +
69/69 + 9/9; node v1 47/7, v2 51/3; route registration 61/61/61 + 12/12
controls; fixture semantics 6/6 controls; ownership controls 22/22; tooling
controls 11/11; R1 controls 13/13; manifest controls 11/11; ownership gate
P15 PASS; negative controls N1–N11 all detected (N9 invented route →
ROUTE_NOT_IN_EXTRACTION; N10 journey literal → JOURNEY_LITERALS_MISMATCH;
N11 out-of-lane → OWNERSHIP FAIL).

### A4-R1 closeout (F01–F05 hardening) — measured results
Post-R1 closeout batch: five findings (F01–F05) fixed at their sources, each
with new anti-regression enforcement. F06 and all previously accepted
deliverables untouched.

- **F01 — gate-history truthfulness at the sources.** The two transcribed A3
  SHA literals and the inverted S5 prerequisite phrasing were corrected in
  `build_future_design.py` (WP-01 §13, WP-05 §13) and regenerated
  deterministically; `check_r1_controls.py` now pins the authoritative A3
  identities and rejects the wrong literals and the inverted phrasing with the
  anchored signatures `R01_WRONG_A3_SHA` / `R01_INVERTED_S5_PREREQUISITE`
  (16/16 PASS, baseline 0; runner P13).
- **F02 — ownership validator hardening.** `git_ownership.py`: worktree
  lstat surfaces (symlink/special-file/mode/traversal — `SYMLINK_UNAUTHORIZED`,
  `SPECIAL_FILE`, `MODE_ANOMALY`, `UNSAFE_PATH_RESOLUTION`), staged-mode
  checking, detached-HEAD fail-closed, and a mandatory `origin` remote
  (`--require-origin`, always on for the real-repo gate); runner `git_state()`
  re-based to a fail-closed 4-tuple NUL surface set. Controls extended to
  C19–C24: **33/33 PASS**; hardened validator re-verified over the real repo
  (`OWNERSHIP PASS`, exit 0).
- **F03 — strict tooling identity before F01.** When an explicit lane-private
  tooling root is declared (`--tooling-root` / `A4_TOOLING_ROOT`),
  `verify_tooling(strict=True)` runs BEFORE any F01 execution and the literal
  measured identities are recorded verbatim in the P4 record line (Python
  version, rfc8785 module version, canonicalize.js sha256 + bytes, node
  version). Verified end-to-end against a freshly provisioned root
  (`PROVISIONED` → `TOOLING OK [strict]` → P4c `strict-verified`).
- **F04 — handler-derived response-envelope enforcement.**
  `check_fixture_semantics.py` gained `ENVELOPE_SPEC` (literal handler return
  shapes for the five mock-covered endpoints, derived read-only from
  `api/app.py:2690/2704/2723` and `api/unified_workflow.py:1422`) and
  `envelope_check`: every mock envelope is verified key-for-key and every
  `expect_status` against the handler-declared status
  (`MOCK_ENVELOPE_KEYS_VIOLATION` / `MOCK_ENVELOPE_LITERAL_MISMATCH` /
  `MOCK_EXPECT_STATUS_MISMATCH`); controls Y07–Y11 → **11/11**. The
  enforcement immediately caught two real fixture defects, fixed at source:
  `mock-readings-batch-202-restart.json` expected 200 where the handler
  declares 202 (fixture + `EXPECTED_OUTCOMES.json` corrected to 202), and
  `mock-workflow-monitor-no-image.json` carried `disease_monitoring: null`
  where the no-image handler returns the `awaiting_leaf_image` object
  (corrected verbatim, provenance updated). GUI bundle regenerated
  (views=12, scenarios=13, fixtures=52, endpoints=57, vectors=54, sources=60;
  GUI 563/0).
- **F05 — manifest reverse coverage + non-circular attribution.**
  `check_flutter_fixtures.py` section 11 and `check_embedded_package.py`
  section 3 refactored into pure functions with `--self-test` modes; the
  flutter checker now enforces REVERSE coverage — every package file except
  `PACKAGE_MANIFEST.json` and `*.run.txt` must be listed
  (`PACKAGE_FILE_NOT_IN_MANIFEST`), so an unlisted addition can never pass
  silently (flutter **893/0** = 817 + 76 reverse-coverage checks; embedded
  **165/0** preserved; both self-tests **5/5**). New
  `conformance/tools/check_evidence_attribution.py` (runner P16) enforces the
  non-circular candidate→evidence attribution policy over the committed
  evidence chain: every attested commit must exist, be an ancestor of the
  evidence file's last-touching commit, and NOT contain the evidence file in
  its tree (a fixed-point self-attestation is therefore impossible). Baseline:
  13 evidence files, 9 attributions, **0 failures**; synthetic controls
  A01–A04 (back-attestation → `ATTRIBUTION_CONTAINED_CIRCULAR`, orphan
  commit → `ATTRIBUTION_NOT_ANCESTOR`, nonexistent → `ATTRIBUTION_MISSING_COMMIT`,
  legitimate ancestor → PASS) **4/4**.

Measured closeout run (offline, stdlib-only + node, provisioned strict
tooling root):
`python3 <a4>/conformance/run_all_checks.py <a4> <backend> --strict --tooling-root <root>`
=> **33 suites+controls PASSED / 0 FAILED / 0 SKIPPED, exit 0 in BOTH
policies** (PARTIAL_DIAGNOSTIC and STRICT_ACCEPTANCE). Component counts are
MEASURED, not forced: flutter 893/0 + manifest-coverage self-test 5/5;
embedded 165/0 + self-test 5/5; GUI static 563/0 + self-test 4/4 + node smoke
81/0; future-design 12×14 sections, 69 citations hash-verified; F01 python
108/108 + 69/69 + 9/9; node v1 47/7, v2 51/3; P4c tooling identity
`strict-verified` (Python 3.11.2 | rfc8785 0.1.4 | canonicalize.js sha256
`f9f498b5…c4438` 2230 bytes | node v22.22.3); route registration 61 routes +
12/12 controls; fixture semantics 11/11 controls; ownership controls 33/33;
tooling controls 11/11; R1 controls 16/16; manifest controls 11/11 (150
measured entries); attribution baseline 9/9 + controls 4/4; ownership gate P15
PASS over the real repo; negative controls N1–N11 all detected with anchored
signatures. `source-evidence-manifest.json` measures **150 entries** at the
closeout candidate (the evidence publication adds the closeout evidence
records). Closeout evidence is published separately under
`evidence/a4-r1-closeout/` with the authoritative strict-run log pinned to the
closeout candidate commit (attribution chain verified by P16: candidate →
evidence, never evidence → future).

Limitations unchanged and restated: OPENAPI_STATUS=STATIC_INVENTORY_ONLY;
FLUTTER/EMBEDDED=DRAFT; GUI=FIXTURE_ONLY (NODE_DOM_STUB_WHERE_APPLICABLE);
LIVE_BACKEND_INTEROPERABILITY=NOT_VERIFIED; Flutter/ESP32 interop PENDING;
SHARED_CONTRACT_FREEZE=PENDING; FINAL_INTEGRATED_REGRESSION=PENDING; no
heavyweight runtime executed; no production deployment; PHYSICAL_ACTUATION and
MERGE remain NOT_AUTHORIZED. A4-R1 stops here for independent review;
FINAL_ACCEPTANCE is NOT claimed.

## Actual checks and limitations (A4-06 disclosure)

- Fixture/schema syntax: all lane JSON validated (flutter checker parses every file;
  negative control N3 proves corruption is caught).
- Route/source SHA cross-reference: P1 re-verifies entrypoint existence, literal path
  segments, declared-version citation, and the 25 recorded protected blobs.
- F01 vector checks ran with the ACTUAL accepted tools (node verifiers + pinned
  canonicalizer + rfc8785 venv). These live in `/tmp` and may not persist across
  sandboxes; the runner then records SKIP with the exact reason instead of faking a pass.
- No live API snapshot/probe was run (no supported isolated runtime; nothing was
  invented). Draft fixture tests are explicitly NOT backend end-to-end tests.
- No full ML suite was run — docs/contract-only lane; combined full regression is
  mandatory at final integration (noted in the coordination packet).
- No final contracts were inferred from R12/R13 moving states; no external client
  integration is claimed; no pre-freeze package is production-ready.
- Known sandbox limitations recorded: system Python 3.11.2 lacks FastAPI/jsonschema;
  `iot/f01_gap_detection.py` does not exist (gap authority = `iot/f02_schema.py`);
  evidence files are `.txt` (backend `.gitignore` excludes `*.log`).

## Delivery inventory

- `INTEGRATION_PREPARATION_REPORT.md` (this file), `shared-change-requests.md`,
  `COORDINATION_PACKET.txt`, `path-ownership-manifest.txt`,
  `source-evidence-manifest.json`, `interface-inventory.{json,md}`,
  `interface-status-matrix.json`, `packages/flutter/`, `packages/embedded/`,
  `gui-prototype/`, `future-design/`, `conformance/`, `evidence/`.

Central integration alone publishes actual final versioned packages at the accepted
gate. This lane stops here for independent review. PHYSICAL_ACTUATION=NOT_AUTHORIZED;
MERGE=NOT_AUTHORIZED.

A4-R1 additions (all lane-internal):
`conformance/tools/{git_ownership.py, check_ownership_controls.py,
strict_policy.py, provision_tooling.py, check_tooling_controls.py,
check_route_registration.py, check_fixture_semantics.py, check_r1_controls.py,
check_manifest_controls.py}`; regenerated lane artifacts listed in the R1
section above; `source-evidence-manifest.json` reconciled to the measured
lane file set (147 entries after the a4-r1 evidence commit); R1 publication
evidence under `evidence/a4-r1/` (candidate identity, Step C execution record,
verbatim strict-run log on candidate `4c6e69ef…`).

A4-R1 closeout additions (F01–F05, all lane-internal):
`conformance/tools/check_evidence_attribution.py` (P16 non-circular
attribution policy); hardened `git_ownership.py`, `check_ownership_controls.py`
(33 controls), `check_r1_controls.py` (16 controls), `check_fixture_semantics.py`
(envelope enforcement, 11 controls), `check_flutter_fixtures.py` +
`check_embedded_package.py` (manifest reverse coverage + self-tests),
`run_all_checks.py` (P4c strict tooling identity, P16), `build_future_design.py`
(gate-history sources); corrected flutter fixtures + regenerated GUI bundle;
`source-evidence-manifest.json` measures 150 entries at the closeout candidate;
closeout evidence under `evidence/a4-r1-closeout/` (execution record +
verbatim strict-run log pinned to the closeout candidate).
