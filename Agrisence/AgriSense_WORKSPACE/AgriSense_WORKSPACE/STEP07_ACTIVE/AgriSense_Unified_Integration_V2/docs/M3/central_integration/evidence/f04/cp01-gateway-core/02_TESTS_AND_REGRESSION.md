# CP01 Test, Causal-Control and Regression Evidence

All runs at the **tested candidate** `38192735cba9039cda60a700d52a07064ed70a8b`
(tree `d629793a674ad34f110219a5af0534541c03be95`), through the A3 wrapper
(`a3_run.py`, startup-suppressed launch, `-E -s -S -B`), qualified runtime
(CPython 3.12.12), fresh isolated stores, one deterministic clock.

Every count below is read from the committed JUnit XML, not from a summary line.

## 1. F04 CP01 population — 73 nodes

`junit_candidate-f04.xml` · `pytest_candidate-f04.log`

| Module | Nodes |
|---|---|
| `tests/test_f04_transport.py` | 34 |
| `tests/test_f04_authority.py` | 14 |
| `tests/test_f04_gateway.py` | 14 |
| `tests/test_f04_causal_controls.py` | 11 |
| **Total** | **73** |

```
tests="73" errors="0" failures="0" skipped="0"
A3_WRAPPER_FINAL: PASS   pytest exit: 0
```

No skip, no xfail, no deselection.

## 2. F03 full regression — 225 nodes (mandatory historical baseline)

`junit_candidate-f03-225.xml` · `pytest_candidate-f03-225.log`

Identical module set to the accepted EP-01-R1 baseline:
`test_f03_b07_matrix.py`, `test_f03_cp02_isolated.py`,
`test_f03_cp03_connected.py`, `test_f03_cp03_entry.py`.

```
tests="225" errors="0" failures="0" skipped="0"
A3_WRAPPER_FINAL: PASS   pytest exit: 0
```

Historical vs newly executed: the *population identity* is historical (same 225
mandatory nodes, none removed); the *execution* is new, performed in this
checkpoint at the candidate commit. 225 == 225: fully conserved.

## 3. F02 affected regression — 53 nodes

`junit_candidate-f02.xml` · `pytest_candidate-f02.log`

| Module | Nodes | Why it is affected |
|---|---|---|
| `tests/test_f02_b4_ingest.py` | 41 | the exact ingress path the gateway consumes |
| `tests/test_f02_b3_2_s3_r18_a06.py` | 12 | A06 reconciliation population |

```
tests="53" errors="0" failures="0" skipped="0"
A3_WRAPPER_FINAL: PASS   pytest exit: 0
```

One warning was emitted (`1 warning`); it is a pre-existing deprecation warning in
the accepted suite, visible in the log, and not produced by F04 code. It is not
counted as a failure and not hidden.

The EP-01-R1 785-node F02 evidence remains the baseline. Only the populations the
new consuming paths actually exercise were re-executed, per §12.

## 4. Causal controls — 8 mutations of new F04 guards

`mutation_sweep.json` · `mutation_sweep.py`

Mutations applied to **scratch copies only**. The accepted worktree and every
protected blob were never mutated — verified: all 11 protected hashes unchanged
before and after the sweep (see `03_SOURCE_PROVENANCE.md`).

| Mutant | File | Guard neutralised | Verdict |
|---|---|---|---|
| M1 | `f04_transport.py` | exact-`bytes` payload carrier | KILLED |
| M2 | `f04_principal.py` | unverifiable broker-claim refusal | KILLED |
| M3 | `f04_transport.py` | simulation-transport env guard | KILLED |
| M4 | `f04_gateway.py` | cwd = backend-root preflight | KILLED |
| M5 | `f04_gateway.py` | F01 structural precheck | KILLED |
| M6 | `f04_gateway.py` | transport dispatch honesty | KILLED |
| M7 | `f04_gateway.py` | wrong-delivery-kind routing | KILLED |
| M8 | `f04_principal.py` | principal/environment equality | KILLED |

```
TOTAL=8  KILLED=8  SURVIVED=0  NOT_APPLIED=0
```

### Honest note on M5

M5 **survived** the first control set. The reason was real: F02 maps malformed
bytes to the same `structure` stage, so attribution could not distinguish the
precheck. The control was rewritten to assert the precheck's actual load-bearing
property — zero `submit_ingest` calls for malformed input — and M5 is now KILLED.
The initial survival is recorded in `01_SUMMARY.md` §F-2 rather than discarded.

## 5. Positive controls go through the real path

No positive control is a mock:

- telemetry/heartbeat → `SimulationExecutor.submit_ingest` →
  `IngressSession.accept` → `f02_ingest._consume` → durable F02 write, with the
  receipt read back from the persisted row;
- ACK/result → `f03_connected.admit_connected_receipt` on a live admitted handle,
  resolving authority from the ledger and verifying the issued-wire digest;
- command → `f03_connected.submit_connected` + `bind_issued_wire`.

## 6. Negative controls prove cause and no side effect

Each negative asserts **both** the attributable stage **and** that durable state did
not change:

- stale binding revision → `authority`, `side_effect_attempted: false`,
  `iot_event` count unchanged;
- non-current session claim → `authority`;
- superseded credential version → `authority`;
- retired-after-session node → `authority`, no event written;
- unknown principal / ungranted channel → `authority`;
- malformed F01 → `structure`, zero executor calls, no event;
- wrong delivery kind → `bridge`, full row-count equality before/after.

## 7. Runtime identity

| Item | Value |
|---|---|
| Interpreter | `/home/user/agrisence-a3/runtime/venv/bin/python` (3.12.12) |
| `.pth` pin | `distutils-precedence.pth` `2638ce9e2500e572a5e0de7faed6661eb569d1b696fcba07b0dd223da5f5d224` |
| Launch | `-E -s -S -B`, suppression verified by the wrapper |
| `A3_WRAPPER_FINAL` | PASS on all three populations |

The runtime was **reused**, not rebuilt. A7's Python 3.11.2 was never used.

## 8. Failure that occurred and was fixed

The first wrapper invocation was refused:
`A3_DB_GUARD: FAIL`, `REASON: MISSING_REQUIRED_ENV`,
`APPLICATION_IMPORT_REACHED: NO`, `DATABASE_MUTATION: NONE_BY_GUARD`, exit 3.
This was the guard working correctly (I had not allocated an assignment lane). The
correct invocation uses `a3_run.py`, which allocates the lane. Retained here because
it is real evidence that the guard fails closed before any application import.
