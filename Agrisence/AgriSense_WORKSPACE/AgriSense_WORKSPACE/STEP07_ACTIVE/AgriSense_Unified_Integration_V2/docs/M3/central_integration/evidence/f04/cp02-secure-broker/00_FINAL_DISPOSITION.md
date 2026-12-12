# F04 CP02-R1 — Final Disposition

**Checkpoint:** `F04_CP02_R1_FINITE_ACCEPTANCE_CLOSURE`
**Local candidate:** `59f12513` (tree `49207509f33e3899d66a3c153c64bb75533ad548`) + this stretch's commits
**Authorized publication target:** `refs/heads/arena/b7904c38-agrisence` — **remote still `9c7f7482`, untouched**
**Publication:** **WITHHELD.** No push, no PR, no merge, no force-push, no new remote branch.

---

## DISPOSITION

# `F04_CP02_READY_FOR_EXACT_PUBLICATION_REVIEW`

Every mandatory applicable predicate is established. Two items remain **open** and are
**non-blocking for CP02 publication review** because neither is a CP02 deliverable:
`A6_INT_01` (carried historical residual) and `A5_R1_Q02` lane acceptance (a governance act).
Both are reported, neither is claimed. See §4.

---

## 1. What changed in this stretch

| Change | Why |
|---|---|
| **Closed item K** — `tests/test_f04_broker_to_f02_chain.py` (new) | The one genuinely missing mechanism: an unbroken real broker → gateway → real F02 admission chain. Central authorized one focused control; this is it. Mutation-verified twice. |
| **Fixed a real fixture defect** — `tests/conftest.py` autouse verifier reset | `install_attestation_verifier` refuses to replace an installed verifier (correct: two definitions of "authenticated" means the weaker one wins). That made the verifier process-global, so a test installing its own failed because a *previous* test's verifier was still installed — a failure with nothing to do with what it was proving. |
| **F02 root cause established** — `02_F02_FAILURE_ROOT_CAUSE.md` (new) | `api/app.py:421` constructs a live `GreenhouseStore` at **module import**. Any process importing the API module creates the default database. Causal discriminator: redirecting `AGRISENSE_DB_PATH` moves the file and the default stays absent. |
| **A5/A6 disposition rebuilt from authoritative texts** — `05_A5_A6_DISPOSITION.md` (new) | Built from `02_CENTRAL_DECISIONS_AND_REUSE_QUALIFICATIONS.md` and `05_authority_map.md` §5.4, not from CP01 summaries. |
| **Stage A–E evidence recovered** — `04_STAGE_A_E_ACCEPTANCE_EVIDENCE.md` (new) | 15 items with implementation path, actual node IDs, actual result, observation and limitation. |

## 2. Test populations — measured, from committed JUnit

| Population | JUnit | tests | failures | errors | **skipped** |
|---|---|---|---|---|---|
| F04 isolated (no paho on path) | `junit-isolated.xml` | **153** | 0 | 0 | **0** |
| F04 real broker | `junit-broker.xml` | **40** | 0 | 0 | **0** |
| F02 affected, assigned store | `junit-f02-isolated-contract.xml` | **53** | 0 | 0 | **0** |
| F02 affected, combined unassigned (historical) | `junit-f02.xml` | 53 | **1** | 0 | 0 |
| F03 | `junit-f03.xml` | **225** | 0 | 0 | **0** |

**Node conservation:** F04 isolated 153 (9 disjoint modules) + F04 broker 40 (5 disjoint
modules) = 193, zero module overlap. F02 = 12 + 41 = 53 on both trees. F03 = 225.

The broker population grew from 39 to **40** because the K control was added. **The
previously reported "39/39" was correct for the population as it existed then**; it is now 40.
Both numbers are recorded rather than the old one being quietly revised.

## 3. Mutation inventory — 33 mutants, 33 killed

```
total: 33    KILLED: 33    survived: 0    invalid: 0
```

New this stretch:

| Mutant | Kills |
|---|---|
| `K_attestation_redemption` | 3 failed — single-use redemption, guessed id, principal/credential binding |
| `K2_environment_gate` | 1 failed — broker context admissible outside `broker` environment |
| `S1_mqtt311_connect_kwargs` | 1 failed — 3.1.1 path forwarding MQTT5-only keywords |
| `S3_acl_device_read_scope` | 1 failed — wide read ACL |
| `S4_acl_device_write_scope` | 1 failed — wide write ACL |
| `A2_absent_executor_guard` | 1 failed — absent authority surfacing as a clean rejection |

One attempted mutant was **rejected, not recorded as a survivor**: deleting an assertion
cannot make a test fail, so it mutates no behaviour. The behaviour was mutated instead (S3/S4).

