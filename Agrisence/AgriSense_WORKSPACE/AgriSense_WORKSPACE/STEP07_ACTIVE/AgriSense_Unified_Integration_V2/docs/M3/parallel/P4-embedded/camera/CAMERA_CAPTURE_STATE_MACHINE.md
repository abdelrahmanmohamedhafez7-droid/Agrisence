# Proposed camera lifecycle (INTERNAL_REFERENCE_ONLY)
The paired finite transition table is proposed local vocabulary,not extra wire statuses.
Reserve identity and bounded buffer lease before fake capture. Retain original bytes hash,
length,resource/binding and expiry through upload; a different capture cannot replace it.
Queue and buffers have explicit test-only caps. Journal full refuses; metadata is retained
rather than unsafe eviction/reuse. Real storage retention/erasure requires approved G03.

Synthetic upload handed-off means awaiting receipt,not durable. Definite refusal is not
unknown delivery. Indeterminate upload remains unresolved; never automatic retry. Only
REFUSED with explicit future-contract synthetic retry grant permits a bounded retry,
same original identity/digest and absolute expiry. No retry of unresolved capture/upload.
Capture/network/time/storage failure never creates success. Expiry releases RAM buffer,
keeps immutable identity/outcome metadata and does not claim backend deletion/no delivery.
Restart discards RAM images,marks all nonterminal records uncertain,never recaptures or
uploads; durable claims remain recorded claims but do not re-notify or imply inference.
An empty volatile map does not prove successful upload. Missing/corrupt recovery snapshot
is failclosed; production recovery/provider and physical camera qualification absent.

## R2 targeted correction: causal attempts, trusted time, final handoff

P4-CAM-01: volatile readiness is not upload evidence. `attempt_history` retains each
bounded attempt's number, original capture claim, exact descriptor, causal phase/outcome.
RESERVED_BEFORE_HANDOFF != POSSIBLY_HANDED_OFF != HANDED_OFF != INDETERMINATE !=
DEFINITELY_REFUSED != DEFINITELY_NOT_HANDED_OFF. These are PROPOSED internal concepts,
not new F01 enums. Definite refusal survives network loss and boot; expiry affects request
eligibility, not historical delivery evidence. Receipt requires a retained HANDED_OFF or
INDETERMINATE outcome for the exact claim/descriptor. A reservation alone, missing attempt,
or failed post-handoff outcome write requires external reconciliation,not success/retry.

A contradictory receipt after definite refusal is boundedly retained in `contradictions`,
sets reconciliation_required,never replaces original receipt/outcome,never produces durable
notice/yellow. No normal API clears reconciliation_required. Duplicate contradiction is
idempotent; at most two distinct contradiction records retained,then external review.
Only explicit synthetic retry grant after known refusal,within existing two-attempt budget,
original identity/hash/expiry and valid context may establish a NEW causal attempt. It
retains old refusal history; indeterminate or unpersisted boundary cannot blindly retry.

P4-CAM-02: Clock.ok is a trusted-time observation boundary,not a pure flag read. It retains
finite observed high-water and latches invalid on backward/unknown/nonfinite/bool/overflow
observations. Camera Journal/IndicatorSnapshot carry an in-memory time floor independent
of execution records. This is NOT target crash-safe time persistence or a real synchronization
service. Default zero clock with retained operations/indicator snapshot is UNQUALIFIED.
Recovery requires an explicitly supplied qualified synthetic Clock at/above retained floor
as an injected test precondition; this is not a production requalification implementation.
No normal health/capture/result/monitor cycle clears invalid/qualified/reconciliation gates.
Without qualified recovery evidence old expiry,stale health and expired yellow cannot regain
eligibility through rollback. Monotonic qualified synthetic progression remains usable.

P4-CAM-03: save RESERVED_BEFORE_HANDOFF; revalidate; save POSSIBLY_HANDED_OFF intent; final
revalidate immediately before FakeUpload.send. Both post-write gates check local inhibit,
authority/recipient,current configured/network/time/expiry,original claim,resource/binding,
actual retained byte length/hash,descriptor ownership,and unresolved attempt boundary.
Blocked pre-send attempt records DEFINITELY_NOT_HANDED_OFF with rejection cause/observed
identity/descriptor/phase,doesnot send or fabricate success. Failed refusal write is
UNCERTAIN; last retained reservation cannot admit a receipt. Capture likewise rechecks
original reserved claim and eligibility immediately before FakeCapture.capture.

No actual G03 admission,network upload,JPEG decode,firmware or physical qualification.
Existing BASE kinds/schemas unchanged;hardware values unresolved;G03/G04/F05 PENDING.
TTL01 supplementary ACCEPTED;final shared/canonicalruntime/SC01–SC04 PENDING;
independent device absolute expiry MANDATORY. CP01–CP04 remain accepted and untouched.

Missing/invalid retained time floor fails closed even with an explicitly supplied new
Clock. Unqualified observations cannot manufacture a missing floor on repeated recovery.
