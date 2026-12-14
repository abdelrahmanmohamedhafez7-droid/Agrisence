# Admission contract — mock-only CP04
ImmutableBASE and acceptedCP02 wire govern structure, not this host oracle. Complete
F01 wrapper session_id/content/sha256,explicitf01-msg/3.0,rawstrictUTF8/JCS/contentdigest
validation FIRST. Transport/server verifies authenticated issuer and recipient;
node/boot/session/binding/credential,tenant/resource scope,current operation/version
and approved mode/environment cannot be granted by a device field. No device_id wire
field is invented: enrolled device authority is contextual and node target is in F01.

Ordered matrix distinguishes structure,backend authority,localpermission and durable
attempt. Exact backend pump_run/pump_stop/window_state map to wire run/stop/set_state.
Resource keys explicitly scoped; no pump_a/b,pulse_count,servo_angle or fallbackwindow.
Explicit non-v1 versions retained; lower operationversion never silently reissued.
Parameters exact:run authorized_runtime_s>0;stop {};window desired_state open|closed.

Check clock/expiry at receipt and immediately before controller handoff. Local safety
configuration,source timestamps/quality,flow/tank or independent feedback/mechanical
review required. Durable integrity+atomic execution reservation precedes any handoff.
Same command identity/content => no new output; conflict refuses; unresolved prior attempt
blocks further actions,except fresh correlated stop of known mocked run. Independent
emergency protection is separate and does NOT require new command/network/storage.

SC01–04 and TTL01 remainOPEN. Real output remains inhibited even if all flags are set.
Only explicitly synthetic fixtures may satisfy mock gate predicates. Reference model
has no physicalHAL or live path,not a backend authority service or firmware validator.
Default Context refuses. A prevalidated Command fixture represents complete parser+digest
proof as an injected precondition; it is not safe to construct from untrusted JSON.
CP02 exact fixtures/provenance retained; strict parsing was NOT rerun in CP04.

All names such as MOCK_HANDOFF_ONLY,CONFLICT,UNRESOLVED,STORAGE_BEFORE_HANDOFF and
LIVE_DISABLED are INTERNAL_REFERENCE_ONLY,no new F01kind,status,intent or backendenum.
Refusal before potentialhandoff differs from indeterminate/uncertain after reservation
or outputrequest. A failed ACK path does not prove no execution. No physical ticket minted.