## 4. Predicate disposition

| Predicate | Disposition |
|---|---|
| A connected authority ordering | **VERIFIED_WITH_CAUSAL_EVIDENCE** |
| B concurrent revocation before receipt effect | **VERIFIED_WITH_CAUSAL_EVIDENCE** |
| C durable receipt reconciliation after uncertainty | **VERIFIED_WITH_CAUSAL_EVIDENCE** |
| D current F02 authority before outbound dispatch | **VERIFIED_WITH_CAUSAL_EVIDENCE** (scoped: F03 recorded authority at the outbox gate) |
| E fresh command creation through the normal entrypoint | **VERIFIED_WITH_CAUSAL_EVIDENCE** |
| F command kind / route / expiry | **VERIFIED_WITH_CAUSAL_EVIDENCE** |
| G stable server-owned receipt source identity | **VERIFIED_WITH_CAUSAL_EVIDENCE** |
| H broker-authenticated publisher mechanism | **VERIFIED_WITH_CAUSAL_EVIDENCE** — with the H3 caveat below |
| I TLS and ACL enforcement | **VERIFIED_WITH_CAUSAL_EVIDENCE** |
| J exact application-byte preservation | **VERIFIED_WITH_CAUSAL_EVIDENCE** |
| **K real broker-to-F02 admission** | **VERIFIED_WITH_CAUSAL_EVIDENCE** — closed this stretch |
| L real outbound command and receipt path | **VERIFIED_WITH_CAUSAL_EVIDENCE** |
| M QoS1 duplicate and reconnect | **VERIFIED_WITH_CAUSAL_EVIDENCE** |
| N retained-message and expiry controls | **VERIFIED_WITH_CAUSAL_EVIDENCE** |
| O possibly-sent non-retry | **VERIFIED_WITH_CAUSAL_EVIDENCE** |

### 4.1 The H3 caveat — reported, not papered over

`CP02_PREPARATION_UPDATED.md` §2 required "the broker's own authentication decision, obtained
**out-of-band** from the connection". Three of its four sub-requirements are met exactly
(certificate subject bound to the connection; per-connection single-use nonce; refusal when no
authentication is reported). The first is met in a **weaker form**: the adapter observes TLS
facts on an authenticated connection and the verifier decides — there is no Mosquitto
`auth-plugin` callback.

Because `require_certificate true` + `use_identity_as_username true` make the broker's
authentication decision and the certificate subject the **same fact**, this is not a
soundness hole for *identity*. It does mean the attestation is a reconstructed decision rather
than an independent broker-side signal. **This is the one place CP02 is weaker than its own
written specification**, and it is disclosed rather than counted as satisfied.

### 4.2 The two open items, and exactly what they block

| Open item | Blocks | Does not block |
|---|---|---|
| `A6_INT_01` full strict-reconciliation predicate | Reuse of F04's reconciliation as *established applicable reuse* downstream. The residual is a negative-cause question about the F02-B23 worker entry (`ACTUAL_WORKER_ENTRY_REFUSAL=OWNERSHIP_GATE`; `B23_SPECIFIC_NEGATIVE_CAUSE` **not** established). | CP02 publication review. CP02 never enters the worker path — it stops at `authorize_session`, not `submit_ingest`. Proven from execution flow in `05_A5_A6_DISPOSITION.md` §5. |
| `A5_R1_Q02` lane Central acceptance | The lane's own closure paperwork (governance act). | Everything in CP02 — CP02 reuses nothing from that wrapper. Its *reuse question* was already answered at byte level, and CP02 re-verified all 13 protected blobs MATCH. |

## 5. Protected blob identities — all MATCH

```
iot/f01_contracts.py       33b3d633    iot/f03_connected.py   5142eea4
iot/f02_ingest.py          8d42790c    iot/f03_schema.py      076f9773
iot/f02_b23_executor.py    0e5c803f    iot/f03_wire.py        da9f8d5b
iot/f02_b23_validation.py  2b903ade    iot/f03_ledger.py      c7f87495
iot/f02_sessions.py        bcead1bf    iot/f03_outbox.py      4b8340b9
rules/common.py            dd94c671    rules/rule3_dynamic.py 5e898d12
```

Enforced in-process by
`test_f04_reuse_predicates.py::test_a5_relevant_blobs_are_unchanged_by_cp02` (5 passed).

## 6. Runtime and transport environment

