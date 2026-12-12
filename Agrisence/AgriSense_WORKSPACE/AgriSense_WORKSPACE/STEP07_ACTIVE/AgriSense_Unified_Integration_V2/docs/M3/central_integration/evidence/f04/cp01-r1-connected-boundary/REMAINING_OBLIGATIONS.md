# Remaining Obligations After CP01-R1

CP01-R1 is a finite correction. Everything below is explicitly not done and is not claimed.

## Closed by this checkpoint (with the evidence that closes it)

| Item | Closing evidence |
|---|---|
| C1 receipt principal → F02 authority | `C1_REPRODUCTION.json` (defect) + C1-P/N1–N7 controls + mutants R1, R2, R7 |
| C2 durable dispatch through the real outbox | `C2_REPRODUCTION.json` (defect) + C2-P/N1–N8 + mutants M6, R3, R4, R5 |
| C3 startup bound to the execution boundary | constructor enforcement + C3 controls + mutant R6 |
| C3 strict outcome classification | `ingress_outcome_unknown`, `accepted_outcome_without_receipt`, `receipt_incomplete` |
| C4 A5/A6 attribution corrected | `C4_A5_A6_CORRECTED_MAP.md` |

## Carried, unchanged

| Item | Status |
|---|---|
| `RT02` | open |
| A2 downstream applicable reuse | open |
| A4 downstream applicable reuse | open |
| Continuous device lifecycle | open — not started |
| Broker-authenticated delivery | CP02 — preparation only, not authorized |
| Camera command stub | open — not started |
| Independent pump and window resources | open |
| Water accounting and recovery | open |
| Integrated F04/F05 acceptance | open |
| `A5_R1_Q02` lane Central acceptance | PENDING — governance act, not claimed |
| `A6_INT_01` strict reconciliation | `OPEN_BLOCKING_APPLICABLE_REUSE` — see C4 map |
| `B23_SPECIFIC_NEGATIVE_CAUSE` | NOT established; `ACTUAL_WORKER_ENTRY_REFUSAL = OWNERSHIP_GATE` preserved |
| A7 integration | PROHIBITED — mechanically clean, integration unauthorized |
| Nighttime ventilation **policy question** | unresolved, explicitly carried |
| Historical docstring citing `test_B_nighttime_ventilation_is_not_forced_open` | inaccurate, preserved, not fixed |
| Physical actuation | unauthorized |

## Schema

| Item | Status |
|---|---|
| `F04_SCHEMA_POSTURE` | `REFUSE_INCOMPATIBLE_SCHEMA_NO_AUTOMATIC_MIGRATION` — unchanged |
| F03 ledger version | 9 — unchanged |
| New persistent F04 schema in CP01-R1 | none |
| Transport-owned store | not justified; if CP02 finds QoS-1 in-flight state needs one, it returns a separate authorized schema decision |

## Deferred to CP02 (preparation complete, execution not authorized)

- Mosquitto auth-plugin principal verifier (`iot/f04_broker_verifier.py`)
- Relaxation of the CP01-R1 broker-context refusal, only together with that verifier
- TLS/ACL controls, reconnect and QoS-1 semantics, retained-message refusal
- Portable broker environment recovery

Because `derive_f02_principal()` refuses broker-authenticated contexts, **CP02 cannot honestly
claim a real broker→F02 success by adding an adapter alone.** The exact bounded change needed
is specified in `CP02_PREPARATION_UPDATED.md` §2.

## Explicit non-claims

Not claimed by CP01-R1: F04 overall acceptance; A6_INT_01 closure; A5 lane acceptance;
B23-specific negative cause; production security; broker delivery; physical readiness;
that a dataclass is cryptographic authentication; that simulated identity is
broker-authenticated delivery; that test-node conservation is connection-population
conservation; that a passing positive proves all malformed or unmatched attestations are
rejected.
