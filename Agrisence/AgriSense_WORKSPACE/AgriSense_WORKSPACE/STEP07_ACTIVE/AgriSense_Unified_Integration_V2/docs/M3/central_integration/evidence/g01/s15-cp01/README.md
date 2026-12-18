# GC-S15 CP01 — the operational gateway as the G01 ingress boundary

Entry `45e70046c4460952bd7f6f6f251dc90d43b3675e` / tree
`8fc166902829516dbc612a934d18bb08a6da8fdc`, branch `arena/92fe256e-agrisense`, runtime
fingerprint `53f551c5…` / 73,340 entries before and after.

## What Central found, and what was actually true

Central's cumulative-patch inspection was right: `admit_connected_delivery` was called from
the new component and from tests, **not** from the operational path. The operational entry
(`iot.f04_supervised_gateway.run`, the only configuration that runs as a supervised process
against a real broker) called `Gateway.ingest`, which derived the F02 principal itself and
handed it to `SimulationExecutor.submit_ingest` with no G01 authorization at all.

## The integration (one composition, no second authority)

```
iot/f04_supervised_gateway.run            ← operational entry, unchanged role
  └─ Gateway(..., ingress_authorizer=g01_gate)      ← REQUIRED here, no off switch
       └─ Gateway.ingest(delivery)
            ├─ gate: services.g01.connected_ingress.authorize_delivery(delivery, environment)
            │     ├─ device_authority.admit_authenticated_principal(context, delivery=…)
            │     │     = verifier attestation (single use) + G01 ownership + F03 live authority
            │     │       + credential id + binding revision + topic/principal scope
            │     └─ returns the receipt AND the principal it derived
            ├─ F01 structural validation (unchanged, same position)
            └─ SimulationExecutor.submit_ingest(bytes, principal=<the gate's principal>)
```

Three properties are load-bearing:

* **One derivation per delivery.** The broker's attestation is single-use. Before this
  change `Gateway.ingest` derived it; now the gate derives it and the gateway *must not*
  derive again. The gateway therefore never derives when a gate is installed, so a
  double redemption (a replay) is impossible by construction.
