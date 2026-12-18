# GC-G02 S02 — checkpoint packet (CP00–CP09)

Bounded execution cycle for M3-G02 on `arena/92fe256e-agrisence`, continuing from the
accepted S01 entry `f7367206` / `7060f2e4` (executable `44640ff8` / `c12f078d`) and its
S01 packet `../s01-cp00 … ../s01-cp04`.

S01 closed with seven declared residuals. S02 closes four of them in code, closes one by
measurement (sustained operation), adds the owner-thread path that S01 could not deliver,
and leaves two explicitly *not* delivered with the technical reason — no fabricated
handler, no invented consumer.

## Checkpoints

| checkpoint | content | commit |
| --- | --- | --- |
| CP00 | entry verification, protected references, runtime identity re-measurement | `01_ENTRY_AND_SCOPE.md` (this packet) |
| CP01–CP03 | durable scheduler v2: autonomous materialization, claim/lease/fence, effect disposition and reconciliation, 16-dimension operational authority | `c93aa006` |
| CP04 | typed projection submission executed on the running F02 owner thread | `72ccec89` |
| CP05 | climate / Rule 3 dual-window ventilation through the accepted controller; broader handlers assessed | `0b45f529` (+ `06_RESIDUALS.md`) |
| CP06 | scoped, versioned scheduler interface (`g02-scheduler-http/1`) and route census | `6b1cf5da` |
| CP07 | additive v2 migration, real restore, measured soak, A6 seam population | `903d1d81`, `8cfe5353` |
| CP08 | frozen native campaign + independent A06 qualification | `8cfe5353` |
| CP09 | this packet | evidence only |

Full detail: `02_CHECKPOINTS.md`.

## Measured results (this cycle, on this runtime)

| lane | selection | artifact | tests | result |
| --- | --- | --- | --- | --- |
| A — G02 | `tests/g02` | `junit-g02.xml` | 83 | 81 passed, 2 gated skips |
| B — G01 regression | `tests/g01` | `junit-g01.xml` | 373 | 373 passed |
| C — F02-C regression | 4 accepted modules | `junit-f02c.xml` | 192 | 192 passed |
| soak (gated, executed) | `G02_SOAK_SECONDS=30` | `junit-g02-soak.xml` | 1 | passed, 30.20 s measured |
| campaign (gated, executed) | `G02_CAMPAIGN_SECONDS=60` | `junit-g02-campaign.xml`, `g02_s02_campaign_report.json` | 1 | passed, 60.14 s measured |

The two gated controls are **not** counted as passes when skipped: in lane A they appear
as skips, and they were executed separately above with the real time budget, which is why
the packet carries their own JUnit files.

Sustained soak, quoted from the run:

```
G02_SOAK elapsed_s=30.20 cycles=113 jobs=60 completed=30 blocked=30 occurrences=60 farms=['farm-a', 'farm-b']
```

Frozen native campaign, quoted from `g02_s02_campaign_report.json`:

```
elapsed_s=60.141 cycles=217 jobs=80 completed=60 blocked=20 occurrences=80
families=[camera.capture.request, monitoring.projection, soil.irrigation.advisory]
farms=[farm-a, farm-b]  monitoring_cycles=30  monitoring_cycle_rows=30
receipts=60  camera_receipts=0  reconciliation_events=1
http={'owner_status': 200, 'contract': 'g02-scheduler-http/1', 'operator_status': 200,
      'anonymous_status': 401}
owner_scope_filter={'global': True, 'scopes': [['*', '']]}
operator_scope_filter={'global': False, 'scopes': [['farm-b', '']]}
```

A06, run natively outside pytest (`scripts/g01/g02_s02_a06_qualification.py`,
`a06_native_qualification.json`): declared 11 operations, 13 root opens, 13 attestations,
0 failures, 0 children, `verdict_ok=true`, journal `job_effect_state=EFFECT_COMMITTED`.

Runtime identity: `fingerprint-before.json` == `fingerprint-after.json`
(`2fcde148…d300f860`, 73,340 entries; broker `6a11eb95…`). Nothing in the runtime was
rebuilt, installed or upgraded by this cycle.

## Status

Delivered and proven: autonomous materialization of recurring work; lease/fence semantics
with a truthful disposition for every effect (`EFFECT_RECONCILED`, `EFFECT_COMMITTED`,
`NO_EFFECT`, `EFFECT_OUTCOME_UNCERTAIN`); execution-time and effect-boundary authorization
across six dimensions with a real G01 authority; monitoring through the *running* F02 owner
thread (the S01 `OWNER_BUSY` degradation is gone, and a deferral is still never a success);
climate through the accepted vent controller with dual independent windows; a scoped,
versioned interface that never provisions a store and is not on the worker's path; additive
v2 migration that refuses a v1 store until `install()` is called; sustained operation
measured over real elapsed time; the scheduler's opens inside the A6 population; a frozen
native campaign that holds its declared invariants; an independent A06 qualification.

Not delivered, stated rather than dressed up: broader soil/nutrition/rule handlers beyond
Rule 4 (no accepted composition that does not duplicate a controller — `06_RESIDUALS.md`
§1); P7 alerts/notifications consumption (the referenced lane `dbad70eb` is a *protected
reference*, not an interface available in this clone — §2); PHYSICAL_ENABLEMENT remains
FALSE and no physical act was performed or simulated (§3).

## Tokens

```
G02_ACCEPTED=FALSE_PENDING_CENTRAL_REVIEW
G03_STARTED=FALSE
G04_STARTED=FALSE
TERM1_ACCEPTED=FALSE
GATE_SW_ACCEPTED=FALSE
GATE_FULL_ACCEPTED=FALSE
PHYSICAL_ENABLEMENT=FALSE
```

No merge, no force push, no deployment, no actuation, no protected-reference modification,
no new lane. The return document is `07_FINAL_RETURN_TO_GENERAL_CENTRAL.md`.
