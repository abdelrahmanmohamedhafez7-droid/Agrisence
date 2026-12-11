# A7-CP01-R2-R2 — disposition of the six exclusive remaining objectives

Checkpoint `A7_CP01_R2_R2_FINAL_NARROW_CLOSURE`. Branch `arena/2992a1da-agrisence`.
Final passing candidate `196838422483c7360e7959bc8a801877cbbf9418`, tree
`17d75ef9b1ae352be4dccfd98baff4c541ff8dd6`.

This file states what is now established and, where applicable, what is **not**. It does not
re-close anything already accepted and frozen, and it does not extend scope.

| § | objective | disposition |
|---|---|---|
| 1 | finite original-evidence preservation | **DELIVERED** |
| 2 | G02 emitted-field correction | **DELIVERED + VERIFIED** |
| 3 | G04 temporal correction | **DELIVERED + VERIFIED** |
| 4 | one causally valid expiry experiment | **ESTABLISHED** |
| 5 | six camera-specific ACL controls + permitted positive | **ESTABLISHED** |
| 6 | prospective evidence + final package | **DELIVERED** (this directory) |
| §12 | wrapper-schema authority from actual schema/validator | DELIVERED (earlier stage) |
| — | reconnect docs corrected, no new session experiment | DELIVERED (earlier stage) |
| §9 | digest-domain reconciliation | DELIVERED (earlier stage) |

## 1. Finite original-evidence preservation — DELIVERED

Original runtime and execution artifacts preserved under `historical_evidence_recovery/` and
`runtime_qualification/`, with NUL-delimited complete inventories rather than truncated comparisons.
No historical artifact was overwritten to remove an incorrect claim; corrections are additive.

## 2. G02 emitted-field correction — DELIVERED and verified against exported artifacts

`focused_execution/evidence/g02_corrected_matrix.json` and `.csv` carry the 51-row corrected matrix
with separate `EXPECTED_*` and `ACTUAL_*` fields for principal, topic, candidate, control id,
evidence ref and outcome. Five camera `image_upload` rows record the canonical transport as HTTPS and
every MQTT observation of them as an adverse transport/capability probe
(`POSITIVE_SELECTED_ROUTE_APPLICABILITY = false`, negative-probe applicability `true`). Three
structural rows record canonical direction/transport as
`NO_CANONICAL_STREAM_NO_CANONICAL_TRANSPORT` — explicitly unavailable/not applicable, with **no**
default to a downstream command transport — while preserving the selected synthetic MQTT telemetry
ingress and its exact wire identity.

Population reconciliation, asserted by `test_19` against the exported file: 54-row inventory, 51-row
matrix population, 3 unselected members measured as `legacy_v2_compatible`,
`legacy_v2_pump_result`, `v3_requires_explicit_selection`. `command` is not a canonical vector at all;
an earlier assertion that treated it as one was wrong and was corrected rather than accommodated.

Attribution is separated: the historical camera PUBACK 135 and the previous main-principal denials
(`A7-R2R1-G01b`) remain attributed to their own candidates, and the new camera observations are
attributed to this candidate. A new observation never displaces or relabels a prior one. `PREDICTED`
and the earlier reconciled matrices are preserved unchanged.

## 3. G04 temporal correction — DELIVERED and verified

Presence is split from validation. `focused_execution/evidence/g04_corrected_temporal.json` is derived
from actual source-derived F01 outcomes, with stream-specific temporal authority. The 54/51/20-admitted
reconciliation is asserted from the exported population, not from an assumed count.

## 4. Causal expiry experiment — ESTABLISHED

See `focused_execution/OUTCOME.md`. `expiring_value_present_early`,
`expiring_value_absent_late`, `comparison_value_present_late`, `late_reader_positive_control`,
`no_intervening_publish` and `late_receiver_admitted_sentinel` are all `true`, measured by fresh
mandatory receivers started after each publication. No intervening publish, replacement or clear. The
retained-inbound refusal policy is unchanged. A same-topic overwrite experiment was not used.

`R2_G03C_EXPIRY_CAUSAL_VERIFICATION` may now be recorded as **ESTABLISHED** for the retained-store
lifetime property of this synthetic selected profile.

## 5. Camera-specific ACL controls — ESTABLISHED

Six controls (`capture_request`, `image_receipt`, `image_receipt_0`, `image_receipt_1`,
`image_receipt_15728640`, `image_receipt_15728641`) published by the real synthetic camera principal
from the accepted registry, each denied at PUBACK 135 with `delivered:false`, `boundary_records:0`,
immutable wire SHA-256 and exact length, against a real TLS broker with a mandatory validated
receiver, plus bounded absence and a permitted camera-originated positive (`image_upload`) through the
same observer.

## 6. Prospective evidence and final package — DELIVERED

`runtime_qualification/`, `historical_evidence_recovery/`, `attempt_01_failed/` … `attempt_09` evidence
under `focused_execution/`, `publication_screening/`, and `MANIFEST.sha256` (204 files, verified).

## Explicitly NOT established — do not read past this line

* `R2_G03A_BROKER_SESSION_CONTINUATION` — **NOT_ESTABLISHED**. No persistent-session experiment was
  run, and none was authorized.
* `MQTT_BROKER_SESSION_CONTINUATION` — **NOT_ESTABLISHED**.
* `ORIGINATING_DEVICE_RECONNECT` — `PREVIOUSLY_ACCEPTED_BOUNDED` (unchanged).
* `APPLICATION_SESSION_AUTHORITY_AFTER_RECONNECT` — `PREVIOUSLY_ACCEPTED_BOUNDED` (unchanged).

Nothing here establishes production session, replay, clock, freshness, command, storage or credential
authority. No max-age, freshness, replay-window or clock-trust threshold was invented. No forward
version authority. Synthetic non-admission is not independently measured absence of production
effects. `R2_FINAL_CLOSURE=NOT_SELF_AUTHORIZED` and `A7_FINAL_ACCEPTANCE=NOT_SELF_AUTHORIZED`; final
acceptance is for independent review.
