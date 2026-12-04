# §25 Coordination Packet — F02-C CP02

**Checkpoint:** `F02_C_CP02_BOUNDED_IMPLEMENTATION`
**Status:** implementation complete, published, independently re-verified
**Machine:** this packet is produced from measured runs, not from expectation

---

## 1. Publication identity

| Item | Value |
|---|---|
| Branch | `arena/b7904c38-agrisence` (spelling unmodified) |
| Entry head | `d72990532c570b1525e8f291d6aeb551c28c80ab` |
| Entry tree | `2003347c753a2384b9ce0441bcc79c1e8967a13d` |
| **CP02 candidate** | **`16e0c7ff7f5545f4111eda02b2c31bb722813c09`** |
| **CP02 tree** | **`713b14229eacc13a89d47ed09d165c6e2c00fdb1`** |
| Parent | `d72990532c570b1525e8f291d6aeb551c28c80ab` (exactly the entry) |
| Push | fast-forward `d729905..16e0c7f`, no force, no history rewrite |

Verified **after** push by `ls-remote` and by a fresh `--no-local` clone, not from a
local tracking ref:

```
refs/heads/arena/b7904c38-agrisence   16e0c7ff7f5545f4111eda02b2c31bb722813c09
refs/heads/arena/b7904c38-agrisense   91ff1cf386e38d273f0c7384ac6c4472c480eabb  (preserved)
```

The forbidden duplicate ref is byte-identical to its pre-existing value. Branch
spelling was not normalised. PR #7 was not modified. The A7 branch was not consumed.

---

## 2. Frozen-source preservation

Measured from freshly fetched committed objects in the clone:

```
f02_ingest.py     8d42790ced6b202bf4705d02aaa2d951c66239d1   MATCH
f02_b23_executor  0e5c803facfc721f442f9ce03438d8a3cf6f5197   MATCH
```

Both equal their accepted B4 publication blobs. **B4 was not reopened.**

Only one pre-existing file was modified, additively:

```
iot/f02_managed_database.py   19 added, 0 removed
```

---

## 3. What was delivered against each resolved decision

| Decision | Delivered | Evidence |
|---|---|---|
| **D1** projection inside the existing store, no second writer | 5 `f02c_*` tables; worker writes only via `ManagedSimulation`; no `sqlite3.connect` in the worker | §4 below, `04-*.log` |
| **D2/D3** typed immutable versioned policy, inert unless synthetic | `FreshnessPolicy` frozen; `usable` requires `approved` + `synthetic_simulation`; production-qualified policy is inert | §5 |
| **D4** banded liveness, authority+clock before age | four states reachable; negative age refused before band test | §5 |
| **D5** zero grace, non-regressing durable high-water, recovery allowed | monotone SQL guard in the write; regression recorded but cannot refresh; recovery proven | §5 |
| **§10** receipt for liveness, source-time for measurements | receipt ranked by parsed instant; selection ordered by source time | §6 |
| **§13 (D6→T3)** scoped internal read, no route | `ReadScope`, non-disclosing refusal, `api/app.py` untouched | §7 |
| **§14** evidence-bound upsert, not the CP01 guard verbatim | read-then-decide on evidence identity; labels never ordered; withdrawal distinguished from staleness | §8 |
| **D8 (§15)** no lease table, real competing processes | six concurrent OS processes; 2 completed / 5 refused / 1 subject row | §9 |
| **D9 (§16)** standalone worker, real autonomous execution | no API/web import; 3 unattended cycles + 2 one-shot processes | §9 |
| **D10 (§17)** claims labelled, OFFLINE never physical | separate claim table; no physical column exists anywhere | §10 |

---

## 4. D1 — the namespace argument, measured

```
accepted object counts before: iot=106 registry=12 b23=12
accepted object counts after : iot=106 registry=12 b23=12
f02c_* tables: f02c_channel_freshness, f02c_device_claim,
               f02c_evaluation_cycle, f02c_node_liveness, f02c_projection_meta
validate_schema raised nothing with the extension installed: OK
iot_node 8 cols | iot_observation 27 | iot_event 19 | iot_heartbeat 12
clean close + reopen with extension installed: OK
```

No accepted predicate was relaxed. The admissibility comes from the validators being
*prefix*-namespaced, which is a pre-existing property of the accepted code, not an
exemption granted here.

---

## 5. D2/D3/D4/D5 — measured behaviour

| Contract | Observed |
|---|---|
| ONLINE at 30 s | `('ONLINE','RECENT_ACCEPTED_EVIDENCE')` |
| DEGRADED at 61 s | `('DEGRADED','EVIDENCE_AGING')` |
| OFFLINE at 181 s | `('OFFLINE','EVIDENCE_EXPIRED')` |
| exactly 60 s / exactly 180 s | ONLINE / DEGRADED (inclusive) |
| receipt 5 min in the future | `('UNKNOWN','RECEIPT_IN_FUTURE')`, no value selected |
| unapproved policy | `('UNKNOWN','THRESHOLD_POLICY_UNAPPROVED')` |
| production-qualified policy | `usable=False`, `UNKNOWN` |
| clock regressed | `clock_regressed=True`, journal reason `CLOCK_REGRESSION`, state did not improve |
| clock corrected | returns to `ONLINE` — no permanent freeze |
| high-water lower write attempted | refused in SQL; boundary unchanged |

`SYNTHETIC_TEST_POLICY` (online 60 s, degraded 180 s, per-type windows,
`source_future_grace` 30 s, `source_age_limit` 3600 s, interval 30 s) is a labelled
**test fixture**. It is not a production default, and no production threshold was
invented.

---

## 6. §10 — the two orderings are separate and correct

