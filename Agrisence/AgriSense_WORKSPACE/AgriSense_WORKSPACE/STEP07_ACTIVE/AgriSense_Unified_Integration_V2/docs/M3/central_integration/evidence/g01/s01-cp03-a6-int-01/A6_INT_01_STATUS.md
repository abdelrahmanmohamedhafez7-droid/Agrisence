# S01-CP03 — A6_INT_01 Actual Reuse Qualification Status

**Checkpoint:** `S01-CP03_A6_INT_01_ACTUAL_REUSE_QUALIFICATION`
**Date:** 2026-12-17
**Execution ref:** `arena/92fe256e-agrisence` @ entry `cf6ec59634987594c0a07ade0611f405cc4826ee`
**Disposition:** `A6_INT_01=OPEN_BLOCKING_APPLICABLE_REUSE` — **preserved, not discharged, not waived**
**Native qualification:** `BLOCKED` — precise dependency identified below

---

## 1. Frozen A6 identities verified

| Claim | Directive | Actual | Verdict |
|---|---|---|---|
| A6 final frozen ref | `arena/797cdd6a-agrisence` | exists | **PASS** |
| A6 final handoff | `0b811b56c9562f3ae88758ce0630d3b4ad4f0a7c` | identical | **PASS** |
| A6 accepted executable | `400b2919049194a554a9699429a2dee397d61660` | resolves to a commit object | **PASS** |

No A6 ref was mutated. Frozen A6 refs are read-only inputs and remain untouched.

## 2. The exact seven governing strict reconciliation predicates (recovered)

Recovered verbatim in substance from the accepted governing map
`docs/M3/central_integration/evidence/f04/cp01-r1-connected-boundary/C4_A5_A6_CORRECTED_MAP.md`
(blob `4a08c6cb…`-family record, unchanged), which is the record that states
`A6_INT_01_STRICT_RECONCILIATION_BEFORE_REUSE = OPEN_BLOCKING_APPLICABLE_REUSE`.

| # | Predicate (as accepted) | Current disposition |
|---|---|---|
| 1 | Authorized test-local exceptions only | `NOT_APPLICABLE_WITH_SOURCE_EVIDENCE` — no test-local exception mechanism exists |
| 2 | Every authoritative open failure fails | `OPEN_BLOCKING_APPLICABLE_REUSE` — not established; A06 does not test it |
| 3 | Missing authoritative attestations fail | `OPEN_BLOCKING_APPLICABLE_REUSE` — adjacent receipt predicate exists, but it is not this predicate |
| 4 | Exact identity + outcome correspondence | `OPEN_BLOCKING_APPLICABLE_REUSE` — only an adjacent pre/post snapshot predicate exists |
| 5 | Duplicate / contradictory / malformed / unmatched records fail | `OPEN_BLOCKING_APPLICABLE_REUSE` |
| 6 | Every material invalid record affects the verdict | `OPEN_BLOCKING_APPLICABLE_REUSE` — test-node conservation is **not** connection-population conservation |
| 7 | Parent/child attribution + population conservation | `OPEN_BLOCKING_APPLICABLE_REUSE` — not established for connection populations |

**All seven are preserved unchanged. None is claimed as verified.** Recovering them was possible from source; *qualifying* them in this environment was not.

## 3. Why qualification is blocked — the precise missing native dependency

Directive §2 requires, for A6_INT_01, that **actual managed SQLite open accounting come from the applicable authoritative instrumentation**, not from a test's invented ledger, and that producer/logger/verifier failures propagate. That instrumentation is bound to the qualified C13 native target.

| Required qualification element | Required value | Present on this host |
|---|---|---|
| Qualified runtime root | `/home/user/p1-runtime-d60r4a` | **ABSENT** |
| Qualified broker root | `/home/user/p1-broker-d60r4a` | **ABSENT** |
| Qualified evidence root | `/home/user/p1-evidence-d60r4a` | **ABSENT** |
| C13 runtime fingerprint | `1d3207178a95280b40c31096c029d9d68eb3dd9364a0b302509d5b66e659d2a0` | **not reproducible** |
| CPython | 3.12.12 | **3.11.2** |
| SQLite | 3.50.4 | **3.40.1** |
| OpenSSL | 3.0.20 | not the qualified build |
| zlib | 1.3.1 | not the qualified build |
| Mosquitto | 2.0.23 | **ABSENT** |
| Paho client (separate env) | 2.1.0 | **ABSENT** |
| P1 qualified executable | `f2b79f4580686f2c9b71614b335bb06bd35d9e1f` (tree `00fbfa908edb1cc0da76b8ddca8ef21e2c68f1d7`) | not installed |
| Immutable P1 input contract | `52ac9491aa1e709b891ce701b1f5580450216942e6fc74d306a0109f6d6cc84a` | pin **intact** in `tests/f04_a06_binding.py` |

**No C13 was forged. No pin was dynamically repinned. The guard was not relaxed. The runtime was not rebuilt to manufacture a status report.**

