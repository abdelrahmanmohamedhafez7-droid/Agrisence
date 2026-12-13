# R4-01 — command effects and trust census closure

Subject: immutable BASE `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`.
Disposition: **CLOSED_WITH_DOCUMENTED_QUALIFICATION**. This closes the census of
material command/authority/persistence/principal consumers, NOT implementation defects,
production integration, security certification, or physical acceptance.

## Review method
Exact bounded source ranges plus AST-rendered executable bodies (docstrings/comments
removed, original symbol ranges retained). The oversized first schema display was
truncated and NOT counted: DDL was re-read separately with SQL comments removed and
all material schema functions were re-read in bounded groups. R2 structural F01 and
transport findings/tests are preserved, not rerun. Source pins/ranges are in the paired
JSON. Reading test source is not a new execution claim.

## Per-intent chain

### pump_run
`prepare_pump_request` derives stable `prepare:<request>` correlation, commits a
preparation intent BEFORE calling the existing PumpSimulation service, re-reads the
operation's persisted runtime/resource/environment, and records preparation. Replays
resolve the same operation; inconsistent runtime/scope refuses. Preparation can be
unlinked after a crash; this is not cross-database atomicity.

CommandSubmission checks resolved simulation scope, resource and allowed parameters;
FixtureAuthorization is still the only authorization vocabulary. It is an internal
cooperating caller contract, not G01 authentication. `f03_authority.admit` is not a
universal runtime-enforced gate: `ledger.submit` accepts CommandSubmission directly.
Its historical Protocol/fixture-only docstrings do not describe all later concrete
adapters in f03_domain.

Ledger submission atomically records command + initial PENDING outbox, idempotently
resolves request digest, refuses conflicts/live operation versions and supersedes older
versions. `_record_refusal` is a no-op: a request conflict RETURN is not a durable
refusal audit row. Command identity/outbox/receipt histories have SQLite constraints
and immutable-history triggers; the live-authority index itself is not UNIQUE.

`Gateway.issue_command` derives identity/frame from submission/current F03 authority;
wire binding compares durable body/resource/intent/parameters/expiry/deployment and
snapshots issuance session/device/credential/revision immutably. Local request digest,
local command digest and issued F01 content digest are separate. Rebinding equal
content under a replacement session is refused. Submission and binding are separate
commits: failure leaves an unbound command that connected dispatch must refuse.

**Material composition limitations:** gateway reads `submission.operation.version`
with default 1, while OperationIdentity exposes `operation_version`. Non-1 operations
can therefore fail durable correspondence rather than silently become version 1.
`bind_issued_wire` persists JCS(content), NOT the complete F01 wrapper; the actual
`_OutboxTransportAdapter.send` transmits these persisted content bytes unchanged.
OutboundFrame only checks bytes/topic/lifetime, not F01 wrapper validity. Thus a
matching SENT digest does NOT establish a valid device-readable F01 envelope. The
four new probes separately confirm full wrapper accepted/content-only rejected;
that probe is not itself an end-to-end ledger/broker execution.

### pump_stop
CommandSubmission permits an empty stop parameter set for legacy fixture shape;
when target fields are supplied it validates operation/version/original run/event.
ConnectedIrrigationAdapter requires all four correlation fields and a RESOLVED
original run link; operation/resource/creation event must agree. It commits stop intent
before the domain transition, checks target version, and resolves an identical
already-recorded stop event idempotently. Unknown domain exceptions are
DOMAIN_OUTCOME_UNKNOWN, not safe transport refusal. A stop is not delivered water.
The F01 stop body has its own narrow parameter contract; ledger-side target fields
must NOT be assumed wire-compatible. Current generic wire builder forwards parameters
unchanged, so a correlated internal stop is not proof of a valid issued wire stop.

### window_state
Only explicit `a`/`b` resources (`vent_v1:[farm,plot,window]`) are command targets;
no legacy/windowless fallback. ConnectedWindowAdapter checks exact type/key/scope,
recorded desired state and matching adapter input, then calls VentSimulation
create_operation with synthetic safety inputs and stores correlation. It does not
operate GPIO or confirm motion. A/B state/version independence is exercised in the
historical domain tests, not a native two-servo demonstration. Window adapter's
`send` does not independently call `require_live_owned_handle`; supported outer
admission/outbox ownership must not be generalized to every internal method.

## Dispatch, receipt and uncertainty
Claim and pre-send reservation are committed before adapter effect. Owner/state/
expiry/durable wire bytes/issuance-current authority correspondence are rechecked.
SENT means transport handoff only. Interrupted send preserves a possibly-sent claim;
only explicit TRANSPORT_REFUSED is retry eligible. Administrative uncertainty closure
is not positive non-send proof. Runtime-authority mismatch/domain unknown cannot be
blindly retried. Reconciliation reports pending, uncertain, sent-awaiting-receipt and
unresolved correlation; it never invents physical success. Missing command alone
does not authorize cancelling a preparation: explicit abandonment or assigned expiry,
prepared/unstarted domain state and no consuming command are required.

