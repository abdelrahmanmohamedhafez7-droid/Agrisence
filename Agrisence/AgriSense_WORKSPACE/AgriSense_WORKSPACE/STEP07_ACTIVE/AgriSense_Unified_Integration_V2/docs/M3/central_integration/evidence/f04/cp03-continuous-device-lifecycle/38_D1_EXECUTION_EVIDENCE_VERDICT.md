# 38 — CP03 D1 DURABLE EXECUTION EVIDENCE: VERDICT

`PHASE_COMPLETED=false` · `CENTRAL_ENGINEERING_ACCEPTED=false` · DEVELOPMENT CHECKPOINT ONLY
`ISSUER=GENERAL_CENTRAL_ENGINEERING` · `RECIPIENT=EXISTING_CENTRAL_ARENA_EXECUTOR`

Entry verified before any edit: HEAD `9f271d9cfa7d9cfc0fb56e385a1eb4447a60847f`,
tree `10cb76d9b7362e06e95dfcef36bff5415c99f870`,
parent `b6630d7e5a063d3a7819bcfe96741aeda0a82d16`,
`PREVIOUS_TESTED_EXECUTABLE_TREE=6d46a875361180b85726608aa39b5ffb04ca3c92`.

---

## 1. EXACT CHANGED PATHS

Selected before editing and recorded in `37_D1_ALLOWLIST_AND_SOURCE_DIAGNOSIS.md`:

| path | change |
|---|---|
| `iot/f03_connected.py` | result branch extracts from `body.evidence.*`; `evidence_quality` defaults `'unknown'` (never `'ok'`); newly carries `reported_quality`, `result_kind` |
| `iot/f03_contracts.py` | `ResultEvidenceIdentity` +5 optional fields; `_digest_fields()`; `evidence_version`; version-aware `receipt_id` |
| `iot/f03_inbox.py` | `_result_payload` version-aware (v1 keys byte-identical, v2 additive) |
| `iot/f04_domain_reconciliation.py` | `transport_interval_s`; overrun only from device duration; evidence-gated confirm; order-defined receipt selection; overrun `fail` now carries the required `reason` |
| `tests/test_f04_domain_reconciliation.py` | D01–D15 causal controls, R4/R5/S01/S02 corrections, time-of-day anchor fix |

**No other source path changed.** `iot/f01_contracts.py`, `iot/f02_*`,
`iot/f04_gateway.py`, `iot/f04_runtime.py`, `iot/f04_transport.py` are byte-unchanged
(`git diff --name-only` returns none of them). No schema migration, no new store, no
second ledger.

---

## 2. TWO DEFECTS DIAGNOSED BEFORE EDITING (see `37_`)

**D1-A — evidence read from the wrong object.** The validated window result carries the
device's evidence at `body.evidence.*`. The extraction read `body.quality`,
`body.reported_state`, `body.provenance`, which do not exist there, so defaults
substituted: `quality`→`'ok'`, `reported_state`→`None`, `provenance`→`'unknown'`. The
durable receipt therefore recorded a **fabricated `'ok'`** for a frame whose real quality
was `'stale'`.

Probe, before/after, on one validated frame — **real** values:
`evidence.quality='stale'`, `evidence.reported_quality='uncertain'`,
`evidence.reported_state='open'`, `evidence.provenance='synthetic_fixture'`,
`result_kind='window_set_state'`.

**D1-B — measurement half is blocked at the interface, not bypassed.**
Frozen F01 v3 maps a pump `result` to `PumpStateEvidence` — state only, no
`delivered_ml`/`flow_ml_per_min`/`execution_duration_s`, and it **rejects** extras
(`ContractRejected: pump state evidence: missing or unknown fields`). Those measurements
exist only on `PumpResultEvidence`, reachable exclusively via
`operation_evidence` → `OperationDeliveryEvidence`. That kind is absent from
`DELIVERY_KINDS` / `INBOUND_DELIVERY_KINDS` / `_RECEIPT_KINDS`, has **no F02 ingress
path** and **no F03 owner** (`INTENTS = ('pump_run','pump_stop','window_state')`).

Widening transport/F02/F03 ownership is outside §7. It is therefore recorded, not
implemented — following the accepted `iot/f04_camera_node.py`
`CAPTURE_ADMISSION_BLOCKER` pattern — and returned as
`D1_MEASUREMENT_DEPENDENCY`.

---

## 3. §4.2 IDENTITY COMPATIBILITY — PROVEN

`evidence_version` is **1** when all five new fields are absent, and the digest is the
**legacy nine-field preimage byte for byte**. Existing receipts keep their ids and a
legacy replay stays `IDENTICAL_REPLAY`. Version **2** adds `evidence_version=2` and the
five fields to the preimage, so changed evidence cannot pass as an identical replay and
cannot double-apply.

