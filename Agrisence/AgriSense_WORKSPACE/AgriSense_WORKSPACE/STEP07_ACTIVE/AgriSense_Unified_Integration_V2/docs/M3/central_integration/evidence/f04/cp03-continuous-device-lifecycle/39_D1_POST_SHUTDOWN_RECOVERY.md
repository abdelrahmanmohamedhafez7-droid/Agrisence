# 39 — D1 POST-SHUTDOWN RECOVERY AND THE ORDERED-PAIR CLOCK CORRECTION

CHECKPOINT=F04_CP03_D1_POST_SHUTDOWN_RECOVERY
ENTRY=9f271d9cfa7d9cfc0fb56e385a1eb4447a60847f (tree 10cb76d9b7362e06e95dfcef36bff5415c99f870)
PHASE_COMPLETED=false
CENTRAL_ENGINEERING_ACCEPTED=false

---

## 1. SURVIVAL

The owner's local computer was shut down between sessions. Everything authorized
survived; no patch was required and none was applied.

| item | state |
|---|---|
| repository origin | `https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence.git` |
| local branch | `arena/803721a2-agrisence` (unchanged) |
| local HEAD | `9f271d9cfa7d9cfc0fb56e385a1eb4447a60847f` |
| local tree | `10cb76d9b7362e06e95dfcef36bff5415c99f870` |
| uncommitted D1 work | **SURVIVED** — 8 paths, 1469 insertions, 121 deletions |
| stashes | none |
| supplementary runtime | `/home/user/rt/bin/python` — Python 3.11.2, present |

**OWNER_PATCH_REQUIRED = false.** The retained cumulative recovery patch
(`PATCH_SIZE_BYTES=3506451`) was NOT reapplied, because the local delta it would have
restored was still present and byte-identical to the published entry.

### 1.1 A PUBLICATION-TARGET DISCREPANCY, RECORDED

The packet declared `EXPECTED_REMOTE_HEAD=9f271d9c…`. Independent readback found the
authorized remote at:

    refs/heads/arena/b7904c38-agrisence = 67cc3c207b27509eb534107c231bdc500a64ec91

`67cc3c2` is a genuine **ancestor** of local HEAD — it is the CP03 correlation-closure
commit of 2026-12-12 20:36Z. The relationship is therefore

    origin is 6 commits BEHIND local; nothing diverged; nothing was rewritten.

`git merge-base --is-ancestor 67cc3c2 HEAD` → true.
`git merge-base 67cc3c2 HEAD` → `67cc3c2`.

So the earlier report that `9f271d9` had been pushed and read back is **not supported by
the remote**: the push that was believed to have landed at `9f271d9` did not reach this
ref. No history was rewritten and no force push is needed or authorized — the six
unpublished commits are a straight fast-forward. The claimed "0 unpublished" readback is
hereby corrected.

The protected, unrelated branch was verified untouched:

    refs/heads/arena/b7904c38-agrisense = 91ff1cf386e38d273f0c7384ac6c4472c480eabb

---

## 2. THE FAILED NODE, RECOVERED EXACTLY

Prior-session report: `F04 368 passed, 1 failed`. The surviving raw log
(`/tmp/f04_full2.log`) recovers the exact node and the actual traceback:

**EXACT_FAILED_TEST_NODE**

    tests/test_f04_pump_connected.py::test_G7p_1_a_pump_command_is_published_to_the_server_owned_down_topic

**Actual traceback (verbatim, abridged to the raise)**

    iot.f03_clock.py:95: F03ClockError
    E  iot.f03_contracts.F03ClockError: claim: supplied instant
       '2026-12-13T03:03:38Z' is earlier than the durable trusted-time high-water
       '2026-12-13T03:03:39.016249Z'; the ledger will not move backwards

    1 failed, 368 passed in 1903.40s (0:31:43)

The node passes in isolation. It failed only inside the full population. That ordering
sensitivity is the whole of the defect, and it is now explained rather than worked around.

---

## 3. EXACT FAILURE CAUSE — NOT THE PRODUCT

There are two clocks in these fixtures and they were allowed to disagree:

* `L.clock_at_live()` returns a **frozen** `BrokerClock` anchored at
  `datetime.now(timezone.utc).replace(microsecond=0)` — **truncated to the whole second**,
  and *frozen*: `BrokerClock` only moves when a control moves it.
* The pump domain stamps its authority on the **real** clock at **microsecond**
  precision (`_live()/_live_iso()`), *after* the anchor was taken.

`test_G7p_1` anchored the broker clock and then immediately issued, so the frozen
truncated instant sat **at or behind** the durable real instant written moments later.
Truncation alone accounts for up to 1 s; the observed gap was 1.016249 s. The claim was
then refused by the F03 high-water guard.

**The refusal is correct.** It is the ledger refusing to move backwards. The defect is in
the fixture ordering, not in the product, and the product's behaviour here is exactly what
must be preserved. This is not a clock-truncation bug to be papered over and it is not
fixture contamination between tests: the high-water is **per-ledger**
(`f03_ledger_meta` row `component='f03_command_ledger'`), so no other test can set it.

