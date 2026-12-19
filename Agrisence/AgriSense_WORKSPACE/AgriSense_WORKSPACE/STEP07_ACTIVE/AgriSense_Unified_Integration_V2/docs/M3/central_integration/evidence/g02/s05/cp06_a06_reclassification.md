# CP06 — A06 reclassification, the native A06 suite, and the enumeration decision

**Lane** GC-G02 · **Stage** S03 · **Checkpoint** CP06
**Branch** `arena/92fe256e-agrisence` · **Base for this checkpoint** `ea5d7a87` (CP05)

---

## 1. What S02 classified, and what it left unclassified

S02 declared 11 scheduler operations and reconciled them exactly — for the opens its campaign
drove. A06's claim is stronger than that: **every authoritative open is a declared population
member**. A campaign can only observe opens it drives, so any operation the product opens
elsewhere is invisible to it. Two existed, and both were bare string literals in product code,
so no census could have found them either:

| operation id | where | what it opens | S02 classification |
|---|---|---|---|
| `g02-scheduler-vent-read` | `services/g02/sensors.py` | the **F02** store (node view / current readings) | none — invisible |
| `g02-authority-binding-read` | `services/g02/authz.py` | the **G01** authority store (device binding) | none — invisible |

Both opens were real, instrumented, and attributable — and neither was named anywhere. That is
the gap CP06 closes.

## 2. The reclassification: three named, machine-checked classes

| class | members | where declared | reconciled by |
|---|---|---|---|
| `scheduler_store_reconciled` | **13** operations — the S02 eleven, plus `g02-scheduler-effect-guard` (CP02) and `g02-scheduler-handoff` (CP05) | `A6.G02_PLAN`, mirrored by `store.OPERATIONS` | the G02 native campaign, exactly |
| `owner_store_delegated` | **2** operations — `g02-scheduler-vent-read` → **F02**, `g02-authority-binding-read` → **G01** | `A6.G02_DELEGATED_PLAN`, mirrored by `store.DELEGATED_OPERATIONS` | the owner lane, whose store it is |
| *undeclared* | anything else | — | **a census failure** |

Why delegated rather than declared: the reconciled population answers "did *this component*
account for every open of *its* store?" Counting F02's and G01's opens in G02's population
would make G02's reconciliation a fiction and would double-count another lane's opens. The
honest statement is the one made here — named, owned, opened only through the accepted
`ManagedSqliteOpener`, and explicitly not claimed. `set(DELEGATED) & set(OPERATIONS) == ∅` is
asserted, so a delegated read can never drift into the reconciled class by accident.

Both literals are now constants (`store.OP_VENT_READ`, `store.OP_BINDING_READ`) used by the
call sites, so the census sees them as identifiers rather than as strings that could be edited
in isolation.

### The census

`A6.g02_operation_census()` scans `services/g02/*.py` and classifies every operation id handed
to `operation_id=` or to `self._connection(OP_*)`. Campaign names, actor strings and event-id
prefixes are *not* operation ids and are correctly excluded. Result at this commit:

```
declared  = 13   (scheduler store, reconciled)
delegated =  2   (F02 and G01 stores)
undeclared = 0
declared_but_unused = 0     delegated_but_unused = 0
operations_not_in_plan = 0  plan_not_in_operations = 0
delegated_not_in_operations = 0
ok = true
```

Every operation resolves to named call sites (e.g. `g02-scheduler-read` → 11 sites in
`store.py`, `g02-scheduler-effect-probe` → 5 in `handlers.py`, `g02-scheduler-vent-read` →
`sensors.py:64`, `g02-authority-binding-read` → `authz.py:283`). The full map is in
`a06_native_qualification.json`.

The census is *falsifiable*, and that is proven rather than asserted: feeding it synthetic
source text containing `operation_id="g02-scheduler-rogue"` yields
`undeclared = ["g02-scheduler-rogue"], ok = false`, and feeding it empty text yields all 13
operations as `declared_but_unused`. An id added tomorrow cannot escape unclassified.

## 3. The native A06 suite (outside pytest, one command)