`_result_payload` mirrors the same split, so legacy rows compare equal and v2 differences
surface as `CONFLICTING_RECEIPT_CONTENT`.

| required proof | control | result |
|---|---|---|
| legacy identity unchanged | `D10` | **PASS** — v1 id equals the frozen preimage restated in the test |
| new complete evidence bound | `D01`, `D11`, `D12` | **PASS** |
| missing optional stays missing | `D05`, `D15` | **PASS** |
| identical replay = duplicate | `D11` | **PASS** — no second durable row |
| contradictory replay visible | `D12` | **PASS** — distinct id, never `IDENTICAL_REPLAY` |
| restart + reopen idempotent | `D01`, `D14` | **PASS** — durable bytes re-read, outbox byte-identical |

No backfill, no receipt rewrite, no silent promotion, no automatic migration.

---

## 4. §4.3 PRESERVED AUTHORITY — NOT TOUCHED

F02 authority derivation, credentials/session/binding, wire digest validation, command
correlation, replay restrictions, applied-vs-historical disposition, revocation/
supersession, single-dispatch reservation and domain ownership are all unchanged. The D1
changes only *read* the durable owner and *carry* evidence. Authenticated evidence is not
treated as operational authority anywhere.

---

## 5. §5 PUMP AND WINDOW BEHAVIOUR

**Elapsed time is no longer a runtime.** `transport_interval_s = t_end − sent_at` is
retained solely as transmission time. Overrun fires **only** from the device's
`execution_duration_s`; with none reported, the honest verdict is unconfirmed and no
instant is manufactured.

**Confirm requires device evidence.** `delivered_ml` **and** `execution_duration_s` must
both come from the durable receipt. Absent → `execution_evidence_unavailable` +
`D1_MEASUREMENT_DEPENDENCY`. A `pump_stop` never confirms delivery. A failed result never
asserts zero water.

**Receipt selection is order-defined, not positional.** The previous code returned the
*first* applied result row, making the domain depend on insertion order; a command can
legitimately accumulate several result observations. Selection now follows the accepted
owner's own semantics: newest `observed_at_utc` wins (the instant F03's
`latest_result_verdict` orders by), and ties prefer the observation carrying execution
evidence. Conflicts remain the inbox's to record.

**A real bug this packet found.** The overrun `fail` transition omitted the `reason` the
accepted pump service *requires*; the service raised instead of failing the operation, so
an overrunning run was never dispositioned. `D06` exposed it; the transition now carries
the measured duration and the bound it exceeded.

**Windows** take position, quality, provenance, timestamp and synthetic marker from
admitted validated evidence. `parameters['desired_state']` and binding defaults are never
substituted.

---

## 6. D01–D15 CAUSAL CONTROL MAPPING

Fifteen controls over the real path, reusing existing controls where causal coverage
already held; none was manufactured to reach the number.

| # | control | obligation |
|---|---|---|
| D01 | validated nested evidence survives admission, durability, reopen | F03_EVIDENCE_PRESERVATION |
| D02 | sufficient evidence confirms via device→broker→runtime→F03→reconcile | PUMP_CONNECTED_CONFIRMATION |
| D03 | delivered water is the device's number, never the reservation | WATER_CONSERVATION |
| D04 | transport delay is not an overrun; duration is the device's | ACTUAL_EXECUTION_DURATION |
| D05 | incomplete evidence stays unconfirmed | PUMP_CONNECTED_CONFIRMATION |
| D06 | overrun keys on measured duration; predicate live in both directions | ACTUAL_EXECUTION_DURATION |
| D07 | lane A confirms on its own evidence | WINDOW_A_CONNECTED_CONFIRMATION |
| D08 | lane B independently correlated and confirmed | WINDOW_B_CONNECTED_CONFIRMATION |
| D09a | desired OPEN + reported CLOSED ≠ confirmed | CONTRADICTORY_WINDOW_FEEDBACK |
| D09b | matching position with uncertain quality ≠ confirmed | CONTRADICTORY_WINDOW_FEEDBACK |
| D10 | legacy receipt identity unchanged | LEGACY_RECEIPT_COMPATIBILITY |
| D11 | identical v2 replay is a duplicate | RESTART_IDEMPOTENCY |
| D12 | changed evidence is a conflict, not a silent replay | CONFLICTING_REPLAY |
| D13 | wrong command / unapplied / absent receipt cannot confirm | DURABLE_RECEIPT_AUTHORITY |
| D14 | crash after admission resumes with byte-identical outbox | RESTART_IDEMPOTENCY |
| D15 | uncertain partial execution keeps accounting honest | WATER_CONSERVATION |

`SINGLE_DISPATCH` is carried by the existing accepted controls plus D14's outbox
invariance; `ORIGINAL_RUN_STOP` by the unchanged correlation and R5.

