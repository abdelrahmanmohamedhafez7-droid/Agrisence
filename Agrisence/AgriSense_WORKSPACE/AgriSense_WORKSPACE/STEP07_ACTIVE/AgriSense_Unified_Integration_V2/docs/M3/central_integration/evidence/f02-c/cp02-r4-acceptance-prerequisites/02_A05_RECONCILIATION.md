# A05 — additive evidence reconciliation

**Requirement:** `ADDITIVE_EVIDENCE_RECONCILIATION`
**Status:** `PASS`

This document is **additive**. The R3 packet is not rewritten. Central identified two
places where the historical packet still misstates its own publication state; both are
corrected here, in new evidence, while the original text stands exactly as published. The
distinction matters: an evidence packet that silently revises itself cannot be audited.

---

## 1. Required status table

| Requirement | Disposition | Evidence |
|---|---|---|
| `EVENT_SPECIFIC_TELEMETRY_AUTHORITY` | **PASS** | `03_CORRECTION_A01_*`, discrimination measured |
| `EXACT_HISTORICAL_ORIGIN` | **PASS** | `04_CORRECTION_A02_*`, discrimination measured |
| `COMBINED_READ_SNAPSHOT` | **PASS** | `05_CORRECTION_A03_*`, boundary instrumented |
| `INDEPENDENT_CLAIM_AUTHORITY` | **PASS** | `05_CORRECTION_A03_*`, discrimination measured |
| `DURABLE_POLICY_IDENTITY` | **PASS** | `06_CORRECTION_A04_*`, distinct-process discrimination measured |
| `FINAL_EXECUTION_ATTRIBUTION` | **PASS** | §4 below, plus `execution/` |

Each of the four correction documents records the control's result on the **corrected**
code and on the **pre-correction** code. A control that passes both is not a control, and
the measured `failed` counts are the evidence that these discriminate.

---

## 2. Post-state identities actually measured

Central required that actual post-state identities be checked, not inferred from a
non-empty result. Measured in this checkpoint:

| Identity | Value |
|---|---|
| Checkout entry | `d434a1328521425a8d2be0de4591e35424f041f9` |
| Entry tree | `91f247621da9ec7ab10feadc6e16acf87964bba0` |
| Entry parent | `eda2c847453f9ea821cffc5b0b5a97356b59b7c7` |
| `iot/f02_ingest.py` blob | `8d42790ced6b202bf4705d02aaa2d951c66239d1` — **unchanged** |
| `iot/f02_b23_executor.py` blob | `0e5c803facfc721f442f9ce03438d8a3cf6f5197` — **unchanged** |
| Protected refs | 10/10 identical at entry |

`f02_b23_validation.py` was additionally verified byte-identical
(`2b903ade4d8c38eb22248600f7573d428f75543c`), since A01's predicate reads the same
authority relationships B4 relies on.

The two frozen B4 blobs are the ones Central named. They are unchanged because nothing in
this package edits the frozen ingress or the B2.3 executor: A01 *reads* the ingress
predicate and mirrors it per channel, and reads only.

---

## 3. Actual measured counts (not "nonempty is sufficient")

| Suite | Files | Result | junit |
|---|---|---|---|
| Pre-correction F02-C | `test_f02c_projection`, `_closeout`, `_r3_boundary` | **170 passed** | `execution/pre-correction-r3.junit.xml` |
| Post-correction F02-C | the same three + `test_f02c_r4_acceptance` | **185 passed** | `execution/post-correction-r4.junit.xml` |
| Shared B4 boundary | 8 `test_f02_b*.py` importing the frozen ingress | **176 passed** | `execution/shared_b4_boundary.junit.xml` |

The three numbers are distinct and are meant to be:

- **170** reproduces R3's F02-C count on the *rebuilt* runtime. It is a new measurement on
  a new interpreter, which is what makes the runtime qualification meaningful.
- **185** = 170 + 15 new discriminating controls. The delta is exactly the added tests;
  no retained test's *expectation* was loosened (four fixtures were updated, §6).
- **176** is the shared B4 boundary subset, re-measured because A01's predicate reads the
  same authority relationships. It is not the full 233 shared set and does not claim to be.

### What was deliberately not re-executed

