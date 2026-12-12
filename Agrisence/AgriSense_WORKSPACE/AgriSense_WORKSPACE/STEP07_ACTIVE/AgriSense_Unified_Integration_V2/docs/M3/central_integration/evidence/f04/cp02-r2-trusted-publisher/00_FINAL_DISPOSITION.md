# CP02-R2 — Final Disposition

**Checkpoint:** F04 CP02-R2 — FINITE TRUST PUBLISHER FINAL CLOSURE
**Outcome:** `F04_CP02_SECURE_BROKER_ACCEPTANCE_CANDIDATE`
**Published to:** `refs/heads/arena/b7904c38-agrisence` (fast-forward, no force)

---

## 1. What was wrong in R1, in one sentence

R1 read the publisher's identity from the **subscriber's** TLS peer subject, which proves who
the receiver is talking to — not who sent the message — so it could not distinguish "device-one
published this" from "the gateway connected on behalf of device-one".

## 2. What R2 does instead

Adopts A7's verified primitive — `mosquitto_client_username(ed->client)` inside a
`MOSQ_EVT_MESSAGE` callback — as a **separately owned** CP02 plugin that rewrites a matched
publish into `f04/trusted/<source>` with the broker-derived publisher, the observed source
topic, and the raw bytes base64'd verbatim.

| Element Central required | Status |
|---|---|
| Broker-owned publisher identity | **verified** — T1, T2, T5 |
| Trusted forwarding provenance | **verified** — `broker_forwarded_authenticated_publisher` |
| Exact application-byte preservation | **verified** — T5, `b'\x00\x01\xfe\xff\r\n{"not":"json"}\x7f'` |
| Observed source topic | **verified** — T5, T6 |
| Connection/session correspondence | **verified** — envelope built inside the publishing connection's callback |
| Server-owned credential-version mapping | **verified** — `EnrollmentMapping`; envelope carries none |
| Freshness / remaining expiry | **verified** — Message Expiry Interval preserved; `test_R4` carried |
| Protected trusted namespace | **verified** — T3, broker journal `Denied PUBLISH from forge-T3` |
| Rejection of device-controlled identity | **verified** — T2 (forged client id, payload, user properties) |
| Actual managed F02 authority | **verified** — K control through a real `SimulationExecutor` |

## 3. Execution-flow correction (accepted)

CP02-R1's claim that the checkpoint "never enters `submit_ingest`" was **false** — the K control
calls `Gateway.ingest`, and `iot/f04_gateway.py:359` submits into F02. Four mechanisms were
conflated and are now named separately: receipt authority, telemetry ingress, worker entry,
connection reconciliation. CP02 enters ingress and reconciliation; it never enters the F02-B23
**worker ownership gate**, which is what the A6 residual concerns. Full analysis:
`02_EXECUTION_FLOW_CORRECTION.md`.

## 4. A5/A6 final disposition

| Predicate | Disposition | Blocks |
|---|---|---|
| `A5_R1_Q02` reuse question | `NOT_APPLICABLE_WITH_SOURCE_AND_EXECUTION_EVIDENCE` | nothing in CP02 |
| `A5_R1_Q02` lane acceptance | `OPEN_BLOCKING_APPLICABLE_REUSE` (governance act) | the lane's closure paperwork only |
| `A6_INT_01` as reuse precondition | `OPEN_BLOCKING_APPLICABLE_REUSE` | representing F04 reconciliation as accepted downstream reuse |
| CP02's own connection-attestation reconciliation | **`VERIFIED_WITH_CAUSAL_EVIDENCE`** | — |

Retained downstream obligations: **RT02, A2, A4**.

## 5. Population accounting

| Set | Nodes | Result | Provenance |
|---|---|---|---|
| Isolated F04 | 153 | 0 fail, 0 skip | **re-executed** (unaffected; verified unchanged) |
| Broker F04 carried | 40 | 0 fail, 0 skip | **re-executed** |
| Broker F04 new T | 13 | 0 fail, 0 skip | **new this checkpoint** |
| F02 assigned | 53 | 0 fail | **re-executed** |
| F03 | 225 | 0 fail | **re-executed** |
| F01 contracts | 382 | 0 fail | **re-executed** — proves `conftest.py` scoping did not alter historical suites |

