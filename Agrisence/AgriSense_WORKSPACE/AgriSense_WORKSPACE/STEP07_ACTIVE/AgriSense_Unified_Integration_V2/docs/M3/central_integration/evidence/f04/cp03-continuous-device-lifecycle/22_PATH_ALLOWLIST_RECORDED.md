# CP03 Correlation/Reconciliation Closure — Exact Selected Path Allowlist

**Recorded before implementation**, per the packet's §8 requirement.
**Date:** 2026-12-11
**Entry HEAD:** `6ed7f10d8f9ae0d3e816dc0f57394e1d11c3d981`
**Entry TREE:** `6a3d8cb4e7f5d7b711ab262081d6c10cd16ce52d`

`PHASE_COMPLETED=false`, `CENTRAL_ENGINEERING_ACCEPTED=false`

---

## Production paths selected for possible amendment

| Path | Authorised change | Reason |
|---|---|---|
| `iot/f04_domain_reconciliation.py` | **NEW**, one narrowly scoped coordinator | the server-owned correlation and reconciliation seam authorised in §3.1 |
| `iot/f04_gateway.py` | typed coordinator dependency at trusted construction; composite dispatch; receipt-driven reconciliation hook | §3.1 permits bounded F04 gateway amendment |
| `iot/f04_runtime.py` | `_classify_ingest` disposition projection (§5.1); malformed-message containment (§5.2) | Central-identified residual defects |
| `iot/f04_mqtt_adapter.py` | per-message refusal containment only, if §5.2 needs it | already modified for C01 |
| `iot/f04_main_node.py` | device-side validation/expiry/dedup hooks **only if** the simulator cannot express them | preserve semantics if possible |

## Test paths

New or amended F04 CP03 closure tests only:
`tests/test_f04_domain_reconciliation.py` (new),
`tests/test_f04_pump_correlated_lifecycle.py` (amend),
`tests/test_f04_window_connected.py` (amend),
`tests/test_f04_runtime_routing.py` (amend),
`tests/test_f04_network_recovery.py` (amend),
`tests/test_f04_a5_a6_discharge.py` (amend).

## Evidence

Additive files within
`docs/M3/central_integration/evidence/f04/cp03-continuous-device-lifecycle/`
only. `99_EVIDENCE_MANIFEST.txt` preserved byte-for-byte; the previous 112-case junit
and all `00_`–`21_` evidence preserved.

## Explicitly OUT of scope (not to be touched)

- Any F01/F02/F03 protected source (`iot/f01_*`, `iot/f02_*`, `iot/f03_*`).
- Any schema or migration; any new database; any new ledger; any new scientific authority.
- `api.app` or any unrelated API surface.
- P1–P4 owned files and branches.
- `services/pump_simulation.py`, `services/vent_simulation.py`, `rules/*`.

If a protected F03 change proves genuinely necessary, this record is amended with the
exact minimal amendment and a causal reproducer, and implementation stops there rather
than silently changing an F03 contract.

---

## Addendum A1 — recorded DURING Batch 1 implementation, not before

Per the §8 "record before implementing" rule, this addendum exists so the deviation is
visible rather than silently absorbed into the original selection.

| Path | Change | Why it was not in the original selection |
|---|---|---|
| `tests/f04_lifecycle_support.py` | `integrated_gateway(...)` gains a `domain_domains=None` keyword and forwards it to `Gateway` | The original list named the *closure test files* but not this shared builder. Once the gateway took a typed coordinator dependency, every integrated test that wants the real seam must be able to pass it. Without the keyword, the only way to exercise the seam through `integrated_gateway` would be to reach around it and construct `Gateway` by hand in each test — which is exactly the kind of bypass the packet forbids. |

The change is additive: the parameter defaults to `None`, so every existing caller is
byte-for-byte unaffected, and the 27-test regression run confirms it.

No production path was added beyond the original selection. The three protected
device/F03 files and the two domain services remain untouched (verified by
`git diff --stat HEAD` on each).