## 4. The A06 guard was executed and it refuses — evidence that it is intact

`tests/f04_a06_binding.py` (blob `010d05ab…`, unmodified) still pins:
`RUNTIME=/home/user/p1-runtime-d60r4a`, `BROKER=/home/user/p1-broker-d60r4a`,
`entry=f2b79f45…`, `contract=52ac9491…`, `FINGERPRINT=1d320717…`.

Executing its consumer `tests/test_f04_d40_a06_binding.py` on this host:

```text
5 passed, 4 failed
4 failures are environment errors: ModuleNotFoundError: No module named 'paho'
plus absent mandatory runtime directories
```

The failures are **not** a discovered source defect and **not** a relaxed guard: they are the guard correctly refusing to bind an environment that is not the qualified one. Consequence: the required **A06 10/10** live guard is **NOT MET** on this host. `A5_R1_Q02`'s wrapper pre-allocation/pre-spawn, containment, namespace conservation and producer/logger/verifier propagation at their applicable boundary therefore also remain **NOT_QUALIFIED_THIS_CHECKPOINT**.

## 5. What was deliberately NOT done

| Tempting but prohibited action | Status |
|---|---|
| Forge a C13 fingerprint | **NOT DONE** |
| Repin `tests/f04_a06_binding.py` to the host | **NOT DONE** |
| Broaden the guard's exceptions | **NOT DONE** |
| Substitute broker connection accounting for SQLite reconciliation | **NOT DONE** (explicitly prohibited) |
| Write a host-only "A6 reconciliation prototype" and call it qualification | **NOT DONE** — a host-only run at CPython 3.11.2 / SQLite 3.40.1 would not satisfy the mandatory native qualification, and presenting it as such would be exactly the vacuous-success pattern `A6_INT_01` exists to prevent |
| Activate an unqualified authority | **NOT DONE** |

## 6. Downstream consequence — this gates the G01 source increment

Directive §6 conditions the first real G01 increment on "exact P5 adoption review **and applicable A6 authority qualification**." Because A6 authority qualification is blocked by the absent native target:

- `G01_INCREMENT_IMPLEMENTED=DEFERRED_A6_QUALIFICATION_BLOCKED`
- **No shared-source file was modified**: `api/app.py`, `services/persistence.py`, `iot/f02_sessions.py`, `iot/f03_connected.py` are all **unchanged** (blobs identical to entry).
- No `services/g01/`, `scripts/g01/` or `tests/g01/` executable module was created, because creating one now would either duplicate authority or require inventing the owner-pending credential/membership policy (`A6-D03`, `A6-D04`, `A6-D07`) that the directive forbids.

This is a **gated deferral with a named cause**, not a scope reduction and not a stop instruction.

## 7. Exact dependency that unblocks A6_INT_01 (and therefore G01)

1. **Reallocate the qualified native target** (owner/Central authorized recovery): CPython 3.12.12, SQLite 3.50.4, OpenSSL 3.0.20, zlib 1.3.1, Mosquitto 2.0.23, Paho 2.1.0 in a separate client env, qualified native GL stack — using the immutable P1 input lock `52ac9491…` and the P1 executable `f2b79f45…` / tree `00fbfa90…`.
2. Recover/resume C01–C13 only as required; **verify the exported evidence and the actual new C13** (do not reuse `1d320717…` unless reproduced exactly).
3. Rebind the exact A06 and execute the **10/10** live guard.
4. Only then implement the seven-predicate managed-SQLite-open reconciliation (real authoritative instrumentation, causal discriminators for every rejection path, approved expected-negative population, complete valid population) and qualify it.
5. Then, and not before, the G01 shared-source increment may proceed — itself still gated on the owner decisions `A6-D03`, `A6-D04`, `A6-D07`.

## 8. Status ledger

```text
A6_FROZEN_REFS_VERIFIED=PASS (0b811b56…, accepted executable 400b2919…)
A6_SEVEN_PREDICATES_RECOVERED=PASS (7/7 preserved)
A6_INT_01=OPEN_BLOCKING_APPLICABLE_REUSE
A6_INT_01_NATIVE_QUALIFICATION=BLOCKED_QUALIFIED_TARGET_ABSENT
A6_GUARD_10_OF_10=NOT_MET (5 passed / 4 environment errors, paho + runtime roots absent)
A6_GUARD_INTEGRITY=INTACT_UNMODIFIED (010d05ab…)
C13_FORGED=FALSE · PIN_REPINNED=FALSE · GUARD_RELAXED=FALSE · RUNTIME_REBUILT=FALSE
A5_R1_Q02=NOT_QUALIFIED_THIS_CHECKPOINT
B23_SPECIFIC_NEGATIVE_CAUSE=NOT_ESTABLISHED (preserved)
G01_SHARED_SOURCE_INCREMENT=DEFERRED_A6_QUALIFICATION_BLOCKED
SHARED_SOURCE_FILES_MODIFIED=0
```
