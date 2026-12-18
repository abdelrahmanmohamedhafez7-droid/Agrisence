# GC-S17-R1 — final authority ordering closure

Additive to `../s17-cp05/`. Nothing in S15, S16 or S17 evidence was modified.

## 0. What Central found, and what was done

Central reproduced, with the real authorization module and separate G01 and F02 databases, a
G01 revocation committing **after successful correspondence and before an F02-like effect**,
and named two further gaps: the boundary revalidated only the G01 grant, never the live F03
authority; and the operational reader opens its own connection, so F02's `BEGIN IMMEDIATE`
holds no exclusion over the G01 store or the F03 ledger.

The correction is deliberately the smallest one that makes the ordering enforceable rather
than merely recent:

| # | amendment | file |
| --- | --- | --- |
| 1 | the boundary re-reads the **live F03 authority** and compares node, device, credential, boot, session, binding revision and authority revision against the sealed authorization | `iot/f02_g01_authorization.py::require_live_authority_agreement`, called from `iot/f02_ingest.py` inside the transaction |
| 2 | the sealed authorization carries the **G01 grant identity** (`binding_id`) and the durable re-read compares it, so a grant revoked and replaced with identical scope *and* identical revision values is not silently reused | `services/g01/device_authority.py::admit_authenticated_principal` (receipt), `iot/f02_g01_authorization.py::require_durable_g01_agreement` |
| 3 | the interval between the last authority read and the F02 commit is **excluded** by the authority store's own mechanism: `binding_ordering_guard` takes the existing allocation admission plus `BEGIN IMMEDIATE` on the G01 database — the same lock every G01 mutation takes — and F02 holds it across `COMMIT` | `services/g01/device_authority.py::binding_ordering_guard`, `iot/f02_ingest.py::_AuthorityOrdering` |
| 4 | the operational executor refuses to open without the live reader and the guard, exactly as it already refused without the binding reader | `iot/f02_b23_executor.py`, wired in `iot/f04_supervised_gateway.py` |

No second registry, no new table, no second credential issuer, no new lock type, no storage
redesign. F02's rejection code, audit rows, replay behaviour, cursor semantics and exact-byte
binding are unchanged; the refusal is still F02's own `not_authorized` with no attempt row.

## 1. The ordering model, stated precisely

The protected admission boundary is: **the last authority read inside F02's write
transaction, held under the G01 writer exclusion, through F02's `COMMIT`.**

* A G01 mutation that commits **before** the guard is acquired is observed by the reads
  performed inside it → refusal.
* A G01 mutation **attempted inside** the guard cannot commit (the store's own write lock is
  held by the boundary) → it is refused and the caller retries; it is never ignored.
* A G01 mutation committed after the delivery's commit is ordered after it, and both are
  durable and dated.
* F03 transitions: in the operational path the gateway holds the F03 **admitted lease for its
  whole run**, so a transition from any other process is refused by that lease for the entire
  window; the boundary additionally re-reads the live F03 row so that anything that did move
  before it is refused.

Named residual, not hidden: `F03_WRITE_EXCLUSION_IN_NON_GATEWAY_CONSUMERS` — the guard
itself excludes G01 writers only. A hypothetical operational consumer that did not hold the
F03 admitted lease would not exclude F03 writers across its commit. The product's only
operational consumer is `f04_supervised_gateway`, which holds that lease for its lifetime;
this is stated rather than assumed away, and it is why the F03 half is evidenced by the lease
plus the live re-read rather than by the guard.

Second named residual: an authority mutation attempted inside the interval is **refused**
(the accepted stores connect with `timeout=0`), not queued. That is a deliberate choice: a
retry is cheaper than a blocking lock held across a commit, and a refusal is never a
mutation.

## 2. Deterministic causal evidence

All controls use the real stores; every wait is a test-owned `threading.Event`.

