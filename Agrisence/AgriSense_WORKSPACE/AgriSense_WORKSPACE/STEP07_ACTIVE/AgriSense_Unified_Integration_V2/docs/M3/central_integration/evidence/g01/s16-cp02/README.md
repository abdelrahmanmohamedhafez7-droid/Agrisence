# GC-S16 CP02 — authoritative correspondence, and what it cannot yet reach

Entry base `89246346…` (S15 evidence commit). Correction commit on
`arena/92fe256e-agrisence`; see `../s16-cp03/LEDGER.md` for the identity of the returning
tree.

`EXECUTION_STATUS=IMPLEMENTED_NOT_EXECUTED_UNDER_THE_QUALIFIED_RUNTIME`. Nothing in this
document is a pass. The unit probe in `../s16-cp01/s16_cp01_probe.json` is the only executed
measurement and it is stamped `NON_QUALIFIED_INTERPRETER`.

## 1. The correction

One new decision function, one call site, one extra field on an existing receipt. No new
authority, no new transport, no new registry, no new durable object, no new table.

| file | change |
| --- | --- |
| `services/g01/connected_ingress.py` | `require_authoritative_correspondence(receipt, message, *, f02_authority=None, f02_scope=None)` — raises `ConnectedIngressRefused('correspondence', '<field>: …')` naming the disagreeing authority |
| `iot/f04_gateway.py` | `G01_STAGE_TO_STAGE['correspondence'] = 'authority'`, `_correspondence_refusal`; `Gateway.ingest` captures the validated message and applies the requirement in two steps **after** F01 validation and **before** `submit_ingest`: (a) frame vs. the G01 receipt; (b) frame vs. F02's authorised session, read through the accepted `SimulationExecutor.authorize_session` (a read that commits nothing). If step (b)'s read fails, the delivery is not passed as if compared — it proceeds to the durable boundary so F02 applies **its own** refusal and writes **its own** denial record; the receipt records `f02_authority='UNAVAILABLE'` |
| `services/g01/device_authority.py` | the admission receipt now reports the F03 live `boot_id` / `session_id` it authorized (previously dropped), so the frame's boot/session claim has an authoritative counterpart to be compared with |

The compared identities, and only these:

```
frame.node_id              == receipt.node_id            (G01 authorized node)
frame.binding_revision     == receipt.binding_revision   (F03/G01 authorized revision)
frame.boot_id              == receipt.boot_id            (F03 live boot)
frame.session_id           == receipt.session_id         (F03 live session)
f02.node_id                == receipt.node_id
f02.binding_revision       == receipt.binding_revision
f02.boot_id / session_id   == frame.boot_id / session_id
f02.credential_version     == receipt.credential_version
receipt.farm/plot          == f02_scope farm/plot        (only when f02_scope is available)
```

Independently owned counters are never substituted for one another: `authority_revision` is
a grant revision and is **not** compared with `binding_revision`; `credential_id` is not
compared with `credential_version`.

Refusal ordering: the requirement runs before the consumer boundary, so a contradiction is
refused while **no protected effect exists** (`side_effect_attempted=False`). The durable F02
recheck inside its own write transaction is unchanged and still runs afterwards.

## 2. Why it is at that point in the sequence

```
MqttTransport.receive()                     (authenticated bytes)
  -> Gateway.ingest
       1. gate: authorize_delivery -> G01 protected_operation (commits the admission read)
       2. F01 structural validation
       2b. require_authoritative_correspondence   <-- refuses here, nothing written
       3. SimulationExecutor.submit_ingest (F02 BEGIN IMMEDIATE, own recheck, COMMIT)
```

Step 2b cannot move later without writing first, and cannot move earlier because the gate
receipt does not exist yet.

F02's denial semantics are deliberately left intact: when F02 has no authority to report,
the gate does not invent a refusal reason in its place. The gate refuses only when it holds
two authorities that *disagree*, which is the case the accepted controls could not reach.

## 3. Discriminators written for this correction

`tests/g01/test_authority_correspondence.py` — 12 unit controls + 3 operational controls.

Unit group (drives the production function; needs no broker and no F02 store):

| control | asserts |
| --- | --- |
| `test_a_matched_delivery_corresponds_in_every_authority` | all eight comparisons performed, scope declared `NOT_COMPARED` |
| `test_the_s15_mismatched_revision_is_refused` | the exact S15 composition: authority 2, frame 1 → refusal naming `binding_revision` |
| `test_a_frame_ahead_of_the_authorized_revision_is_refused` | frame 3 vs authority 2 |
| `test_a_frame_for_another_node_is_refused` | node substitution |
| `test_a_frame_from_a_superseded_session_is_refused` | same identity, stale session |
| `test_a_frame_from_a_superseded_boot_is_refused` | same identity, stale boot |
| `test_f02_authority_at_another_revision_is_refused` | gate+frame agree, F02 does not |
| `test_f02_authority_under_another_session_is_refused` | F02 session mismatch |
| `test_f02_authority_under_another_credential_version_is_refused` | the *same-named* credential counter only |
| `test_a_contradictory_resource_scope_is_refused_when_f02_reports_one` | farm contradiction |
| `test_a_matched_resource_scope_is_reported_as_matched` | matched scope, case-normalised |
| `test_the_scope_comparison_is_declared_unavailable_rather_than_assumed` | the §3 limitation is asserted, not hidden |