Disjointness preserved: the 13 new nodes are in one new module
(`test_f04_trusted_publisher.py`) that appears in neither prior list. Isolated 153 and broker 53
share no module. Accounting: 153 + 53 = 206 F04 nodes, 0 overlap.

Carried evidence is labelled carried. Nothing carried is relabelled as new.

## 6. Mutations on the new mechanism

| Mutant | Result |
|---|---|
| `M-R2-1` publisher from `mosquitto_client_id` instead of `mosquitto_client_username` | **KILLED** — T1, T2, T5 |
| `M-R2-3` devices granted `topic write f04/trusted/#` | **KILLED** — T1, T2, T3, T5 |
| `M-R2-2` explicit ACL deny deleted | **NO-OP, not a survivor** — the ACL is default-deny, so deleting an explicit denial grants nothing. Recorded rather than counted. |

No unrelated failure was counted as a kill.

## 7. Preserved environment

**This file cannot name the commit that contains it** — writing that hash into the file changes
the hash. Identity is therefore recorded in two parts: the immutable identity where everything
was tested, and the relation that makes the published commit equivalent to it.

| | Identity |
|---|---|
| **TESTED commit** — every test, mutant and probe ran here | `fb42770e5b3169f119c3c89234cf106c8376a11c` |
| **TESTED tree** | `65897ee3d7b5f7281ba99d4b6fc51056e737f0ca` |
| Relation of the published tip to it | **descendant by documentation-only commits** |
| Proof of equivalence | `git diff fb42770e..<published tip> -- iot/ scripts/ tests/` is **empty** |

Every commit after `fb42770e` touches exactly two files — this disposition and
`07_EVIDENCE_MANIFEST.txt`. No test, plugin source, build script, adapter, verifier or harness
differs between the tested tree and the published tree, so the published tree exercises exactly
the code that was tested.

| Item | Value |
|---|---|
| Merge base | `9c7f748259ee19f7634b79a1fe3b891a67b5bbf0` |
| Commits | 8 carried R1 + 3 R2 — **0 merges**, linearly descended from the merge base |
| Delta vs merge base | 50 files |
| A7 | refs `e6238be9` / `f0ec82ad`, plugin blob `5f28c654…` — **untouched; 0 A7 paths in delta** |
| Plugin artefact | `7b2ecec4fa64be8c96888124d3928b3fdb3cd58184ce2402c8009c576cc8da33` |
| A3 runtime | `75d305cf99…` MATCH (123 entries) |
| mosquitto / paho / Python | 2.0.23 / 2.1.0 / 3.12.12 |

The recovery bundle's path, size and digest are reported at delivery, outside the repository,
for the same reason: a bundle containing the commit that names it cannot name itself.

## 8. Publication readback (independent clone, not the working repo)

Read back from a fresh bare clone of the remote, not from the working repository.

| Readback | Result |
|---|---|
| Published tip equals the remote tip | **yes** — both resolve to the same commit |
| Published tip is a linear descendant of the merge base | **yes**, 0 merges |
| `iot/`, `scripts/`, `tests/` identical to the tested commit | **yes** — empty diff |
| Evidence bytes (`01_…MECHANISM.md`) | `793c14b0257345fefa0603bfc920b406d66fe254e6d0729bc10de5ba09c21446` — **identical** to the tested file |
| Plugin source `.c` | `aa5248c0c97f04fc7c227a6c2cf6ede6…` — **identical** |
| Build script `.sh` | `92d424aa8700c82456a710b5ed122a1d…` — **identical** |
| T control module | `6202da9d4ad3254d8d0401069cd605f0…` — **identical** |
| Non-target refs | 41 before, 41 after, **zero changes** |

## 9. Non-claims

- Not production security qualification. Loopback listener, per-test PKI, feasibility adapter.
- Not a production broker-configuration claim: the adapter uses `MOSQ_EVT_MESSAGE` payload
  rewriting, which proves the primitive, not a deployment topology.
- No A7 re-execution, no A7 merge, no A7 authority import, no consumed authorization reopened.
- No historical A6 closure. No parent/child connection-population conservation.
- No `mosquitto_*` symbol from the broker that was not independently observed to exist.
- A broker PUBACK remains neither acknowledgement nor domain completion.
- CP03 not started; no parallel work; no merge; no physical actuation.