| # | control | what it establishes | how the pause is placed |
| --- | --- | --- | --- |
| 1 | `test_a_f03_revocation_after_gate_authorization_refuses_the_delivery` | G01 and F02 untouched, only F03 moved: refused, no attempt, no observation | the gate receipt is issued while F03 is current; the revocation commits before submission |
| 2 | `test_f03_supersession_during_a_paused_delivery_is_refused_then_recovers` | an F03 supersession committed **while the delivery is paused inside the boundary** is refused; then recovery at a new epoch, same process, no restart | pause before the boundary's F03 read |
| 3 | `test_a_g01_revocation_inside_the_interval_cannot_commit` | after the **final** authority read the Owner's revocation cannot commit; the attempt fails, the grant is still live, the delivery then commits, and the same revocation succeeds afterwards | pause after the final live read, revocation attempted from another thread |
| 4 | `test_the_same_interval_is_enforced_across_two_processes` | the same exclusion holds against a **separate process**: its revocation fails with the lock the guard holds, the grant stays live, the delivery commits, and the same process can revoke once the interval closes | pause after the final live read, revocation attempted by a real subprocess |
| 5 | `test_a_f02_session_transition_is_ordered_by_f02s_own_transaction` | the F02 half still orders itself at its own boundary: a superseded session claim is refused before any mutation, and recovery needs no restart | F02 advanced through its own lifecycle |
| 6 | `test_a_replaced_identical_grant_is_not_accepted_by_grant_identity` | revoke + re-grant with **identical farm, plot and revisions** produces a new grant that the stale authorization does not match; the replacement's own authorization is admitted | the replacement is granted from the live revisions |
| 7 | `test_a_guard_held_in_another_process_is_taken_by_the_supervised_boundary` (operational, real broker and real gateway child) | the **supervised** process takes the same cross-process exclusion: with the parent holding the guard, a delivery reaching the child's boundary is refused with nothing persisted, and after release the same running gateway admits the next delivery | the parent holds the real guard for longer than the child's bounded acquisition |
| 8 | `test_a_refused_interval_leaves_no_durable_trace_and_no_replay_disclosure` | a refused delivery leaves no attempt row, no observation, no cursor advance, no correspondence report, and cannot be disclosed as a replay; the same frame is later accepted once and duplicates once | refusal at the boundary |

Executor-shape controls (in `tests/test_f02_g01_authorization.py`): an operational executor
cannot be opened without the binding reader, without the live F03 reader, or without the
ordering guard.

## 3. Native campaign

Frozen candidate: `1267b623944d986add150753a918d681b9f6f164`, tree
`fd732d1f9fae4ffdbea954afe387747f349235ec`. Runner and environment:
`s17-r1/run_campaign.sh` (identical environment block to S17; no runtime change).

| suite | file | tests | result |
| --- | --- | --- | --- |
| `tests/g01` (full, incl. operational gateway and A6 reconciliation) | `junit-g01-native.xml` | 370 | PASS |
| F02 affected + the seven new ordering controls | `junit-f02-native.xml` | 231 | PASS |
| F04 gateway / connected authority / supervised / D50 / D52 | `junit-f04-native.xml` | 41 | PASS |
| B07 matrix | `junit-b07-native.xml` | 17 | PASS |
| A06 (live identity + 9 negative controls) | `junit-a06-native.xml` | 10 | PASS |

**669 tests, 0 failed, 0 errors, 0 skipped.**

Runtime: `/home/user/p1s17-runtime` + `/home/user/p1s17-broker`, fingerprint
`2fcde1483f6fc16b88b3dbe15521e4188fe1a294ddc4ad84a95ae408d300f860`, 73,340 entries —
verified before execution (`fingerprint-before.json`), verified identical after
(`fingerprint-after.json`). The target survived and was **not** rebuilt.

`A6_APPLICABLE_RECONCILIATION`: `tests/g01/test_a6_integration.py` (13) ran inside the g01
suite and passed; A06 mandatory binding 10/10 passed against the same target.

## 4. What this campaign does not claim

* It does not claim cross-database atomicity. It claims a defined admission boundary with an
  exclusion the stores themselves enforce for the G01 side, plus an F03 lease that the
  operational path holds for its lifetime, plus a live re-read that refuses anything that
  moved before the boundary.
* It does not claim a mid-operation observation of a **cross-process F03** transition inside
  a supervised gateway: that transition cannot occur while the gateway holds the lease, and
  the control proves the lease is taken, not that a transition was seen mid-flight.
* It does not re-run or re-derive the S17 evidence; `../s17-cp05/` stands unchanged.

## 5. Terms

Returned in the message accompanying this packet, from the §7 block, with
`G01_ACCEPTED=FALSE_PENDING_CENTRAL_REVIEW` and `G02_STARTED=FALSE` unchanged.