Operational group (`@requires_broker`, supervised gateway process, real broker):

| control | asserts |
| --- | --- |
| `test_the_s15_mismatched_revision_is_refused_by_the_running_gateway` | the S15 world and the S15 frame: no `iot_ingest_attempt`, no `iot_observation`, process alive; a revision-2 frame is *also* refused because F02 holds no session at 2 in that world |
| `test_a_real_renewal_is_admitted_and_a_stale_frame_is_not` | F02 advanced through `renew_binding` (new binding revision → new boot → new session), F03 and the G01 grant at the same revision: the stale frame is refused, the corresponding frame is admitted, and the committed row is stamped `binding_revision=2` |
| `test_a_superseded_session_claim_is_refused_with_no_protected_effect` | current node, valid credential, superseded session claim → no attempt, no observation |

The corrected S15 control keeps its subject (a superseded grant refuses, and admission
recovers **without a restart**) and now advances F02 through its own lifecycle so that the
recovering frame names the authority that exists. The old mismatched frame is preserved as
the explicit refusal above rather than deleted.

`NO_SLEEP_ONLY_NEGATIVES=PARTIAL`: each absence assertion is a bounded settle, which is
necessary and not sufficient on its own. The liveness anchor is the admitted control
(`test_a_real_renewal_is_admitted_and_a_stale_frame_is_not`) on the same process and the same
message path; the pairing is stated here rather than left implicit.

## 4. §3 — the resource scope, and the exact gap

The operational gate is called as `authorize_delivery(delivery, environment='broker')` with
no declared farm/plot, so:

* G01 resolves ownership from **its** grant (`g01_device_bindings.farm/plot`);
* F02 resolves scope from **its** channel grant (`f02_registry_channel_metadata` +
  `iot_channel_grant`, via `f02_ingest._channel_scope`).

`G01_F02_RESOURCE_SCOPE_CORRESPONDENCE=PARTIAL`:

| part | status |
| --- | --- |
| node / binding revision / boot / session / credential correspondence enforced before mutation | implemented (CP02 §1) |
| scope taken from untrusted payload labels | **never** — the requirement reads the receipt (G01 grant) and F02's own resolution; it never reads `message.body` labels |
| contradictory scope refused before mutation | **NOT ENFORCEABLE with the accepted F02 API**: F02 resolves a channel's tenant/farm/plot only *inside* its ingest write transaction and exposes no pre-commit projection; `SimulationExecutor` offers `authorize_session` (no farm/plot) and `submit_ingest` (the write). The gate therefore cannot compare the two scopes before the effect. |
| matched scope proven | yes, from the committed store: the `iot_observation` row's `farm_key/plot_key` are F02's resolution and can be compared with the G01 grant after the fact — a proof of correspondence, not a refusal |

Smallest proposed correction (Central's decision, not implemented): a read-only
`Sessions.authorize_scope(principal, node_id, binding_revision, channel_ids)` returning the
same transaction-scoped projection as `authorize_session`, so the requirement's `f02_scope`
argument becomes available and a scope contradiction is refused before mutation. That is a
new read operation on F02 (the accepted component); it is a projection of existing rows, not
a second authority, and it adds no write.

Consequence to be explicit about: with the accepted API, **a node whose G01 grant and F02
channel grant disagree on farm/plot is still admitted**, and the effect is recorded under
F02's scope. That is a named residual (`G01_F02_SCOPE_RESIDUAL=OPEN`), not a pass.

## 5. §4 — ordering, and what is deliberately not claimed

Established in `../s16-cp01/README.md` §4: `AuthorityLeaseRegistry` is in-process only; the
real boundaries are the gate's commit → F02's write transaction, plus F02's owner-thread
queue; the F03-owned direction is provable, the G01-only cross-writer window and the
cross-process case are named residuals.

`PAUSED_DELIVERY_CONTROL=NOT_EXECUTED`. No pause seam was added to production code, because
every such seam in the gateway is a bypass switch by another name; the instrument that would
be used is a test-owned wrapper around the executor that blocks between step 2b and step 3.

## 6. Exact commands for the qualified rerun

```
export F04_MOSQUITTO=/home/user/p1s10-broker/mosquitto-2.0.23/src/mosquitto
export F04_PLUGIN_DIR=/tmp/f04plugin-s14
export OPENSSL_CONF=/etc/ssl/openssl.cnf
export PYTHONPATH=/home/user/p1s10-broker/client/lib/python3.12/site-packages
export PYTHONDONTWRITEBYTECODE=1
PY=/home/user/p1s10-runtime/venv/bin/python

cd .../AgriSense_Unified_Integration_V2
$PY -B -m pytest -p no:cacheprovider tests/g01/test_authority_correspondence.py -q \
    --junit-xml=.../s16-cp02/junit-correspondence-native.xml
$PY -B -m pytest -p no:cacheprovider tests/g01/test_operational_gateway_g01.py -q \
    --junit-xml=.../s16-cp02/junit-operational-native.xml
$PY -B -m pytest -p no:cacheprovider tests/g01 -q \
    --junit-xml=.../s16-cp02/junit-g01-native.xml
```

`junit-*.xml` files are absent from this directory **on purpose**: an empty or hand-written
JUnit file is exactly the fabricated pass this campaign forbids. They are written by the run
above, on a machine that has the runtime.
