# Embedded Integration Package (A4-03)

Lane: A4 (independent integration engineering) · Package: `packages/embedded`
Status: **REFERENCE_OFFLINE_ONLY** — every artifact here is a structural /
integration reference prepared from the frozen R12 baseline
`d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d`. Nothing in this package runs on
hardware, authorizes a live protocol session, or claims physical effect.

Contract status vocabulary used throughout (implementation vs evidence
status are always kept separate):
`IMPLEMENTED_AT_R12` · `REFERENCE_OFFLINE_ONLY` · `PLANNED` · `BLOCKED` ·
`FIXTURE_ONLY`.

## 1. Purpose and status

This package is the embedded-side integration reference for AgriSense AI V1.
It binds the accepted F01 wire contract (`f01-msg/1.0`/`2.0`/`3.0`) to the
fixed-hardware simulation lane so that any future embedded consumer
(integration work, not firmware invention) reuses the accepted contract
references verbatim instead of forking them. Package status:
REFERENCE_OFFLINE_ONLY. Evidence status: all reference re-verification ran
offline at this baseline with results recorded under `evidence/a4-03/`.

## 2. Scope: what this package is and is not

IS: a source-grounded map of the accepted F01 references (identity, scopes,
bindings, boot/session, telemetry/heartbeat schemas, JCS/SHA-256 vectors,
duplicate/replay/gap semantics, sensor quantity/unit/quality mapping, pump/vent
A/B resource ids) with exact baseline hashes (`PACKAGE_SOURCES.json`),
machine-readable coverage (`contract-coverage.json`), and offline checks
(`conformance/check_embedded_package.py`).

IS NOT: firmware, a pin map, a wiring guide, a bootloader, a calibration
document, a second canonicalization authority, a competing backend, or any
physical-actuation instruction. Gate C (C/C++/ESP32 toolchain) and Gate D
(auth/persistence/actuation on real hardware) are NOT_VERIFIED at this
baseline, and this package claims nothing about them.

## 3. Relationship to the accepted F01 references (v1/v2/v3)

The package reuses, read-only, the owner-accepted F01 references
(`docs/M3/M3_F_F01_OWNER_BASELINE_ACCEPTANCE.md`, Gate A: `f01-msg/3.0`
approved as reference for new isolated simulation; v1/v2 and legacy telemetry
preserved; REST mock v2 = proposed projection only):

- `iot/f01_contracts.py` — the accepted structural validator (identity,
  deployment, version selection, digest checks).
- `contracts/f01/v{1,2,3}/message.schema.json` — structural projections, each
  carrying its own "structural projection only" disclaimer; none is a full
  validator.
- `contracts/f01/vectors/v1/vectors.json` (54 vectors: 35 accept / 19 reject)
  and `.../v2/vectors.json` (54: 34 / 20) plus the two identical
  `verify-node.cjs` verifiers — reused verbatim, never edited.

Exact sha256 identities for all of the above are in `PACKAGE_SOURCES.json`
and were computed from the clean working tree at A4-03 execution time.

## 4. Identity, scopes, bindings, boot, session

Reused from `iot/f01_contracts.py` without modification:

- `Deployment(mode, environment)`: mode ∈ {simulation, physical}; the R12
  embedded lane is always `simulation` with environment `lab-sim` in the
  accepted vectors. A deployment mismatch is a hard rejection.
- Content identity fields: `node_id`, `boot_id`, `session_id` (outer wrapper),
  `binding_revision`, `event_id`, `sequence`. `boot_id` partitions the
  idempotency/sequence scope; `binding_revision` partitions ack/result
  matching (see `gap-duplicate-replay-semantics.md`).
- Scope discipline: farm/plot are scope keys, not auth; at R12 there are no
  users/roles/tenants in the F01 path (same limitation as the A4-02 Flutter
  package records).

## 5. Telemetry and heartbeat schemas

Telemetry bodies carry readings (`channel_id`, `value`, `unit`, `quality`,
`provenance`, `observed_at`); heartbeats carry node liveness/health
self-report. Accepted shapes are demonstrated by the vector suites
(`telemetry`, `heartbeat` vectors in v1/v2). Rules reused: `quality` is a
data-quality label, not a calibration certificate; `provenance`
(`synthetic_fixture` in simulation) must be surfaced next to any value; an
unexpected unit for a channel class means flag `degraded`, never guess a
conversion. See `f01-semantic-map.md` section 2.

## 6. JCS / SHA-256 integrity — no second authority

Canonicalization reuses the accepted authority chain only: RFC 8785 spec, the
pinned cyberphone `canonicalize.js` @ `32a48195…` (Node path), the `rfc8785`
Python package (validator path), and the repository vector verifiers. A4
writes no canonicalization code. Digest semantics reused verbatim:
content-only SHA-256 (outer `session_id` excluded), lowercase hex, limits
65,536 B raw document / 15,728,640 B image / 2⁵³−1 safe integer, no
negotiation or downgrade. Full record and reproduction steps:
`f01-reference-verification.md`; evidence: `evidence/a4-03/`.

