# GC-S12 CP01 — entry verification, Term-1 governance record and recovery intake

`DIRECTIVE`: GC-S12 `CAUSAL STORAGE CLOSURE, NATIVE QUALIFICATION AND OWNER TERM-1 SCOPE ADOPTION`
`REPOSITORY`: `abdelrahmanmohamedhafez7-droid/Agrisence`
`EXECUTION_REF`: `arena/92fe256e-agrisence`
`CHECKPOINT`: `S12-CP01`
`DATE`: 2026-12-18
`AUTHORITY`: bounded additive progress on the single integrated execution branch. No merge,
no force push, no protected-ref advancement, no deployment, no physical actuation, no new
parallel lane. Nothing in this document is a Central acceptance.

## 1. Entry verification (measured, not assumed)

| Fact | Expected | Measured | Result |
| --- | --- | --- | --- |
| Candidate HEAD | `4bbed4b28ad4de8a54884ef29f5d1775ea3281a2` | `4bbed4b28ad4de8a54884ef29f5d1775ea3281a2` | MATCH |
| Candidate tree | — | `3fc9ecba450a218931b2cf2cd41e2958731ae3ff` | recorded |
| Candidate parent | `ac5c943cc6ddc43d260a029a9d9a8c470dd041a5` | `ac5c943cc6ddc43d260a029a9d9a8c470dd041a5` | MATCH |
| Worktree state at entry | clean | clean | MATCH |
| `remotes/origin/arena/92fe256e-agrisense` | `4bbed4b2…` | `4bbed4b2…` | MATCH |
| `main` | `d80f903eb4d980c8e21d64447c31fc904f860a86` | unchanged | MATCH |
| `arena/b7904c38-agrisence` | `3649cc69e16ecd49d80ca08a0bf806738a1f888f` | unchanged | MATCH |
| `arena/803721a2-agrisence` | `cf6ec59634987594c0a07ade0611f405cc4826ee` | unchanged | MATCH |

HEAD had not advanced beyond the S11 publication, so no reconciliation of newer work was
required and no valid progress was reset. The S11 publication was independently verified by
Central (8-path increment, seven exact blob matches, 414 unique affected / 286 G01
identities, zero failures); Central did **not** rerun the campaign, so S11 remains accepted
only as **bounded host-tested progress**, which is exactly how it is treated here.

## 2. Owner Term-1 scope decision (additive record)

```
DECISION_ID           = OWNER_TERM1_SCOPE_20261218_01
DECISION_AUTHORITY    = PROJECT_OWNER
DELIVERY_TARGET       = FUNCTIONAL_SOFTWARE_PROTOTYPE
RECORDED_AT           = S12-CP01 (additive; no previously accepted decision is rewritten)
```

The decision defines what "done" means for this delivery target. It is recorded, not
implemented: this directive closes G01 storage causality and native qualification first.

### 2.1 Mandatory Term-1 content

* Qualified `G01`–`G06`;
* `M4-B05` Engineering GUI operating on the **real** backend;
* integrated IoT simulation;
* end-to-end local verification of the whole prototype.

### 2.2 Prohibited

* a separate simulation backend;
* a duplicate decision engine or a duplicate scheduler;
* fake model or rule results;
* physical qualification inferred from simulation;
* simulation credentials that authorize physical effects.

### 2.3 Deferred, **not waived**

Embedded/physical delivery, Flutter, `M5`, and final delivery are deferred. Deferral carries
no reduction of the requirement; the obligations stay open in the ledger below.

### 2.4 Standing scope limit for this directive

`G02`–`G06` and the GUI features are **not** implemented in this G01 closure directive. The
matrix records where each Term-1 obligation is owed so that later checkpoints cannot silently
inherit an unowned requirement.

## 3. T01–T10 traceability matrix

Legend for *State*: `EXISTING_VERIFIED` (implemented and covered by accepted evidence),
`PARTIAL` (implemented for part of the surface), `NOT_STARTED`, `DEFERRED_NOT_WAIVED`.
*Provenance* is the accepted evidence that already exists; it is never upgraded by this
checkpoint.