```
D=$(mktemp -d /tmp/g02-s03-a06-XXXX); chmod 700 "$D"
PYTHONPATH=/home/user/p1s17-broker/client/lib/python3.12/site-packages:$PWD/tests \
  /home/user/p1s17-runtime/venv/bin/python -B \
  scripts/g01/g02_s03_a06_native.py "$D" a06_native_qualification.json
```

Exit code 0 only when **both** qualifications pass — reconciliation *and* classification —
which is why this is a suite and not the S02 script with a different count.

Observed (`a06_native_qualification.json`):

```
verdict_ok            = true
expected_operations   = 13      observed_operations = 13
observations          = 17      roots = 17      attestations = 17   children = 0
failures              = 0
declared_plan_size    = 13      declared_root_opens = 17
job_state             = completed   job_effect_state = EFFECT_COMMITTED
stages                = install, schedule, materialize, claim, heartbeat, reconcile,
                        reclaim, complete, enqueue, reclaim-camera, camera, effect-guard,
                        handoff, read
classification.ok     = true    (13 reconciled / 2 delegated / 0 undeclared)
```

`children = 0` is correct and stays correct: a child open is one nested inside another open's
scope (`snapshot-destination` inside `snapshot-source` in the G01 plan). No G02 operation nests
inside another — the camera request, the effect guard and the handoff each open and close on
their own — so every G02 open is a root, and the root count is the whole population.

## 4. The enumeration question CP03 left open — decided

CP03 residual: *the `enabled` route 404s an unknown id before scope admission, and 403s a
known-but-foreign id, so the two answers differ* — a CWE-639 existence oracle over other
tenants' schedule ids.

**Decision: admission first, and a single answer.** The route still authorizes before it
mutates, but a scope refusal is reported as the same `404 {"code": "G02_UNKNOWN_SCHEDULE"}`
that an unknown id gets. A caller therefore cannot tell an id that does not exist from an id
that exists outside its authority, and the legitimate member path is untouched.

| control | what it proves |
|---|---|
| `test_a_foreign_schedule_is_indistinguishable_from_an_unknown_one` | identical status **and** identical body for both, and the refused call left the row enabled |
| `test_a_member_can_still_disable_its_own_schedule` | a scoped (non-global) member still disables its own definition — the fix did not overshoot |

Only `403` is remapped. `401` (caller not authenticated) and `503` (allocation not configured)
are about the caller or the deployment, not about the resource, and leaking nothing about
existence, so they are untouched.

## 5. Results

| Run | Result |
|---|---|
| `pytest tests/g02` | **136 passed, 2 skipped** (35.55 s) — `junit-g02-cp06.xml` |
| `pytest tests/g01` | **373 passed** (155.73 s) — `junit-g01-cp06.xml` |
| native A06 suite | exit 0, `verdict_ok = true`, 13/13 operations, 17/17 roots, 0 failures |
| CP05 baseline | 128 passed / 2 skipped · 373 passed |

Delta = 8 new controls, none removed, none weakened. No runtime was installed or rebuilt; the
fingerprint is unchanged and every run used `PYTHONDONTWRITEBYTECODE=1 -p no:cacheprovider`.

## 6. Residuals

1. **The two delegated reads are qualified by their owners, not here.** G02 names them, opens
   them through the accepted owner opener, and asserts they stay out of its population. Their
   *own* reconciliation belongs to an F02 and a G01 campaign; that is a delegation made
   explicit, not a qualification claimed.
2. **A count is not a proof of path.** The campaign drives the 13 reconciled operations in the
   operational order, but it drives them once each; the ≥5-minute soak and the supervised
   `SIGKILL` restart are CP07's, and they are what make "always" believable.
3. **`children = 0` is a property of this design**, not an omission; if a future operation nests
   an open inside another, the campaign's declared child count must change with it and the
   reconciliation will say so.
4. **The census is source-level.** It reads the module text, so it catches literals and
   constants but cannot see an operation id computed at runtime. Nothing in `services/g02`
   does that today; a future dynamic id would need a different control (and would be worth
   refusing outright).