## 7. Duplicate, replay, and gap semantics

Source-honest position: F01 at R12 validates structure only — it does NOT
enforce cross-message ordering. The repository's disposition vocabulary
(`accepted|duplicate|conflict|gap_quarantined|out_of_order|rejected`) and the
`iot_sequence_gap` table live in the F02 schema projection
(`iot/f02_schema.py`); freshness/stale precedent lives in
`api/unified_workflow.py`. `gap-duplicate-replay-semantics.md` defines the
A4-side consumer discipline on top of those authorities (event_id
idempotency scoped by boot_id; sequence high-water marks never lowered; gaps
surfaced as `degraded`, never interpolated). Any backend-side ordering
enforcement would be a future change request — currently NONE filed.

## 8. Sensor quantity / unit / quality mapping (fixed-hardware science limits)

`f01-semantic-map.md` records the ten fixed-hardware non-equivalences as hard
rules, including: no tank percentage from float readings; flow volume ≠ flow
rate; lux ≠ PPFD; MQ-135 ≠ CO2; servo command ≠ achieved position; pump
command ≠ delivered volume; JPEG ≠ inference; recommendation ≠ delivery;
ack/result ≠ physical completion; heartbeat ≠ calibration/safety status. No
conversion factors, thresholds, or sensor selections are invented — the
fixed-hardware science limits of the R12 baseline are binding.

## 9. Pump / vent A/B resource ids

`resource-ids.json` defines the logical A/B split (`pump_a`, `pump_b`,
`vent_a`, `vent_b`): independent sequence streams, independent bindings,
command/ack/result matching keyed on (`node_id`, `boot_id`,
`binding_revision`, resource id), and the simulation envelope discipline
(`simulated: true`, `physical_pump_command: false`, `actuation_enabled:
false`). These are logical consumer-side ids only — no firmware identifiers,
no pin maps, no actuation authority.

## 10. Command and actuation discipline (simulation only)

Every downstream command in this lane is simulation-only. `command_ack`
confirms structural receipt; `command_result` reports simulation completion.
Neither may be rendered as "water delivered" or "vent moved". Any consumer UI
built from this package must show the simulated state and must never offer a
physical-actuation affordance (same discipline as the A4-02 pump envelopes
and the REST mock v2 projection).

## 11. Image / capture flow

`capture_request` → `capture_status` → `image_upload` → `image_receipt` is a
storage-integrity flow: `byte_length` ≤ 15,728,640, `bytes_sha256` lowercase
hex of received bytes, receipt status describes durability only. A receipt is
never a diagnosis; any quality/inference claim requires the separate
inference pipeline and its own confidence semantics.

## 12. Boundaries and non-goals (no firmware, pins, or invention)

Hard boundaries enforced by the offline checker's forbidden-content scan:
no GPIO/pin references, no register addresses, no wiring or flashing
instructions, no firmware build content, no affirmative physical-authority
claims (the four forbidden claim phrases are hard failures). A4 invents no
calibration, no sensor selection, no thresholds, and no protocol extensions.
Embedded implementation on real hardware belongs to a later gate (Gate C/D),
which is explicitly NOT_VERIFIED here.

## 13. Verification, reproduction, and evidence

Offline checks (all stdlib-only unless noted):

```bash
# static package checks (exit nonzero on any failure):
python3 docs/M3/parallel/A4/conformance/check_embedded_package.py <a4_dir> <backend_root>
# regenerate PACKAGE_MANIFEST.json only after content checks pass:
python3 docs/M3/parallel/A4/conformance/check_embedded_package.py <a4_dir> <backend_root> --manifest
# F01 reference re-verification (needs lane-isolated venv with rfc8785):
/tmp/a4-venv/bin/python docs/M3/parallel/A4/conformance/tools/run_f01_reference_checks.py <backend_root> <a4_dir>
# Node vector verifiers (need the pinned cyberphone reference in /tmp):
node contracts/f01/vectors/v1/verify-node.cjs /tmp/a4-jcs-reference/node-es6/canonicalize.js
node contracts/f01/vectors/v2/verify-node.cjs /tmp/a4-jcs-reference/node-es6/canonicalize.js
```

Evidence recorded at execution time: `evidence/a4-03/node-vector-verification.txt`
(v1: 47 byte+digest matches / 7 malformed untested; v2: 51 / 3 — matching the
E2-R1 recorded counts), `evidence/a4-03/f01-reference-check-results.json` and
`f01-reference-check-run.txt` (108/108 vectors, 69/69 digests, 9/9 synthetic
negative probes; exit 0). Where a dependency is unavailable (e.g. `rfc8785`
in the system interpreter), checks are recorded as UNEXECUTED/BLOCKED — never
faked.