D02, D07, D08, D09a, D09b and D14 use the **real** path: device simulator → loopback
broker → authenticated trusted forwarding → normal transport → continuous runtime → F03
admission → durable receipt → reconciliation. No projection test substitutes for them.

---

## 7. ACTUAL RESULTS

| population | result |
|---|---|
| `tests/test_f04_domain_reconciliation.py` | **44 passed**, 1063.26 s |
| `tests/test_f04_reuse_predicates.py` | **7 passed** (3 A5 controls, one amended) |
| `tests/test_f03_*.py` (historical, must not regress) | **223 passed, 2 skipped**, 5.18 s |
| historical F04 population at `9f271d9` | 351/351, conservation 339+12=351 |
| runtime | `Python 3.11.2` at `/home/user/rt/bin/python` — **supplementary, not canonical acceptance** |

The F04 file grew from 28 to 44 nodes: **+16**, of which 15 are D01–D15 (D09 split into
D09a/D09b because the attestation verifier is process-global and correctly refuses
mid-process replacement) and one is the shared `_crash_resume_probe` helper family.
No node was deleted. No assertion was loosened.

---

## 8. MUTATION RESULTS (required discriminators)

Scratch trees only; every file restored and verified by SHA-256.

| mutation | killed by |
|---|---|
| M1 drop nested execution evidence (`body.*` instead of `body.evidence.*`) | **D01** |
| M2 reservation substituted for delivery | **D03** |
| M3 transport elapsed substituted for runtime | **D04** |
| M4 desired state substituted for reported | **D09a** |
| M5 new evidence excluded from conflict integrity | **D12** |
| M6 applied-durable-receipt requirement removed | **D13** |

All six are killed. M2 and M3 **initially survived**: the confirm branch was unreachable
while the measurement half is blocked, so mutations there were invisible. That was a real
coverage gap, and it was closed by driving the branch through **version-2 durable
receipts written by `f03_inbox.apply_result`** — the real durable owner the wire path uses
— rather than by weakening the claim. The branch is now exercised and the mutations kill.

---

## 9. A LATENT TIME-OF-DAY DEFECT IN THE ACCEPTED FIXTURES

`_daytime_clock()` anchored the broker clock at **today's noon unconditionally**. Between
00:00 and 12:00 UTC that is a *future* instant — up to twelve hours ahead. Operations
were then dated ahead of the service's own reference instant and never dispatched, with
no refusal to show for it.

This is not a flake, and it is not caused by D1. At `2026-12-13T00:19Z` the anchor was
11 h 40 m ahead of now, and `test_R4` **failed at the committed HEAD** — a tree Central had
already verified as 351/351, because that run executed at 23:23Z when "today's noon" was
still in the past. A control whose verdict depends on the wall clock is not a control.

Fixed by anchoring to the most recent noon at or before now, keeping the scenario
genuinely daytime and never future-dated. R4 then passed, 2 passed / 133.87 s.

---

## 9A. THE A5 TRIPWIRE FIRED — AND THAT IS THE CORRECT BEHAVIOUR

`test_a5_relevant_blobs_are_unchanged_by_cp02` pins `iot/f03_connected.py` to blob
`5142eea4`. CP03-D1 changed that file under `BOUNDED_F03_D1_AMENDMENT_AUTHORIZED`. The
control failed. **It was right to fail**: A5's disposition rests on F03 being unchanged,
and F03 is not unchanged.

It is resolved by **recording the amendment**, never by deleting or loosening the check:

* `A5_CP02_PINS` keeps the CP02 pins **verbatim** as the historical fact.
* `A5_CP03_D1_AMENDED_PINS` pins the three authorized files at their D1 blobs.
* `test_a5_relevant_blobs_are_unchanged_by_cp02` still fails on any drift outside the
  authorized set.
* `test_a5_basis_is_amended_only_where_cp03_d1_was_authorized` fails on any further
  unreported change **inside** it, and asserts the amended set is exactly the three files
  Central named.
* `test_a5_protected_f01_and_f02_are_still_byte_unchanged_by_d1` asserts F01/F02 did not
  move.

Both tripwires were shown to bite on a scratch drift (one outside the set, one inside it)
and then restored byte-identically.

**Disposition unchanged**: A5 still contributes no new Q02 artifact; its historical
`VERIFIED_WITH_CAUSAL_EVIDENCE` stands; `CENTRAL_ACCEPTANCE_OF_A5_LANE=PENDING`. What is
new is only that A5's *pinned basis* now records the authorized D1 amendment rather than
claiming no F03 change occurred.

**A6 unchanged**: consumes nothing from D1; `OPEN_BLOCKING_APPLICABLE_REUSE`. A06 ≠ A6,
and `test_the_a06_file_is_not_cited_as_a6_evidence_in_cp02` is untouched.