* Node liveness uses the latest eligible **server receipt**.
* Channel current measurement is ordered by **source time**.

Proven by a case where the newer reading has the *earlier* receipt and an older reading
arrives *later* with a **later receipt** but an only-5-minutes-older source time, so
the separate 3600 s source-age limit cannot be what rejects it:

```
selected value = 30.0   (not 99.0)
selected source instant = 2026-12-04T00:00:00Z
```

Equal source and receipt instants produce
`('UNAVAILABLE','AMBIGUOUS_MEASUREMENT_ORDER')` with no value selected — the
projection refuses rather than guessing.

---

## 7. §13 — internal read, no route

`node_status` / `channel_status` / `node_view` accept a caller-supplied `ReadScope`.
A foreign tenant produces `ScopeRefused('scope refused')` carrying no node, tenant or
count. Farm/plot filters narrow only. No route exists; `api/app.py` is unmodified.

Proposed G01 contract (`published_http_contract()`):
`GET /api/v1/iot/status/{node_id}`, version `f02c-internal-read/1`,
status `DEFERRED_TO_G01`,
`REQUIRES_GENERAL_TENANT_READ_AUTHORITY_OWNED_BY_G01`.

Stated prohibitions: no client-supplied tenant may select scope; no farm/plot/node/
credential/adapter token is tenant authentication; no `OFFLINE` → physically-stopped
inference.

---

## 8. §14 — the guard admits exactly what it should

| Situation | Effect | Why |
|---|---|---|
| identical evidence, identical policy | `skip` | row byte-identical; no new logical transition |
| newer receipt already stored | `skip` | a stale worker cannot displace newer evidence |
| same evidence, later clock → DEGRADED | `update` | degradation is not blocked |
| policy change on unchanged evidence | `update` | recovery is not blocked |
| authority lost / grant revoked | `update` | withdrawal clears the selection |

The withdrawal case was a **defect found by a failing test**: treating "no incoming
selection" as "stale evidence" froze a channel `FRESH` permanently.

---

## 9. D8/D9 — real processes, real autonomy

```
A. one process, three unattended cycles via --interval
   exit=0 cycles=3 outcomes=['completed','completed','completed']
B. two further independent one-shot processes
   [(0,'completed'), (0,'completed')]
   durable cycles recorded: 5 (expected 5)
C. six concurrent processes racing for one exclusive lease
   attempted=7 completed=2 refused=5
   unexpected outcomes: set()
   no duplicate subject rows: 1
```

Lifecycle: acquire lease → validate extension → read evidence → derive → write →
commit → release.

Honest limitation: cycles are journalled only while the database is reachable. The
worker does **not** claim durable in-database failure logging for the
database-unavailable case; it reports to stdout with exit status 3. Ownership
refusals happen before the lease is taken, so a predictable refusal cannot wedge a
healthy sandbox (a defect found by a failing test).

---

## 10. D10 — no physical inference anywhere

`f02c_device_claim` is a separate table with `CHECK(authority='device_claim')` and is
never joined into the verdict. `f02c_node_liveness` has no pump, valve, window,
actuation, physical or irrigation column — the absence is structural, and a mutation
that adds one is caught. The internal read returns
`physical_state='NOT_DETERMINED'` and `production_thresholds_approved=False`.

---

## 11. Test and verification results

Runner: `python -E -B`.

| Suite | Result |
|---|---|
| `tests/test_f02c_projection.py` | **49 passed** |
| accepted managed-database + B4 (7 files) | **98 passed** |
| accepted registry/sessions/B1/verification (9 files) | **300 passed** |
| **total accepted regression** | **398 passed, 0 failed** |
| mutation battery | **10 / 10 caught** |
| fresh-clone F02-C suite | **49 passed** |
| fresh-clone mutation battery | **10 / 10 caught** |

Historical S3/S4/S5 populations were **not** re-run and are not re-claimed.

---

## 12. Defects found and fixed (all discovered by failing tests)

1. `iot_channel` has no `binding_revision` — channel subjects query raised.
2. Accepted instants are **variable width**, so SQL text `ORDER BY`/`MAX`/`<`
   **inverts** (`00.5s` sorts before `00s`).
3. `_source_order` compared instants as text — wrong "newest" selection.
4. Positional indices read `selected_event_id` as an instant — `PolicyError` on cycle 3.
5. Per-row high-water copy defeated the idempotency guard.
6. Withdrawal treated as staleness — `FRESH` could never be cleared.
7. Predictable refusal raised inside the lease — wedged a healthy sandbox.
8. Lease validated registry/B23 extensions on exit but not F02-C — silent corruption.

Fix 2/3 is structural: evidence instants are compared only as parsed values, and only
projection-owned columns are stored in fixed-width canonical form. **No accepted
receipt timestamp is rewritten** — the projection reads evidence, it never modifies it.

---

## 13. Boundaries held

Not done: B4 edits; `api/app.py` changes; HTTP route; second SQLite writer; general
scheduler; production thresholds; migration against default, historical or owner
databases; protected incident residue; F03/F04; deployment; any physical device
operation.

---

## 14. Open items for central

1. **Threshold approval.** `PRODUCTION_LIVENESS_THRESHOLDS` and
   `PRODUCTION_CHANNEL_THRESHOLDS` remain `UNAPPROVED`. The projection is fully
   functional but inert under any non-synthetic policy, so production use requires an
   approved numeric policy this checkpoint is not authorised to author.
2. **G01 integration.** The read contract and route are proposed, not implemented.
   Tenant read authority belongs to G01.
3. **Durable failure journalling** for the database-unavailable case would need a
   store outside the database; not designed here.