| Item | Value |
|---|---|
| Qualified runtime | A3 CPython 3.12.12, `pip freeze --all` 123 entries, sha256 `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597`, `pip check` clean |
| `paho` in A3 | **absent** (`import paho` → `ModuleNotFoundError`) |
| Broker | **mosquitto 2.0.23**, built at `/tmp/mqbuild/mosquitto-2.0.23/src/mosquitto`, injected via `F04_MOSQUITTO`; binary SHA-256 captured per run in `BrokerRun.binary_sha256` |
| Client | **paho-mqtt 2.1.0**, injected via `PYTHONPATH` from `/home/user/f04-broker-venv/lib/python3.12/site-packages` |
| Protocol per scenario | MQTT 5 (`mqtt5`) for identity/session/QoS controls; MQTT 3.1.1 (`mqtt311`) for the 3.1.1 connect-path control; `mqtt3.1` used only as a **refused** value in `test_adapter_does_not_conflate_mqtt_versions` |
| Transport dependency inventory | mosquitto binary (path + per-run SHA-256), paho 2.1.0, OpenSSL via the A3 build, generated PKI under `tmp_path` (never committed) |

## 7. Source and evidence inventory

### 7.1 Exact changed-path list: authorized entry `9c7f7482` → candidate (no wildcards)

Production (8): `iot/f04_broker_verifier.py`, `iot/f04_connected_authority.py`,
`iot/f04_gateway.py`, `iot/f04_mqtt_adapter.py`, `iot/f04_mqtt_principal.py`,
`iot/f04_principal.py`, `iot/f04_tls.py`, `iot/f04_transport.py`

Helper (2): `scripts/f04_broker/__init__.py`, `scripts/f04_broker/broker_harness.py`

Tests (12): `tests/conftest.py`, `tests/f04_broker_support.py`, `tests/test_f04_authority.py`,
`tests/test_f04_broker_integration.py`, `tests/test_f04_broker_to_f02_chain.py`,
`tests/test_f04_broker_verifier.py`, `tests/test_f04_connected_authority.py`,
`tests/test_f04_connected_lifecycle.py`, `tests/test_f04_mqtt_adapter.py`,
`tests/test_f04_mqtt_principal.py`, `tests/test_f04_mqtt_reconnect.py`,
`tests/test_f04_mqtt_tls_acl.py`, `tests/test_f04_reuse_predicates.py`,
`tests/test_f04_transport.py`

Evidence: `docs/M3/central_integration/evidence/f04/cp02-secure-broker/`

**No F01, F02, F03, `rules/`, `services/`, API, schema or migration path was modified.**
Verified by the pinned blobs in §5 and by the path list itself.

### 7.2 Are the 153 and 40 populations disjoint?

**Yes, proven by module set, not asserted.**

```
isolated modules (9): test_f04_gateway, test_f04_transport, test_f04_authority,
  test_f04_causal_controls, test_f04_connected_lifecycle, test_f04_connected_authority,
  test_f04_broker_verifier, test_f04_mqtt_principal, test_f04_reuse_predicates
broker modules (5):   test_f04_mqtt_adapter, test_f04_mqtt_tls_acl,
  test_f04_broker_integration, test_f04_mqtt_reconnect, test_f04_broker_to_f02_chain
overlap: none
nodes: 153 + 40 = 193
```

### 7.3 Evidence manifest (bytes + SHA-256)

Regenerate with:
```bash
cd <evidence dir> && for f in *; do printf '%-38s %8s  %s\n' "$f" "$(stat -c%s "$f")" \
  "$(sha256sum "$f" | cut -d' ' -f1)"; done
```
The committed manifest is `07_EVIDENCE_MANIFEST.txt`; it lists every artifact in this
directory with its byte size and SHA-256.

### 7.4 Portable recovery

See `03_RECOVERY_AND_RESUME_MANIFEST.md`. Bundle hash, resume manifest, exact commands and
the `AGRISENSE_DB_PATH` justification are there.

## 8. Explicit non-claims (unchanged)

- F04 overall acceptance; F04 physical readiness; production security from a loopback harness.
- `A6_INT_01` closure; A5 lane acceptance; parent/child **connection**-population conservation.
- That a passing positive proves all malformed/unmatched attestations are rejected.
- **That a broker PUBACK is device acknowledgement or domain completion.** No row in this
  packet upgrades a transport ACK into a domain result; `DOMAIN_OUTCOME_UNKNOWN` remains
  non-retryable by design.
- A7 integration of any kind. CP03 not started. No parallel session.
- The F02 combined-unassigned failure is **not** relabelled PASS.

## 9. Stop point

Awaiting New Central Engineering review. Publication withheld; candidate preserved at
`59f12513` plus this stretch's commits on `arena/803721a2-agrisence`, with a verified local
bundle at `03_RECOVERY_AND_RESUME_MANIFEST.md` §2.