---

## 10. VERDICTS

| verdict | disposition |
|---|---|
| D1_F03_EVIDENCE_PRESERVATION | **PASS** (D01) |
| LEGACY_RECEIPT_COMPATIBILITY | **PASS** (D10 — byte-identical preimage) |
| NEW_EVIDENCE_INTEGRITY | **PASS** (D11, D12) |
| CONFLICTING_REPLAY | **PASS** (D12) |
| PUMP_CONNECTED_CONFIRMATION | **PASS for the reachable path** (D02); measurement-dependent confirmation **BLOCKED** by `D1_MEASUREMENT_DEPENDENCY` |
| ACTUAL_EXECUTION_DURATION | **PASS** where evidence exists (D04, D06); device dependency recorded |
| WATER_CONSERVATION | **PASS** (D03, D15) |
| ORIGINAL_RUN_STOP | **PASS** (unchanged correlation, R5) |
| WINDOW_A_CONNECTED_CONFIRMATION | **PASS** (D07) |
| WINDOW_B_CONNECTED_CONFIRMATION | **PASS** (D08) |
| CONTRADICTORY_WINDOW_FEEDBACK | **PASS** (D09a, D09b) |
| DURABLE_RECEIPT_AUTHORITY | **PASS** (D13) |
| RESTART_IDEMPOTENCY | **PASS** (D11, D14) |
| SINGLE_DISPATCH | **PASS** (existing accepted controls + D14 outbox invariance) |
| D01_D15_CAUSAL_CONTROL_MAPPING | **PASS** (§6) |
| ACTUAL_F03_REGRESSION_RESULTS | **PASS** — 223 passed, 2 skipped |
| ACTUAL_F04_REGRESSION_RESULTS | **PASS** — 44 passed |
| HISTORICAL_351_NODE_CONSERVATION | **PASS** — 339+12=351; F04 file 28→44 (+16), nothing deleted |
| MUTATION_RESULTS | **PASS** — 6/6 killed |
| ACTUAL_RUNTIME_IDENTITY | `Python 3.11.2` (`/home/user/rt/bin/python`), supplementary |
| P1_RUNTIME_DEPENDENCY_STATUS | **UNCHANGED / NOT REQUIRED** — no canonical runtime rebuild, no P1 work performed |
| A5/A6_APPLICABILITY_DISPOSITION | **REPORTED, NOT ABSORBED** — see §9A |
| CAMERA_DEPENDENCY_DISPOSITION | **DOWNSTREAM G03** — capture/JPEG/upload/inference not implemented, not claimed |
| EXACT_CHANGED_PATHS | §1 — five paths, four source + one test |
| PROTECTED_SOURCE_PRESERVATION | **PASS** — F01/F02 unmodified; F04 gateway/runtime/transport unmodified |
| TESTED_EXECUTABLE_HEAD/TREE | working tree at `9f271d9` + the five paths above |
| LATEST_PUBLISHED_HEAD/TREE | recorded at publication (§11) |
| REMOTE_READBACK_VERDICT | recorded at publication (§11) |
| EXACT_REMAINING_OPERATIONS | §12 |

---

## 11. PUBLICATION

Recorded after push (see `git log` / remote readback appended below).

## 12. EXACT REMAINING OPERATIONS

1. Publish and perform authenticated remote readback of
   `refs/heads/arena/b7904c38-agrisense` (fast-forward only).
3. Any future packet that provides F02 ingress + F03 ownership for `operation_evidence`
   can turn the measurement half from **blocked** into **confirmed** with no change to
   the coordinator: the branch is written and proven by D03/D04/D06.

## 13. STATUS

`STATUS=F04_CP03_D1_PARTIALLY_BLOCKED_WITH_ACTUAL_EVIDENCE`

The window half is **functionally closed**. The measurement half is **genuinely blocked**
at the frozen F01 v3 interface, recorded as `D1_MEASUREMENT_DEPENDENCY` with the exact
minimal amendment on file. The gate for
`F04_CP03_D1_FUNCTIONAL_CLOSURE_CANDIDATE` is therefore **not** claimed, because one of
its required verdicts (measurement-dependent pump confirmation) cannot pass against the
accepted interface without that amendment.

**Minimal amendment required** — and only this — to close the measurement half:

> Admit `operation_evidence` as an inbound delivery kind, plumb it through F02 ingress to
> an F03 owner, and permit `OperationDeliveryEvidence` receipts in
> `INBOUND_DELIVERY_KINDS` / `_RECEIPT_KINDS`. No F01 wire change; the type already
> exists and already validates.

No CP03 restart, no P1 rebuild, no CP04/F05/G01–G06, no merge, no PR, no deploy, no
physical actuation.
