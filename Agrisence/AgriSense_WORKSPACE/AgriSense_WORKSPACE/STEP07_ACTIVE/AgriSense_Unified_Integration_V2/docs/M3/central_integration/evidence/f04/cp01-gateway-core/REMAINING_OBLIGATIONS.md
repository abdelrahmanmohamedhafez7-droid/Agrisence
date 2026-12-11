# Remaining Obligations After CP01

CP01 is a finite checkpoint. Everything below is explicitly **not** done and is not
claimed as done.

## CP03 — Domain outcome separation and safe reconciliation

| # | Obligation |
|---|---|
| C3-1 | ACK ≠ completed operation: enforced at the F03 layer, but the *gateway* must expose a completed-operation view that a CP03 consumer cannot confuse with an ACK |
| C3-2 | Unknown domain outcome must be non-retryable absent a separately established safe-reconciliation contract. CP01 propagates the F03 verdict; it does not define the reconciliation policy |
| C3-3 | Preserve historical water reservation / delivery / uncertainty accounting across the gateway boundary — CP01 does not touch it and does not claim it |
| C3-4 | Physical adapter remains disabled; CP03 must prove it stays disabled through the gateway |
| C3-5 | Broker-only causal controls (real authenticated forward) — pending a real broker, deferred from CP01 |

## CP04 — Integrated acceptance

| # | Obligation |
|---|---|
| C4-1 | End-to-end acceptance with a real transport, real device identity and the full F01/F02/F03 path |
| C4-2 | Nighttime ventilation **policy question** must be resolved before any integrated command acceptance that relies on nighttime window movement (see `VENTILATION_FINDING.md` §Unresolved policy question) |
| C4-3 | G01–G06 not launched |

## Carried from earlier checkpoints (unchanged)

| Item | Status |
|---|---|
| `RT02` | open |
| `A2` downstream | open |
| `A4` downstream | open |
| `A5` closure | Central determination |
| `A6` closure | Central determination |
| `A7` integration | PROHIBITED — merge-tree mechanically clean but integration unauthorized |
| Nighttime ventilation docstring defect | documented, not fixed |
| `rules/common.py` cwd dependence | guarded in F04 preflight; production file untouched |
| Physical actuation | unauthorized |
| Production security claims | none made |
| F04-overall / F05 / broker delivery | not started |

## Schema obligations carried forward

| Item | Status |
|---|---|
| `F04_SCHEMA_POSTURE` | `REFUSE_INCOMPATIBLE_SCHEMA_NO_AUTOMATIC_MIGRATION` — unchanged |
| F03 ledger version | 9 — unchanged |
| New persistent F04 schema in CP01 | none — and none was needed |
| Future F04 store | not justified; if CP02 finds QoS-1 in-flight state genuinely requires one, it returns a separate authorized schema decision |

## Explicit non-claims

CP01 does **not** claim:

- F04 overall acceptance
- production security
- broker delivery
- physical readiness
- A5 or A6 closure
- that a dataclass is cryptographic authentication
- that simulated identity is broker-authenticated delivery