The same latent defect existed in `test_G7p_2`, which had simply not yet been caught by
ordering.

---

## 4. THE CORRECTION — ADOPTING THE ESTABLISHED PATTERN

This repository **already solved this exact hazard twice**, and the correction reuses
that established shape rather than inventing a third one:

* `tests/test_f04_runtime_routing.py` — `_issue_after_authority()`: "``clock_at_live``
  truncates to the second, but the pump domain stamps its authority with the real
  (sub-second) instant … Advancing a few seconds here is not a fabrication."
* `tests/test_f04_pump_correlated_lifecycle.py` — `_issue_after_authority()`: identical
  reasoning.

Neither of those modules ever hit the defect because both route issuance through that
helper. `test_f04_pump_connected.py` called `_issue()` directly.

The correction adds the same helper to `test_f04_pump_connected.py`
(`_issue_after_live_anchor`, advancing the broker clock past the durable instant before
claiming) and routes **G7p_1 and G7p_2** through it. No assertion was weakened, no
tolerance was widened, and no production code was touched.

### 4.1 THE PROTECTION IS STILL PROVEN LIVE

Removing a fixture defect must not remove the guard that exposed it. Verified directly:

    high-water before any admit : None
    high-water after a real admit: 2026-12-13T03:03:39.016249Z
    admit('2026-12-13T03:03:38Z') -> F03ClockError
      -> the exact failing instant is STILL refused. Protection intact.

---

## 5. ACTUAL RESULTS (newly verified this session, not carried over)

| population | result |
|---|---|
| `tests/test_f04_pump_connected.py` | **5 passed** |
| `tests/test_f04_runtime_routing.py` + `test_f04_pump_connected.py` (ordered) | **12 passed**, 170.23 s |
| `test_f04_pump_connected` + `test_f04_domain_reconciliation` + `test_f04_reuse_predicates` | **56 passed**, 1069.10 s |
| `tests/test_f04_reuse_predicates.py` (amended A5 tripwire) | **7 passed** |

The prior-session figures (F03 223 passed / 2 skipped; F04 368 passed / 1 failed;
focused 44 passed; 6/6 mutations killed) remain **prior-session reports**. The 44-pass and
6/6-mutation results are re-derived in `38_`; the 368/1 figure is superseded by the
explanation above and is **not** claimed as current.

---

## 6. WHAT IS NOT CLAIMED

Directly constructed version-2 durable receipts (used by D03/D04/D06) exercise the
coordinator's evidence-resolution and confirmation branch through the accepted durable
owner `f03_inbox.apply_result`. They do **not** establish normal *connected* measurement
admission. The frozen v3 `pump_run` result is state-only; the measurement-bearing F01
contract is the separate `operation_evidence` kind, which has no transport ingress and no
F03 owner. See §7.

---

## 7. OPERATION_EVIDENCE — MINIMAL CONNECTED ADMISSION AMENDMENT (PROPOSAL ONLY)

Not implemented. Recorded, per instruction, as the precise dependency.

The gap, stated exactly against the accepted frozen contract:

1. `iot/f01_contracts.py` already defines `operation_evidence` →
   `OperationDeliveryEvidence(PumpResultEvidence)` carrying `delivered_ml`,
   `flow_ml_per_min`, `execution_duration_s`. F01 is PROTECTED and needs **no change**.
2. `iot/f04_transport.py` `INBOUND_DELIVERY_KINDS = (telemetry, heartbeat, ack, result)` —
   `operation_evidence` is absent, so it can never be admitted inbound.
3. `iot/f04_runtime.py` `_RECEIPT_KINDS = {'ack','result'}` — `operation_evidence` is not
   a receipt kind, so even if transported it would not be durably owned.
4. There is **no F02 ingress** for the kind and **no F03 owner/intent**
   (`INTENTS = ('pump_run','pump_stop','window_state')`).

Minimal amendment, for General Central approval, bounded to three touch points:

* `iot/f04_transport.py`: add `operation_evidence` to `INBOUND_DELIVERY_KINDS`, and to the
  authenticated-kinds tuple, so it passes the same trusted-forwarding, wire-digest and
  session/binding verification as `result`.
* `iot/f04_runtime.py`: add `operation_evidence` to `_RECEIPT_KINDS` so the runtime records
  it durably through the accepted owner rather than dropping it.
* `iot/f03_inbox.py` / `iot/f03_contracts.py`: accept `operation_evidence` as a result-kind
  receipt producing a version-2 `ResultEvidenceIdentity` (the D1 fields already exist and
  are already version-aware) — i.e. the durable write path, not a new ledger.

Explicitly NOT required: any F01 change, any schema migration, any second store, any new
intent. `D1_MEASUREMENT_DEPENDENCY` in `f04_domain_reconciliation.py` names exactly this
and stays in place until the amendment is approved.
