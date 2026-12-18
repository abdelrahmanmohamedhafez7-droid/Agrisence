# GC-G02 S02 — FINAL RETURN TO GENERAL CENTRAL

**Status: S02 complete as a bounded cycle, returned for Central review. Nothing is claimed
as accepted. Every token below is FALSE.**

Branch `arena/92fe256e-agrisence`, head at packet publication
`8cfe535308d1532092c09bd631b96614c6351161` plus this evidence-only commit. No merge, no
force push, no deployment, no actuation, no protected-reference change, no new lane.

## 1. What changed, in one table

| checkpoint | correction delivered | commit |
| --- | --- | --- |
| CP00 | entry, protected refs, runtime identity re-verified; scope taken from S01's own residuals | evidence only |
| CP01–CP03 | scheduled work is now real work: autonomous materialization, claim/lease/fence, evidence-based reconciliation, six-dimension operational authority re-derived at execution **and** at the effect boundary | `c93aa006` |
| CP04 | monitoring runs on the *running* F02 owner thread through a typed submission; the S01 `OWNER_BUSY` degradation is gone and a deferral is still never a success | `72ccec89` |
| CP05 | climate through the accepted vent controller, dual independent windows, no payload-supplied readings | `0b45f529` |
| CP06 | scoped, versioned interface (`g02-scheduler-http/1`), classified in the accepted route census, never provisioning, never on the worker path | `6b1cf5da` |
| CP07 | additive v2 migration that refuses a v1 store until `install()`, real restore, measured soak, A6 seam population | `903d1d81`, `8cfe5353` |
| CP08 | frozen native campaign with invariants that would fail on regression; independent A06 qualification outside pytest | `8cfe5353` |
| CP09 | this packet | evidence only |

## 2. Evidence, with the numbers

| what | number | where |
| --- | --- | --- |
| G02 lane | 83 controls, 81 passed, 2 gated skips, 0 failures | `junit-g02.xml` |
| G01 regression (includes A6) | 373 passed | `junit-g01.xml` |
| F02-C regression | 192 passed | `junit-f02c.xml` |
| sustained soak (gated, executed) | 30.20 s measured, 113 cycles, 60 jobs, 30 completed, 30 blocked, 60 occurrences, 2 farms | `junit-g02-soak.xml` |
| frozen native campaign (gated, executed) | 60.14 s measured, 217 cycles, 80 jobs, 60 completed, 20 blocked, 30/30 monitoring cycles durable, 60 receipts, 0 camera receipts, 1 reconciliation, all API samples 200 with `execution_independent_of_api=true` | `junit-g02-campaign.xml`, `g02_s02_campaign_report.json` |
| independent A06 | 11 operations / 13 root opens / 13 attestations / 0 failures / `verdict_ok=true` | `a06_native_qualification.json` |
| runtime identity | unchanged (`2fcde148…d300f860`, 73,340 entries) | `fingerprint-before.json`, `fingerprint-after.json` |

The two gated controls were executed with a real time budget and are **not** counted as
passes in the un-gated lane.

## 3. Honest negatives

1. **Broader soil/nutrition handlers are not delivered.** The accepted composition requires
   structured per-nutrient evidence through `guard_consumer_evidence("rule1", …)`; the G02
   scoped read path deliberately exposes projected channel readings, not structured nutrient
   evidence. A handler built today would either duplicate the evidence gate or always answer
   "nutrition missing" — a stub with a real function's name. The evidence-adapter contract
   is a Central/domain-owner decision (`06_RESIDUALS.md` §1).
2. **P7 alerts are not consumed.** `parallel/p7-g04-alerts-notifications` is a protected
   reference (`dbad70eb`), not a merged interface; nothing reachable in this clone emits or
   accepts notifications. No sink was invented (`06_RESIDUALS.md` §2).
3. **Climate is not in the campaign.** Its operational reader needs a live F02-C channel set
   the synthetic sandbox does not contain; CP05's dedicated controls prove that path against
   a real vent state store instead. The campaign covers three families, not five.
4. **PHYSICAL_ENABLEMENT remains FALSE.** No broker command, node command or actuator was
   issued. The camera consumer is genuinely absent and is reported as such.
5. **Environment-variable spelling asymmetry** (`AGRISENSE_G02_ROOT` vs `AGRISENCE_G01_DB`)
   is recorded, not renamed: renaming a deployment interface is not an evidence-cycle change.

## 4. What a demanding reviewer should re-run

```
python -B scripts/g01/g02_s02_a06_qualification.py <private-dir> report.json
G02_SOAK_SECONDS=30 pytest tests/g02/test_g02_s02_soak.py -q -s
G02_CAMPAIGN_SECONDS=60 G02_CAMPAIGN_REPORT=report.json pytest tests/g02/test_g02_s02_campaign.py -q -s
pytest tests/g02 tests/g01 -q
```

`scripts/g01/g02_s02_a06_qualification.py` and both gated controls exit non-zero on any
invariant failure; the campaign writes the measured report it asserted against.

## 5. Tokens

```
G02_ACCEPTED=FALSE_PENDING_CENTRAL_REVIEW
G03_STARTED=FALSE
G04_STARTED=FALSE
TERM1_ACCEPTED=FALSE
GATE_SW_ACCEPTED=FALSE
GATE_FULL_ACCEPTED=FALSE
PHYSICAL_ENABLEMENT=FALSE
```

Returned to General Central for review. No further checkpoint will be opened on this branch
without direction.