| ID | Term-1 requirement | Implementation (current) | Accepted provenance | Actual gap | Responsible checkpoint | Required evidence |
| --- | --- | --- | --- | --- | --- | --- |
| T01 | Real backend, not a MOCK-only path | `services/g01/*` identity, storage, device authority; `iot/*` F02/F03/F04; `api` layer on the real stores | S01–S10 G01 host populations; F02/F03/F04 accepted increments | No single Term-1 integrated run on the real backend | CP04 (native), Term-1 integration checkpoint | Integrated local run against real stores, runbook, owner demo script |
| T02 | Journeys J1–J6 | Partially wired in the API layer | S08–S10 API/broker populations | J4/J5/J6 not demonstrated end-to-end on the real backend | Term-1 integration checkpoint | Per-journey transcript from the authoritative backend |
| T03 | Approved AI models + rules R1–R5 + real automation | Rules exist in `services/`; models not qualified | R25/R26 ledger entries; `S06` classes | Model qualification and real automation not established; R25 G02 residual open | G02 lane (after G01 review boundary) | Model identity, thresholds, automation trace |
| T04 | Virtual sensors/devices per Hardware Catalog V3.1 | F04 simulation transport (`loopback`), device authority, capability scope | S09/S10 F04 populations; hardware V3.1 import (see `HARDWARE_V3_1_VERIFICATION.md`) | Simulation inventory not bound to the V3.1 catalog elements | Term-1 integration checkpoint | Catalog-bound virtual device inventory |
| T05 | Three modes: ready-made scenarios, manual inputs, automatic periodic telemetry | Scenario runner and manual paths partially present | F04 lifecycle/continuous-runtime populations | Periodic telemetry mode not demonstrated as a Term-1 mode | Term-1 integration checkpoint | Mode-by-mode transcript |
| T06 | Virtual pump + independent Window A/B with truthful simulated ACK/result | Independent A/B in F04 water logic; ACK semantics implemented (`paired profile ≠ pump authorization`) | F04 pump lifecycle/connected populations | Pump ACK truthfulness not demonstrated end-to-end under Term-1 | Term-1 integration checkpoint | ACK-vs-effect transcript; no flow claim without YF-S401 pulses |
| T07 | Local image upload through actual protected admission/inference | Protected admission exists (F03/F04 camera node) | F03/F04 camera populations | Inference path and image handling not demonstrated end-to-end | G03 lane | Admission plus inference transcript |
| T08 | Actual readings/decisions/alerts/history/fault diagnostics from the authoritative backend | Storage + API + device authority exist | S08–S10 populations | No integrated Term-1 read-back demonstration | Term-1 integration checkpoint | Read-back transcript from authoritative stores |
| T09 | Disconnection / missing-stale / device-failure / safety simulation | F04 network recovery, TTL01, session-loss, mid-exhaustion populations | F04 accepted increments | Term-1-level safety scenario suite not assembled | Term-1 integration checkpoint | Scenario suite with exact refusal causes |
| T10 | Stable reproducible candidate + runbook + owner demo | Publication practice established (`s12-*` evidence namespaces) | S01–S11 publication receipts | Term-1 candidate and owner demo not produced | CP05 + Term-1 close | Candidate identity, runbook, demo transcript |

Consequences of this matrix, stated plainly:

* `T01` is **not** satisfied by the existence of G01 components; it requires one integrated
  real-backend run.
* No simulation result in this matrix may be presented as physical qualification
  (`T04`/`T06`/`T09`).
* `T03` cannot be closed without the G02 lane, which stays closed until the G01 review
  boundary.

## 4. Hardware V3.1 semantics carried into the matrix

See `HARDWARE_V3_1_VERIFICATION.md` for the byte-level verification. The semantics recorded
here bind any later work that touches these elements:

* camera is **OV3660**, never OV2640;
* two independent low/high float switches; no invented tank percentage;
* three `LM2596` buck converters; white LED night illumination;
* independent Window A / Window B;
* `BH1750` lux is **not** `Iglob`/`PPFD`;
* `MQ-135` raw value is **not** a calibrated CO2 ppm;
* no fabricated calibration, no fabricated position or flow feedback;
* no unconfirmed hardware assumption is promoted to a requirement.

Affected work maps to `G02`–`G04`, `G06` and `M4-B05`. No new lane is created by this
mapping.

## 5. Recovery intake (inspected, not duplicated)

At CP01 the pre-existing replacement run was inspected and left untouched:

| Stage | Receipt | Status |
| --- | --- | --- |
| C01 | `p1s10-evidence/C01.json` | PASS |
| C02 | `C02.json` | PASS |
| C03 | `C03.json` | PASS (attempt 2, seeded through the sanctioned `--input-cache`) |
| C04 | `C04.json` | PASS |
| C05 | `C05.json` | PASS |
| C06 | `C06.json` | PASS |
| C07 | `C07.json` | PASS |
| C08 | `C08.attempt.json` | RUNNING at the time of writing |
| C13 | — | NOT VERIFIED |

`REPLACEMENT_TARGETS_STARTED=1`, `ADDITIONAL_REPLACEMENTS_AUTHORIZED=0`,
`SAME_TARGET_RESUME=AUTHORIZED`. No second controller was started, the running process was
not interrupted or restarted, and the receipt trail is the durable evidence of every stage.

## 6. What this checkpoint does **not** claim

* `G01_ACCEPTED=FALSE`, `TERM1_ACCEPTED=FALSE`, `GATE_SW=FALSE`, `GATE_FULL=FALSE`,
  `PHYSICAL_ENABLEMENT=FALSE`.
* The Term-1 record is a recorded owner decision, not an implemented capability.
* No `G02` implementation was performed in this directive.
