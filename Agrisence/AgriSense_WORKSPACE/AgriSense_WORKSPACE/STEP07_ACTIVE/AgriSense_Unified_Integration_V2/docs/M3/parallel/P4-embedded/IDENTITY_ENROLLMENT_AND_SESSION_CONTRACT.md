# Identity, enrollment and sessions — development reference 0.1.0-dev.1

Authority: immutable BASE pins in CONTRACT_MANIFEST.json; accepted CP01 B/C remains
controlling for durable consuming behavior. No enrollment REST endpoint is specified
or invented here. Server registry/enrollment mapping and managed session owner must
provision identity, credential revision, binding and profile before ingress.

Main ESP32 and ESP32-CAM are separate principals, certificates, node IDs, boot/session
identities and per-stream counters; they cannot borrow each other's credential or
sequence. MQTT client ID, payload node_id, certificate subject or a user property alone
is not enrollment authority. Certificate-subject-to-node/credential mapping is server
owned; subscriber TLS identity cannot prove who originally published.

## Both projects: startup
1. Obtain approved isolated configuration and provisioned identity out of band; refuse
   unresolved template placeholders. No production connection is authorized by this package.
2. Establish a new application boot identity after actual reboot, and authorized application
   session via the server-owned session flow. No provisioning service implementation is claimed.
3. Load approved binding/profile revision and resource/channel mappings. Tenant ownership
   belongs to registry authority; farm/plot resource keys do not create tenant authority.
4. Synchronize an aware clock by approved external mechanism (none prescribed here).
   Unknown clock/freshness blocks time-sensitive evidence and command execution.
5. Connect mutual TLS to approved endpoint with CA+hostname verification. MQTT connection
   state/session-present is not application authorization. Explicitly select f01-msg/3.0.
6. Start independent counters per stream. Main publishes truthful telemetry/heartbeat;
   camera publishes its own heartbeat. Camera capture/image messages remain structural
   reference only pending G03; never invent durable storage/upload endpoints.

## Reconnect and reboot
f04_main_node.MainNodeSimulator.new_session retains boot and stream counters while
changing application session. replace_boot changes boot AND session and clears counters;
next_sequence starts at0 for each new boot/stream. Camera follows the same independent
continuity model. These simulator transitions describe protocol invariants, not a tested
NVS persistence implementation. A reconnect must not manufacture a reboot or reset a
counter. Preserve boot/counters during same-boot reconnect; on reboot choose a new boot
so reused sequence values cannot impersonate the old stream. Do not reuse event IDs for
new content. Example synthetic event construction boot-stream-seq is not globally assigned
production naming. Device cannot unilaterally activate a new application session.

F02 durable server cursors track node/boot/stream independently of connection/session.
Supersede old sessions through server owner; revoked session/credential cannot be revived
by reconnect. Rotation requires approved credential revision, enrollment mapping and
session/binding refresh; safe re-enrollment is an owner operation, not an invented API.
Stop accepting commands under obsolete scope/revision; do not retry uncertain execution.

## Replay and time
F01 checks timestamp syntax and UTC representability, accepting explicit known offsets
(not only Z); -00:00 is refused. It is clockless: it does NOT establish freshness, expiry,
observed_at ordering or replay state. F02/F03 decide those from trusted time/session/store.
Exact bytes re-delivery is a duplicate candidate; same stream identity with changed bytes
is a conflict candidate, not an identical event. A fresh transport attestation can still
carry an application duplicate; replayed single-use attestation is independently refused.
Gaps are not nominal observations; do not fabricate missing measurements or reset counters
to hide a gap. Counter persistence, rotation storage and clock synchronization need target
firmware design/qualification; no physical safety guarantee follows from a host example.

There is no universal issuer_id/recipient_id field in F01. Direction/node target plus
server-derived principal and resource binding convey roles. Do not add proprietary fields.

BASE F02 ReplayState/validate_replay durable manifest is exactly telemetry+heartbeat,
not all ten F01 streams. ACK/result correlation uses F03 owners; capture/image/
operation_evidence have no implied F02 cursor/admission path. Server session primitives
are explicitly synthetic simulation-owned; physical provisioning is not implemented
by naming these symbols. No production re-enrollment API is supplied.
