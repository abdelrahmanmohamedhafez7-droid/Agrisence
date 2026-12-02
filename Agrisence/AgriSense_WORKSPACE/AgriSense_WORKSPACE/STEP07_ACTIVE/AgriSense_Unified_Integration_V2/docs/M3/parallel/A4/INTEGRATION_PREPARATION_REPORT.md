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
`packages/flutter/` (76 artifacts): README, PACKAGE_MANIFEST.json (hash-covered),
endpoint inventory (57 entries), 11 JSON schemas with `x-source` provenance, 52
positive/negative fixtures 1:1 against `EXPECTED_OUTCOMES.json`, `state-mapping.json`
(8 required states × subsystems), journey-map J1–J6, retry/idempotency + auth/tenant
limitations docs, `auth-tenant-limitations.md`. Offline contract conformance:
**817 checks / 0 failures** (`check_flutter_fixtures.py`), re-run green by A4-06 (P2).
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

Final recorded run: **passed=21 failed=0 skipped=0** — evidence
`evidence/a4-06/run-all-checks-run.txt`. Suites: P1 inventory cross-check (incl. 25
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
