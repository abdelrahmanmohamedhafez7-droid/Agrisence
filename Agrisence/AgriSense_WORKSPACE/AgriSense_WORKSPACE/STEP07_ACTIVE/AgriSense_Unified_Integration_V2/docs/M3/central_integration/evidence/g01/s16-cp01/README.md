# GC-S16 CP01 — the S15 mismatch, reproduced against the code path

Entry `892463466989e271b37bb428116ebbc850567371` / tree
`57d23b03ec1c8df8e0b07a300df9a2327c6261f4` (the S15 evidence commit, unchanged).
`EXECUTION_REF=arena/92fe256e-agrisence`.

## 1. What Central found, stated exactly

`tests/g01/test_operational_gateway_g01.py::test_a_superseded_binding_revision_refuses_then_recovers_without_a_restart`
(S15 form) did this:

1. advanced the F03 live authority to `binding_revision=2` **before** starting the child;
2. observed a refusal of a frame carrying `binding_revision=1`;
3. revoked the stale G01 binding and re-granted at `binding_revision=2`;
4. published `telemetry_frame(sequence=1, event_id=good, ...)` — with the **default
   `revision=1`, `boot='b1'`, `session='s1'`** — and asserted the resulting commit.

Step 4 was read as "recovery". It is not. The frame named binding revision 1 while the
authority the gate had just issued was revision 2.

## 2. Why every authority was individually satisfied

| Authority | What it compared | Result on the S15 frame |
| --- | --- | --- |
| F02 ingress (`f02_ingest._session_authority`) | the session's pinned `binding_revision` with `message.binding_revision` | 1 vs 1 → pass. F02's binding revision was **never advanced** in S15, so its session stayed pinned at 1. |
| F02 session read (`f02_sessions.Sessions.authorize_session`) | `row[2] != revision` i.e. the session's pinned revision with the *currently active* binding revision | 1 vs 1 → pass, for the same reason |
| G01 gate (`services/g01/device_authority.admit_authenticated_principal`) | the F03 live authority (`boot`, `session`, `credential`, `binding_revision`, `authority_revision`) with the ownership grant | 2 vs 2 → pass, after the re-grant |
| **the wire claim vs either authority** | *nothing* | 1 vs 2 → **never compared** |

Two independently owned counters were both internally consistent and the delivery was
admitted. This is exactly the failure mode Central named: the pass demonstrates admission
across an F03/G01 ↔ F02 correspondence boundary, not correspondence.

The two counters are not interchangeable and this evidence does not treat them as such:
G01's `authority_revision` is a grant revision, F03/F02's `binding_revision` is the node
binding revision, and F02's `credential_version` is a credential-row version.

## 3. Reproduction status — measured, not asserted

| key | value |
| --- | --- |
| `S15_MISMATCH_REPRODUCED_NATIVELY` | **FALSE** — no qualified runtime in this sandbox (below) |
| `S15_MISMATCH_CONFIRMED_BY_SOURCE` | TRUE — §1/§2, from the S15 test text and the two authorities' comparison sites |
| `S15_EVIDENCE_ALTERED` | FALSE — `../s15-cp01`, `../s15-cp02`, `../s15-cp03` untouched; the historical JUnit files are byte-identical |
| `PROBE_EXECUTED` | TRUE on a **non-qualified** interpreter: `s16_cp01_probe.json` — 12/12 cases of the production function, `qualification=NON_QUALIFIED_INTERPRETER` |
| `QUALIFIED_RUNTIME` | **ABSENT** |
| `RUNTIME_UNMODIFIED` | **UNVERIFIABLE_ROOT_ABSENT** (no fingerprint can be taken; nothing was installed or reconstructed) |

Measured environment (this is the report, not an excuse):

