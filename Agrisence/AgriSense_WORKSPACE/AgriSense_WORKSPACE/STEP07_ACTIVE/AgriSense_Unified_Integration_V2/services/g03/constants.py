"""G03's declared contract surface: versions, identities, states and refusal codes.

Every constant here is a *declaration* that a control can check. Where a value was published
by another lane it is imported from that lane's single declaration rather than restated:
``CAPTURE_BINDING_FIELDS`` comes from the G02 camera contract (which reads the pinned P6
register), so G03 cannot drift from the interface it consumes.
"""
from __future__ import annotations

from services.g02.camera_contract import CAPTURE_BINDING_FIELDS as _G02_BINDING_FIELDS

#: G03's own versioned contract. Independent of G02's request contract: a G03 receipt names
#: both, so a reader can tell which request produced which image.
CONTRACT_VERSION = "g03-camera-lifecycle/1.0"

#: The five fields of the pinned IF-G02-01 binding, re-exported (never re-typed).
CAPTURE_BINDING_FIELDS = tuple(_G02_BINDING_FIELDS)

#: Receipt identity policy. One policy decides idempotency everywhere -- pre-check, the
#: transaction, a retry's returned receipt and the inference handoff -- so two callers cannot
#: disagree about whether two uploads are "the same".
RECEIPT_IDENTITY_POLICY = "g03-receipt-identity/1.0"
RECEIPT_IDENTITY_FIELDS = (
    "capture_id", "job_id", "request_id", "scope", "media_type", "byte_length",
    "bytes_sha256", "storage_object_key", "binding_digest", "contract_version",
    "request_contract_version", "capture_identity",
)

#: The image contract G03 accepts. One media type, like the frozen F01 wire contract.
ACCEPTED_MEDIA_TYPES = ("image/jpeg",)
MAX_IMAGE_BYTES = 15728640            # 15 MiB, the F01 v2/v3 cap
MAX_PIXELS = 20000000                 # backend bound recorded by P4
MIN_SIDE_PIXELS = 96                  # backend bound recorded by P4

#: Durable inference-job states (the accepted P6 vocabulary, unchanged).
STATE_PENDING = "PENDING"
STATE_CLAIMED = "CLAIMED_OR_RUNNING"
STATE_RETRY = "RETRY_PENDING"
STATE_SUCCEEDED = "SUCCEEDED"
STATE_INCONCLUSIVE = "INCONCLUSIVE"
STATE_UNAVAILABLE = "UNAVAILABLE_OR_DEGRADED"
STATE_TERMINAL_FAILURE = "TERMINAL_FAILURE"
INFERENCE_STATES = (STATE_PENDING, STATE_CLAIMED, STATE_RETRY, STATE_SUCCEEDED,
                    STATE_INCONCLUSIVE, STATE_UNAVAILABLE, STATE_TERMINAL_FAILURE)
#: A job in one of these has published its single terminal result and is never re-claimed.
TERMINAL_STATES = (STATE_SUCCEEDED, STATE_INCONCLUSIVE, STATE_TERMINAL_FAILURE)
CLAIMABLE_STATES = (STATE_PENDING, STATE_RETRY, STATE_UNAVAILABLE)

#: How a result was produced. A synthetic control can never be relabelled as a model run.
EXECUTION_ACTUAL = "ACTUAL_APPROVED_MODEL_EXECUTION"
EXECUTION_SYNTHETIC = "SYNTHETIC_FIXTURE_CONTROL"

#: Analysis states: whether G03 exists in this build at all.
G03_STARTED = True

#: The status DTO G02/P2 can read. Deliberately small and honest.
STATUS_PENDING = "pending"
STATUS_AVAILABLE = "available"
STATUS_INCONCLUSIVE = "inconclusive"
STATUS_FAILED = "failed"
STATUS_UNAVAILABLE = "unavailable"

#: Declared store operations (A6 operation census). Every G03 connection names one of these,
#: and the census refuses an open that does not.
OP_G02_REQUEST_READ = "g03-g02-camera-request-read"
OP_G03_STATE_READ = "g03-state-read"
OP_G03_STATE_WRITE = "g03-state-write"
OP_G03_OBJECT_WRITE = "g03-protected-object-write"
OP_G03_OBJECT_READ = "g03-protected-object-read"
OP_G03_OBJECT_SCAN = "g03-protected-object-scan"
DECLARED_OPERATIONS = (OP_G02_REQUEST_READ, OP_G03_STATE_READ, OP_G03_STATE_WRITE,
                       OP_G03_OBJECT_WRITE, OP_G03_OBJECT_READ, OP_G03_OBJECT_SCAN)

