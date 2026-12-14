# Image engineering and future transfer requirements

Exact BASE agrisense/images.py::read_upload accepts JPEG/PNG decoded with Pillow:
nonempty, <=15*1024*1024 bytes (15MiB), <=20,000,000 pixels, each side >=96pixels,
source.load, EXIF transpose, RGB conversion, safe decode rejection. A shorter side around
1024 is guidance only,NOT trained quality threshold; don't force camera output224x224.
F01 v2/v3 metadata permits JPEG ONLY,positive length<=15MiB,lowercase SHA256. Thus backend
PNG capability doesnot widen camera wire MIME. Byte hash must cover exact uploaded bytes,
not re-encoded RGB or metadata. Backend caps are not required ESP32-CAM resolution or
memory guarantees. Capture quality/pins/PSRAM/buffercount/nativebudget remain unresolved.

agrisense/adapters.py::get_adapter/predict selects registry crop/version/digest and validates
returned class/version/confidence; image validation != disease/OOD validity. Actual
models require qualified camera-domain evidence. CP05 doesnot execute Pillow/model/parser.
The inert adapter uses explicitly synthetic bytes and an injected decoder report. It
checks real synthetic byte length/hash against metadata and tests decoder rejection,
NOT real JPEG decode. Source limits statically pinned,not a reproduced backend campaign.

Future separately authorized HTTPS upload requires exact G03 identity/auth/scope/expiry,
certificate chain+hostname validation,revocation/rotation policy,redirect credential
protection,bounded streaming/time/memory,actual MIME/format/decode/pixel guards,exact byte
length/hash verification and atomic durable storage+receipt correlation/idempotency.
Receipt binds camera/boot/session/binding/deployment/resource/capture and bytes with
trusted owner proof. Durable image admission and inference jobs are distinct transactions.
No endpoint,path,hostname,authheader or implemented upload service is invented. MQTT
image_upload is metadata,NEVER an image blob channel. GeneralCentral owns final G03.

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