Connected receipt admission resolves expected command/issued digest and durable current
F03 authority, checks node/boot/session/binding/device and delegates to inbox. F04 adds
F02 authorization-session reads under a per-node in-process cooperating lease,
pre/post correspondence and reconciliation on inconsistent authority. This is NOT
cross-store atomicity or a distributed/multi-process revocation lock.

Inbox records ACK received/rejected without completing the command. Late/terminal
receipts are retained historical. ACK `receipt_id` is command+digest; differing source
changes its payload/stable id and therefore can conflict. Result `receipt_id` INCLUDES
mutable outcome/time/source/quality/state: different result content can become separate
receipts, not a stable-identity conflict. `stable_receipt_identity` in connected.py is
not consumed by this inbox path. Do not repeat the module's aspirational stable-triple
claim as actual result behavior.

`admit_connected_receipt` reads quality/state/provenance from the result body, although
F01 stores those under body.evidence; defaults can be used instead. It uses the
internal-to-wire outcome map on inbound wire values. Inbox verdict requires internal
`qualified` and `succeeded`; F01 `ok/good` and `completed` do not by themselves satisfy
that predicate. New probe confirms `ok/completed` => REPORTED_UNKNOWN. Inbox admission
has no automatic PumpSimulation/VentSimulation transition. G7p_3 directly drives
service acknowledge/start/stop/confirm; it is not proof of an automatic receipt-to-
delivery reconciler. V3 run/stop results are reported state; operation_evidence and
independent calibrated volume still need consuming authority. No physical completion.

## Trust chain and MQTT profile
TLS helper creates private loopback test PKI outside Git; client SSLContext pins CA,
requires hostname validation and minimum TLS1.2. Certificates and server SAN are test
localhost/127.0.0.1. Broker harness requires certificate, maps verified CN via
use_identity_as_username, disables anonymous, binds loopback and persistence=false.
Its ACL grants each device own up publish/down read; gateway up read/down publish.
With plugin enabled, device trusted-prefix access and gateway trusted-prefix publish
are denied; gateway may read forwarded namespace. Configuration and broker callback
ownership are TRUSTED inputs, not cryptographically signed payload assertions.

CP02-owned C plugin (not A7 source) reads publisher via
mosquitto_client_username(ed->client), carries client ID only as caller-selected,
base64-preserves exact bytes and source topic, drops caller properties except expiry,
never reprocesses trusted-prefix topics. Prefix/pattern configuration and ACL exclusion
are essential: parser alone cannot authenticate an envelope forged into that namespace.
The build script selects caller Mosquitto headers/library/rpath and does not provide a
portable production binary or A7 authority. No plugin build/cert generation executed.

Legacy JournalEvidenceSource matches topic+size to broker logs; this cannot establish
exact per-message byte identity under concurrency. It is NOT equivalent to trusted
forwarding. ContinuousRuntime requires trusted prefix + require_trusted_forwarding.
Trusted conversion obtains broker-named publisher, enrollment mapping and a short-lived
single-use in-process attestation bound to payload SHA and source topic, consumed
before principal conversion. Claimed node/topic/client ID/user property is never
publisher authority. F02 still authorizes current principal/session/binding separately.
Transport enrollment revocation is not F02 revocation, and issued attestations are not
a durable cross-process credential-revocation service.

MQTT 5 path requests clean_start=false/session expiry 300, reports actual session_present;
3.1.1 is separately identified and cannot carry command expiry. Publish uses QoS1,
retain=false; PUBACK timeout is indeterminate. SUBACK is not reachability. The source
catches properties-construction errors and falls back to None for session/message
properties: nominal support is not unconditional enforced expiry configuration.
`tls_minimum` is descriptive; actual context sets TLS1.2. Client library/version and
broker behavior still require independent runtime qualification.

**Integrated inbound limitations:** default trusted conversion labels every message
telemetry unless deliver_on is supplied; ContinuousRuntime.receive supplies none.
G7p_2 explicitly dataclasses.replace(... delivery_kind='ack') before gateway admission.
Verifier forward provenance writes source_topic; runtime receipt source requires topic.
The two new focused probes demonstrate those seams without opening a connection.
No claim of default uninterrupted integrated ACK/result routing is made.

## Device and future owners
MainNodeSimulator is a frame producer, not a complete durable command consumer. Session
replacement preserves sequence; boot replacement resets sequence. Its conversions
explicitly refuse raw MQ135->CO2, lux->PPFD, pulses->litres, floats->tank percent.
F03 wire.bind_wire_command supplies F01 structural/session/boot/node checking for a
consumer that actually invokes it; it is not a commissioned firmware executor with
durable dedup/safety. Camera simulator produces status/capture metadata and synthetic
non-JPEG bytes, does no diagnosis; fallback round-trip only checks kind/capture_id.
G03 durable capture/image ownership and G04/final F05 command integration remain future
work, alongside native firmware safety/expiry/dedup and M4/M5 qualification.

These are identified capabilities and limitations, not unread census gaps. No production
source changed. Census closure is not an assertion these integration defects are fixed.