#: Refusal codes. Each names one failed correspondence, so a refusal is actionable without
#: reading a stack trace -- and so a control can assert the *reason*, not just that it failed.
NO_TRUSTED_ADMISSION = "NO_TRUSTED_ADMISSION"
REQUEST_NOT_FOUND = "REQUEST_NOT_FOUND"
REQUEST_NOT_PENDING = "REQUEST_NOT_PENDING"
BINDING_MISMATCH = "BINDING_MISMATCH"
BINDING_FIELDS_INCOMPLETE = "BINDING_FIELDS_INCOMPLETE"
CAPTURE_EXPIRED = "CAPTURE_EXPIRED"
CAPTURE_IDENTITY_MISMATCH = "CAPTURE_IDENTITY_MISMATCH"
SCOPE_MISMATCH = "SCOPE_MISMATCH"
AUTHORITY_REVOKED = "AUTHORITY_REVOKED"
AUTHORITY_NOT_HELD = "AUTHORITY_NOT_HELD"
RAW_BYTES_EMPTY = "RAW_BYTES_EMPTY"
RAW_BYTES_OVER_LIMIT = "RAW_BYTES_OVER_LIMIT"
MEDIA_TYPE_NOT_ACCEPTED = "MEDIA_TYPE_NOT_ACCEPTED"
JPEG_SIGNATURE_INVALID = "JPEG_SIGNATURE_INVALID"
JPEG_DECODE_FAILED = "JPEG_DECODE_FAILED"
JPEG_MISSING_EOI = "JPEG_MISSING_EOI"
JPEG_PIXEL_LIMIT_EXCEEDED = "JPEG_PIXEL_LIMIT_EXCEEDED"
JPEG_MIN_SIDE_TOO_SMALL = "JPEG_MIN_SIDE_TOO_SMALL"
DIGEST_MISMATCH = "DIGEST_MISMATCH"
CAPTURE_CONFLICT = "CAPTURE_CONFLICT"
RECEIPT_IDENTITY_MISMATCH = "RECEIPT_IDENTITY_MISMATCH"
STORED_BYTES_MISSING = "STORED_BYTES_MISSING"
STORED_BYTES_CORRUPT = "STORED_BYTES_CORRUPT"
#: F-02 crop-identity refusals. Each names one way a capture can fail to have a crop -- and
#: therefore no model -- so the refusal is actionable without a stack trace.
CROP_IDENTITY_ABSENT = "CROP_IDENTITY_ABSENT"
CROP_IDENTITY_CONFLICT = "CROP_IDENTITY_CONFLICT"
CROP_SCOPE_MISMATCH = "CROP_SCOPE_MISMATCH"
CROP_SESSION_NOT_ACTIVE = "CROP_SESSION_NOT_ACTIVE"
#: UX-CP05 P0-3: the crop session the receipt was resolved against changed inside the
#: protected interval, so the binding the caller brought is no longer the farm's answer.
CROP_SESSION_CHANGED = "CROP_SESSION_CHANGED"
CROP_MODEL_UNSUPPORTED = "CROP_MODEL_UNSUPPORTED"
MODEL_NOT_APPROVED = "MODEL_NOT_APPROVED"
#: UX-CP05 P0-1: an execution must use the pin the receipt recorded. These two name the
#: ways it cannot.
MODEL_PIN_INCOMPLETE = "MODEL_PIN_INCOMPLETE"
MODEL_PIN_DRIFT = "MODEL_PIN_DRIFT"
MODEL_RUNTIME_UNAVAILABLE = "MODEL_RUNTIME_UNAVAILABLE"
SYNTHETIC_RESULT_NOT_PUBLISHABLE = "SYNTHETIC_RESULT_NOT_PUBLISHABLE"
LEASE_HELD = "LEASE_HELD"
FENCED_OUT = "FENCED_OUT"
LEASE_EXPIRED_FENCED_OUT = "LEASE_EXPIRED_FENCED_OUT"
ALREADY_TERMINAL = "ALREADY_TERMINAL"
ALREADY_PUBLISHED = "ALREADY_PUBLISHED"
JOB_NOT_CLAIMABLE = "JOB_NOT_CLAIMABLE"
ATTEMPTS_EXHAUSTED = "ATTEMPTS_EXHAUSTED"
STORE_ROOT_UNSAFE = "STORE_ROOT_UNSAFE"
SYMLINK_OR_NONDIR_ESCAPE = "SYMLINK_OR_NONDIR_ESCAPE"
UNSAFE_PATH_COMPONENT = "UNSAFE_PATH_COMPONENT"
GUARD_NOT_ACQUIRED = "GUARD_NOT_ACQUIRED"
UNDECLARED_OPERATION = "UNDECLARED_OPERATION"
CLAIM_NO_LONGER_CURRENT = "CLAIM_NO_LONGER_CURRENT"
AUTHORITY_REVALIDATION_FAILED = "AUTHORITY_REVALIDATION_FAILED"
OBJECT_NOT_REGULAR = "OBJECT_NOT_REGULAR"

__all__ = [name for name in dir() if name.isupper()]