```
$ ls /home/user
Agrisence
$ ls -d /home/user/p1s10-runtime /home/user/p1s10-broker /home/user/p1s10-evidence
ls: cannot access ...: No such file or directory      (identical for agrisense-a3)
$ /usr/bin/python3 -c 'import sys; print(sys.version)'
3.11.2 (main, Apr  8 2026, 01:58:00) [GCC 12.2.0]
$ /usr/bin/python3 -c 'import rfc8785'   -> ModuleNotFoundError
$ /usr/bin/python3 -c 'import paho'      -> ModuleNotFoundError
$ /usr/bin/python3 -c 'import fastapi'   -> ModuleNotFoundError
$ /usr/bin/python3 -m pytest --version   -> No module named pytest
```

Runtime reconstruction and dependency installation are prohibited, so no native G01/F04/A06
quantity exists in this session. **No test in this campaign was run under the qualified
runtime, and no pass is claimed from any run.**

## 4. The concurrency limitation, established as a fact about this code

§4 asks for the process scope of the ordering device and for real ordering boundaries.

| key | value |
| --- | --- |
| `AUTHORITY_LEASE_REGISTRY` | **in-process only** — `iot/f04_connected_authority.py:222`; per-node `threading.RLock` + generation counter, one registry per executor per process (`_EXECUTOR_REGISTRY_GUARD`, `:293`), no file lock, no database table. Its own docstring already says so. It cannot order an independent process or a second connection writer. |
| `S15_REVISION_CONTROL_LABEL` | **not concurrent** — it advances F03 *before* the child process starts, then publishes into a running gateway. Correctly **between-delivery**, not concurrent. |
| `S15_REVOCATION_CONTROL_LABEL` | **not concurrent** — the revocation is committed by the test process between two deliveries; the gateway is idle at that moment. Correctly between-delivery. |
| `REAL_LINEARIZATION_POINT_1` | `Gateway.ingest`: the gate call (`authorize_delivery` → `Authority.protected_operation`, G01 SQLite `BEGIN IMMEDIATE` … `COMMIT`) completes, then `SimulationExecutor.submit_ingest` runs F02's own `BEGIN IMMEDIATE` … `COMMIT`. Two independent durable writers, one after the other, with a window between the two commits. |
| `REAL_LINEARIZATION_POINT_2` | F02's executor: every `Sessions`/`Registry`/ingress operation runs on the executor's single owner thread, so an F03 transition *submitted before* an ingest is committed before it. This is queue serialization plus SQLite write transactions, not a new mechanism. |
| `TRANSITION_WINS_DIRECTION` | provable for F03-owned authority: F02 re-reads session/credential/binding revision **inside** its write transaction, so a revocation ordered before the ingest refuses the ingest with no protected effect. |
| `ADMISSION_WINS_DIRECTION` | provable in the same way: an ingest ordered before the revocation commits, and the later deliveries observe the new authority. |
| `NAMED_RESIDUAL_R1` | a **G01-only** revocation committing inside the window between the gate's commit and F02's commit is not observed by F02 (F02 rechecks only F02-owned authority; the G01 grant lives in the G01 database). The correspondence requirement narrows this window but does not close it. |
| `NAMED_RESIDUAL_R2` | a revocation committed by a **different process** is not ordered by `AuthorityLeaseRegistry` at all; the gate re-reads G01 on every delivery, so it is observed at the *next* gate call, and not necessarily inside the current inflight window. |

Smallest proposed correction (not implemented, and not claimed as done): extend the
correspondence requirement so the G01 `authority_revision` the gate authorized is re-checked
inside F02's ingest write transaction — a read-only projection of the G01 binding row under
the same transaction, or a durable per-node authority lock shared by the G01 and F02 writers.
Both add a cross-store coupling or a new durable object, so both are **Central's decision**,
not a local edit.

## 5. What CP01 does *not* claim

* No paused-at-the-boundary delivery was driven; `PAUSED_DELIVERY_CONTROL=NOT_EXECUTED`
  (no runtime, and no production pause seam was added: a test-only seam at the executor
  boundary is the only form that would not be a second authority mechanism).
* No cross-process ordering is claimed, in either direction.
* No qualified counts exist for this campaign.
