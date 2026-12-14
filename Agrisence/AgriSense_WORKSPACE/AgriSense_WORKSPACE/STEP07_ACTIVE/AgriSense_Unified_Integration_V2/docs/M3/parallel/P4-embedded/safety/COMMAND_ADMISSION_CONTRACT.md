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

## R3 / P4-SAF-05: resource-local protection latch is an admission veto

An active `cutoff_required` latch vetoes `run` and `set_state` for exactly that resource,
before reservation and again through `eligible` at the pre-HAL boundary. The internal
refusal is `LOCAL_PROTECTION_LATCHED`, NOT a new BASE/F01 wire enum. INHIBITED alone
is not execution permission. Healthy context, changed command identity, result claims,
monitor cycles and same-object boot never release this latch. Stop admission/correlation,
original unresolved run deadlines and independent protection remain as established in R2.
No physical re-enable/manual-reset or release API is implemented.

`protect_after_reserve` is a deterministic test-only boolean injection: it calls the same
inert protection path after RESERVED and before the normal boundary eligibility check.
Refusal retains RESERVED evidence, becomes UNCERTAIN, creates no abstract run/movement
and no DEVICE_ACK_CLAIM. Existing command/result records are never edited by protection.
Markers are idempotent and resource-local; there is no physical cutoff confirmation.

Conservative recovery boundary: the in-memory Journal recovery snapshot now includes
`protection_latches` separate from execution `entries`. This mock metadata is retained
independently of injected ledger write failure; it is NOT measured/qualified durable
storage, not an implementation of crash-safe hardware protection. Reconstructing a
Reference from the retained snapshot preserves the veto before and after boot. Same-object
boot likewise retains it and requires recovery. No release/requalification implementation
exists; an actual future restart must preserve independent protective state or inhibit
pending externally reviewed reconciliation/requalification. Discarding the entire snapshot
and constructing a healthy synthetic fixture is a NEW isolated test universe, never an
approved restart/release procedure. Without such explicit synthetic authority the default
Reference refuses LIVE_DISABLED. Missing real persistent/protective evidence cannot be
interpreted as safe clearance. Physical recovery mechanisms remain unqualified/unresolved.

Three inherited assertions change only refusal precedence: unresolved_restart and
window_restart now require LOCAL_PROTECTION_LATCHED rather than UNRESOLVED after boot;
corrupt_journal now requires LOCAL_PROTECTION_LATCHED rather than CORRUPT_JOURNAL after
corrupt boot. No-action/no-replay, retained uncertainty and no silent journal repair
assertions remain intact. The latch veto precedes later diagnostic gates. Other R1/R2
identities and their 15 causal negative controls are retained unchanged in intent.
