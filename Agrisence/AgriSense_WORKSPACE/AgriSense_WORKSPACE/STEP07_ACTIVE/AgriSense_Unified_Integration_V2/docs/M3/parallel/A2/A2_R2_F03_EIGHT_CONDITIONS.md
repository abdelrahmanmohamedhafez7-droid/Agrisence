# F03 production correction — original eight-condition authorization gate

Authorized corrections: R2 `S4_F03=AUTHORIZED_BOUNDED_CONTRACT_CORRECTION`
(executable `bd633a7…`) and R3 `F03_CURRENT_CONTRACT_CORRECTION=ACCEPTED_SUBJECT_TO_NARROW_SENTINEL_BINDING`
(this checkpoint).  Production file: `agrisense/adapters.py` only.

**This document presents THE original eight central conditions (as restated in
the R3 authorization §9).  An earlier R2 revision of this file framed a
different, non-canonical eight-item list; that framing is superseded — the
conditions below are the binding set and must not be substituted.**

Scope of the corrections:

- **R2:** inconclusive raw-label gate — permitted raw = missing / None /
  registered-class string / applicable frozen sentinel; everything else →
  `PredictionContractError` → HTTP 503 before serialization (+15 lines).
- **R3:** replaced ONLY the sentinel's source-text occurrence predicate with
  the narrow explicit frozen-model identity binding
  (`CROP=cucumber, REGISTRY_KEY=v1, PUBLIC_VERSION=cucumber-model-v1.0.0,
  ADAPTER_TYPE=cucumber_hybrid_v1,
  IMPLEMENTATION=models/cucumber/v1/inference.py,
  PERMITTED_SENTINEL=Not Supported`); net production diff vs baseline:
  `agrisense/adapters.py` single file.

## Condition 1 — Actual defect reproduced

R2's predicate granted sentinel eligibility by reading the registered
implementation file and testing `'Not Supported' in source_text` — a textual
occurrence test, not a semantic capability declaration.  Reproduction of the
defect class: any implementation file containing the literal text (e.g., a
future model that merely documents or prints the string) satisfied the
predicate.  The R3 control
`test_sentinel_future_implementation_with_same_text_rejected` builds exactly
that sandbox (implementation path swapped, file contains the sentinel text)
and now proves rejection; under the R2 predicate the same fixture would have
granted eligibility.  The R2 source (git `bd633a7`, predicate lines) is the
preserved reproduction artifact.

## Condition 2 — Exact affected source and behavior identified

`agrisense/adapters.py::predict`, inconclusive branch, the `sentinel_ok`
expression only (R3 hunk replaces that expression; the surrounding
`PredictionContractError` gate, envelope fields and classified path are
byte-identical to R2).  Observable behavior affected: whether a
`'Not Supported'` raw label is exposed as permitted provenance or rejected
with HTTP 503 for non-approved identities.

## Condition 3 — Affected implementation verified nonprotected for the correction

`agrisense/adapters.py` is the conditionally authorized A2 production file
(deny-by-default write ownership).  It is NOT among the protected scientific
pins: the authoritative manifest `docs/M3/evidence/cp06-1/scientific-artifacts.sha256`
(26 entries) and the six component digests are unaffected; the protected
integrity checker records the tomato implementation as RECORDED-observed
only (no pinned expected digest), and all pinned identities are re-verified
before/after execution (R3 protected logs).  The frozen cucumber
implementation `models/cucumber/v1/inference.py` (sha256
`a78522ba401761ffb8590fd15d5c61f6fb556b543b2c74840ae2d0edc81f4b73`)
is read for identity inspection only and is never modified.

## Condition 4 — Change exclusively disease-specific

The binding references only cucumber disease-model identity constants and
the inconclusive raw-label path of the disease adapter.  No climate, rule,
transport, sensor, persistence, workflow or client code is touched.

## Condition 5 — No unauthorized public or registry contract change

No registry schema, no new registry keys, no sentinel architecture, no
public API change.  The binding consumes existing entry fields
(`version`, `adapter_type`, `implementation`) exactly as pinned in
`model_registry.json` (verified: `v1` / `cucumber-model-v1.0.0` /
`cucumber_hybrid_v1` / `models/cucumber/v1/inference.py`).  Future sentinel
capabilities require explicit reviewed contracts (not implemented here).

## Condition 6 — Frozen scientific preprocessing and model behavior preserved

No weight, detector, label list, calibration, preprocessing, threshold or
matrix change; the frozen cucumber source and tomato model behavior are
untouched; `predicted_class=None, rule_label=None, confidence=0.0,
status=inconclusive`, raw-confidence discard and the classified path are
preserved verbatim (asserted by the retained F03 suite).

## Condition 7 — Meaningful regression protection of existing valid behavior

- Genuine approved identity accepts the sentinel (direct adapter + HTTP
  route controls, `test_parallel_s4_f03_sentinel_identity.py`).
- Explicit selection independent of mutable active selection; negative
  identity controls for another registry key / public version / adapter
  type / implementation identity / same-text future implementation.
- Tomato rejects the cucumber sentinel (retained HTTP control).
- Malformed raw labels still → 503 with exact details (29-test F03 suite);
  Rule5 mandatory proof + sensitivity controls retained (24 tests).
- Focused verification R3: sentinel+F03+rule5 **61 passed**; full S4 lane
  **171 passed**; disease suite **256 passed, 1 skipped**; shared/journey
  **74 passed**.
- Final full regression against the exact committed candidate
  `71a9df1fabd70e75d938c0ddedcd270b30f7605c`: **6367 passed, 1 skipped,
  0 failed, exit 0, wall 179 s**; JUnit `evidence/junit-full-regression-r3.xml`
  tests=6368 / failures=0 / errors=0 / skipped=1 — agrees with the raw
  summary in `evidence/raw/r3-full-regression.log`.

## Condition 8 — No conflicting shared-path ownership

Only `agrisense/adapters.py` (A2 conditionally authorized), lane test files
(`tests_disease/test_parallel_s4_*.py`, `tests_disease/parallel_s4/**`) and
A2 docs change.  No shared API/workflow/registry/lifecycle/runtime-script,
no pre-A2 accepted test, no other workstream path is modified.

## Evidence index

| Item | Evidence |
|---|---|
| R2 predicate reproduction | git `bd633a7` diff; control `…future_implementation_with_same_text_rejected` |
| R3 identity binding | git R3 executable commit; `test_parallel_s4_f03_sentinel_identity.py` (8 controls) |
| Route boundary | `test_parallel_s4_f03_inconclusive_partitions.py` (29), `r3-f03-sentinel-focused.log` |
| Focused runs | `evidence/raw/r3-controls.log` (25), `r3-focused-s4.log` (171), `r3-focused-disease.log` (256+1S), `r3-focused-shared.log` (74) |
| Final regression | `evidence/raw/r3-full-regression.log`, `evidence/junit-full-regression-r3.xml` |
| Protected preservation | `evidence/raw/r3-protected-before.log`, `r3-protected-after.log` |
