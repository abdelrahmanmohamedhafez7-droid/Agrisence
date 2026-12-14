# Proposed internal interfaces — not additions to F01 wire
All calls return typed Result<T,Error>; explicit ownership, immutable snapshots and
bounded byte spans. These names are team-facing proposals, NOT backend API endpoints.

- RawSample: hardware_id,driver/manual revision,raw type/unit,source monotonic instant,
  source UTC if trusted,decode status,raw provenance reference; no fabricated calibration.
- MeasurementCandidate: server-bound channel/profile/method/revision,finite numeric
  reading,unit,source timestamp,quality/provenance claim. Binding metadata stays internal;
  serialize ONLY exact CP02 F01 reading fields. Missing cannot become healthy default.
- ClockSnapshot: optional aware UTC,monotonic tick,trust/uncertainty; no guessed UTC.
- WireEnvelopeBytes: immutable complete session_id/content/sha256; explicitV3; content
  digest and original byte SHA separately. Caller cannot modify after journal binding.
- EligibleCommand: internally verified target/resource/version/digest/expiry/authority
  ticket,not a new wire format. Admission and safety both required; SC01–04/TTL-01 open
  means no accepted live command path. Do not map a successful parser to eligibility.
- SafetyPermit/Inhibit: locally owned current validity; inhibit remains effective with
  network dead. Actual safe inactive electrical state needs as-built specialist approval.
- ControllerRequest(resource,identity,deadline,permit): pump,a,b independent; idempotence/
  unknown state returned,never retry physical action from transport retry. CP04 transition
  definitions pending; CP03 no actuator durations/travel/PWM/polarities prescribed.
- CaptureTicket: camera-only approved future capture identity/scope/deadline; blockedG03.
- BufferLease: single owner,capacity,actual byte span,deadline; transfer ownership explicitly,
  release exactly once; no unbounded copy/retry/spool.
- ImageDescriptor: capture_id,length,media type,bytesSHA256 over exact JPEG; not inference.
- UploadAdapter: future approved grant+descriptor/lease -> unavailable/pending/receipt
  claim; no endpoint invented. Durable receipt != upload network completion != diagnosis.
- PersistenceCommit: versioned device namespace,integrity/atomic result; inability to
  record required execution identity inhibits action. Never log credentials/JPEG buffers.
- DiagnosticEvent: bounded/redacted code+module+time trust+correlation; no secret/raw image.

No camera interface accepts pump/window controller request. Shared helpers have no global
credential/session/state. Indicator adapter is nonblocking; detailed CP05 semantics pending.