* **Message binding is now checked.** The trusted-forward attestation names the exact bytes
  and topic it authorized, so the consumer has to present the delivery it is about to act
  on. `admit_authenticated_principal` gained a `delivery=` parameter for exactly that and
  `authorize_delivery` passes it through. Without it the verifier refuses ("this
  attestation is bound to specific application bytes but the context presents no delivery
  to check them against") — the earlier S14 composition was reaching the gate, but this is
  what makes the operational path work on the *forwarded* namespace.
* **No bypass.** The operational entry installs the gate unconditionally and refuses a
  configuration that tries to disable it (`G01 authorization cannot be disabled for the
  operational gateway`), so a deployment cannot be configured into unauthorized ingress.
  A control proves that: the process never reaches readiness and dies.

In-process `Gateway` constructions used by accepted F04 controls keep the accepted
derivation (no gate installed) — they are library-level controls, not the operational
entry. That is recorded here rather than presented as a second ingress.

## Controls (all native, real broker, supervised child)

| control | proves |
| --- | --- |
| `test_a_real_mqtt_delivery_becomes_a_persisted_effect_through_the_running_gateway` | one published frame → running gateway → G01 authorization → one committed `iot_observation` row + one `accepted` `iot_ingest_attempt` carrying the event id, node, stream, sequence and content digest; exactly one effect for one delivery; the authorization G01 reports is the grant G01 holds |
| `test_a_revoked_binding_stops_the_running_gateway_and_persists_nothing` | **authority ordering in flight**: the binding is revoked while the gateway is live and holds the stores; the next delivery is refused with no mutation, the process stays alive, and re-granting restores admission without a restart |
| `test_a_superseded_binding_revision_refuses_then_recovers_without_a_restart` | the authoritative *revision* decides each delivery: with the live authority advanced to binding revision 2 the outstanding grant is stale → refusal; after re-granting at revision 2 the same running gateway admits again |
| `test_out_of_scope_topic_and_spoofed_node_are_refused_without_mutation` | a frame on another node's uplink and a frame whose payload renames the node are both refused, nothing is committed, and a correctly scoped frame from the same gateway is admitted immediately afterwards (so the refusals are attributive, not a dead ingress) |
| `test_a_replayed_delivery_is_not_a_second_effect` | a redelivered identical frame produces one durable effect; both attempts are accounted for and neither fabricates a row |
| `test_an_unenrolled_device_publisher_is_refused_by_the_running_gateway` | a second certificate identity with no enrollment never reaches the store, while the enrolled identity's frame is committed |
| `test_operational_gateway_refuses_to_run_without_g01_authorization` | `config['g01_authorization'] = False` is refused by the factory: the process never reports readiness and exits non-zero |

`junit-operational-native.xml` — **7 passed, 0 failed, 0 errors, 0 skipped**.

## §4 — the shared gateway readiness failure, one cause

The 13 failures Central counted are **one** cause, established from the contained child's
own stack rather than from the number of failed identities:

```
ModuleNotFoundError: No module named 'test_f04_d52_durable_coupled_recovery'
  File "iot/f04_gateway_supervision.py", line 222, in _child   factory(holder, config, report)
  File "iot/f03_owned_recovery.py", line 550, in _bound_supervised_gateway
  File "iot/f04_supervised_gateway.py", line 57, in run
      domains = _load_factory(config['domain_factory'])(holder, config.get('domain_config', {}), clock)
  File "iot/f03_owned_recovery.py", line 505, in _attested_domain_factory
  File "iot/f03_owned_recovery.py", line 169, in _load_symbol
```

Classification: **incorrect qualification invocation/environment**, not a startup
configuration defect and not an operational gateway defect.

* the controls configure the supervised gateway with a trusted domain factory that lives in
  a test module (`test_f04_d52_durable_coupled_recovery:stall_on_publish_domains`);
* pytest puts that module on *this* process's `sys.path`; a `sys.path` entry is not
  inherited by a subprocess, and `GatewayProcess` starts the child with the inherited
  environment only;
* the child therefore failed during factory loading — before `GATEWAY_INITIALIZED` — and
  never reported `BROKER_SUBSCRIPTIONS_READY`.

Second, independent defect found while establishing this, and the reason the first was
invisible: on that failure path the child could not complete its lease close either — the
faulthandler sample shows it stuck in `f03_schema._ledger_fingerprint` from
`AdmittedLedger.close` (via `_child`'s `with admit_owned(...)`), so the original traceback
was never printed and the process neither exited nor reported. That is a *diagnosability*
defect on the failure path only; `iot/f03_schema.py` is an accepted component and was not
modified.

### Correction (additive, harness only)

`tests/conftest.py` now publishes the test-module import path to contained children by
adding `tests/` to `PYTHONPATH`, with the reason recorded inline. Nothing about the gateway,
timeouts, skips or assertions changed; no test was skipped, no timeout increased.

### Result

| selection | before | after |
| --- | --- | --- |
| `tests/test_f04_d52_durable_coupled_recovery.py` | 0 passed / 10 failed | **10 passed** |
| `tests/test_f04_d50_actual_review.py` | 2 passed / 3 failed | **5 passed** |
| `tests/test_f03_b07_matrix.py` | 17 passed | 17 passed |

`junit-d50-d52-corrected.xml` — **15 passed, 0 failed, 0 errors, 0 skipped**. The historical
failing JUnit remains preserved unmodified at
`docs/M3/central_integration/evidence/g01/s14-cp02/junit-b07-signature-native.xml`.

### One consequence worth stating plainly

`tests/test_f04_d52_durable_coupled_recovery.py::test_d52_confirmed_history_and_nonzero_f02_wal_checkpoint`
publishes a genuine device telemetry frame **through the operational gateway**, and after
CP01 that gateway refuses telemetry that G01 has not authorized. The world is therefore
provisioned with a real G01 ownership grant over the node it publishes for (F03 live
authority naming the transport principal, a real Owner grant). No assertion was weakened and
no test seam disables the gate; the control's subject — non-empty F02 WAL checkpointing —
is unchanged, and it passes.