Per the standing instruction, the 972-surface campaign, the 35-mutant and the 12-mutant
campaigns were **not** rerun, and their results are **not** re-attributed here. Their
shared dependencies did not change: the frozen ingress and the B2.3 executor are
byte-identical, and no `services/*` or F01 artefact was touched. The retained results stand
under their own execution identities at the R3 publication.

`iot/f02_managed_database.py` is also untouched — A03's snapshot work is confined to
`f02c_read.py`. That is deliberate: the authorized scope excluded general
`ManagedSimulation` modification, and the single-snapshot requirement was satisfiable
without it.

---

## 4. `FINAL_EXECUTION_ATTRIBUTION`

The attribution chain for this checkpoint's numbers, stated so they cannot be confused
with R3's:

| Field | This checkpoint |
|---|---|
| Execution host | sandbox, rebuilt runtime (§ `01_RUNTIME_QUALIFICATION.md`) |
| Interpreter | CPython 3.12.12 |
| SQLite | 3.50.4 |
| Checkout | `d434a132…` + this working tree |
| Test command | `python -m pytest tests/test_f02c_{projection,closeout,r3_boundary,r4_acceptance}.py -q` |
| Package set | 7 distributions, enumerated in `01_RUNTIME_QUALIFICATION.md` |
| Retained R3 numbers | **not** re-recorded, **not** re-attributed |

The R3 packet's `PUBLISHED_HEAD` block still records `b8002c23` as "published head". That
statement is superseded, not corrected in place. The actual published R3 head is
`d434a1328521425a8d2be0de4591e35424f041f9`, whose parent is
`eda2c847453f9ea821cffc5b0b5a97356b59b7c7`; `b8002c23` remains correct as the *executable
candidate* at which the certified run was taken. Both facts are true of different objects,
which is exactly why the historical wording was left alone.

Likewise, the R3 attribution record's literal `HEAD^` is replaced here by the measured
full parent `eda2c847453f9ea821cffc5b0b5a97356b59b7c7`.

---

## 5. Preserved dispositions

Two findings from R3 must survive unchanged, because each was a *correct* answer to a
question that a later summary could easily misreport:

- `ACTUAL_WORKER_ENTRY_REFUSAL=OWNERSHIP_GATE` — the worker-process entry probe was
  refused by the ownership gate, which precedes B2.3. It did **not** establish a B2.3
  refusal, and the refusal text is
  `OWNERSHIP: runtime ownership interrupted or malformed`.
- `B23_SPECIFIC_NEGATIVE_CAUSE=NOT_ESTABLISHED_BY_THAT_PROBE` — because the probe was
  stopped at the ownership gate, it cannot be cited as evidence about B2.3. The B2.3
  negative cause remains unestablished *by that probe*.

Neither is affected by A01–A04. The A04 work did expose a *new* instance of the same
ownership hazard — a refusal raised inside the cycle's transaction marks runtime ownership
uncertain — and that is recorded in `06_CORRECTION_A04_DURABLE_POLICY_IDENTITY.md` rather
than folded into the R3 finding, because it is a different trigger reached by a different
path.

---

## 6. Expectation changes, stated in full

Four retained fixtures changed. All four are enumerated with justification in
`06_CORRECTION_A04_DURABLE_POLICY_IDENTITY.md` §"Fixture changes forced by the
correction". Summarised:

| Test | Nature of change |
|---|---|
| `test_extension_is_five_objects_in_its_own_namespace` | inventory 5 → 6 tables; **adds** an assertion on the seeded registry row |
| `test_policy_change_permits_transition_on_unchanged_evidence` | registration mechanism only; assertions identical |
| `test_R04_older_projection_does_not_survive_a_policy_change` | registration mechanism only; assertions identical |
| `test_D1_unregistered_identity_is_refused` | refusal location moves to the durable registry; still a refusal |

No assertion was deleted or relaxed. No test was skipped, xfailed or marked conditional.

---

## 7. Deferred scope, unchanged

```
PUBLIC_HTTP_ROUTE          = DEFERRED_TO_G01
GENERAL_ORCHESTRATION      = DEFERRED_TO_G02
PRODUCTION_THRESHOLDS      = NOT_AUTHORIZED
PHYSICAL_OPERATION         = NOT_AUTHORIZED
F03_EXECUTABLE_SOURCE      = 0 files
```

No route was added. No production table was created or migrated. No actuator, relay, pump,
servo or motor is referenced by any correction. The only new table is in the simulation
extension and is reachable only from a disposable simulation database.
