"""G04 vocabulary, policy bounds and declared operations.

Every constant here is either (a) adopted from a pinned P7 artifact with its provenance recorded in
`p7_adoption.py`, or (b) a bounded G04 policy value that this candidate chose and that the
requirement ledger marks as *candidate policy, not owner-approved production policy*. The
distinction matters: P7's gates 1 and 4 require owner-approved versions before adoption, and a
bounded candidate that quietly presented its own numbers as approved policy would be the exact
failure mode those gates exist to prevent.
"""
from __future__ import annotations

# --------------------------------------------------------------------------- #
# Storage
# --------------------------------------------------------------------------- #
DB_NAME = "g04.sqlite3"
SCHEMA_VERSION = 1

#: Operations this component opens its own database with. Declared before execution, so the A6
#: census can reconcile what the campaign declared against what the instrumentation observed.
OP_G04_STATE_WRITE = "g04-state-write"
OP_G04_STATE_READ = "g04-state-read"

#: Delegated, read-only operations on producer-owned stores. G04 is a consumer; it never writes
#: another component's database, and these opens are declared so they cannot hide. A delegated read
#: is attributed to the id the *owner's* accepted instrumentation emits -- G04 does not get to
#: rename an open it did not make, or the census would reconcile a label against itself.
OP_G02_HANDOFF_READ = "g04-g02-handoff-read"
OP_G03_STATE_READ = "g03-state-read"

#: The evidence label G04 writes when it reads G03's durable store. It is *not* an operation id: the
#: G03 store instruments that open as `OP_G03_STATE_READ` and R1.4 removed the phantom declaration
#: that had G04 declaring an open the accepted producer actually performs.
OP_G03_PROJECTION_EVIDENCE = "g04-g03-projection-evidence"

#: Operations G04 opens *its own* database with. Fenced separately from the delegated class so a
#: producer's op id can never be used to open (or be counted as) a G04-owned connection.
G04_OWN_OPERATIONS = (OP_G04_STATE_WRITE, OP_G04_STATE_READ)

DECLARED_OPERATIONS = (OP_G04_STATE_WRITE, OP_G04_STATE_READ, OP_G02_HANDOFF_READ,
                       OP_G03_STATE_READ)

# --------------------------------------------------------------------------- #
# Severity and lifecycle state
# --------------------------------------------------------------------------- #
SEVERITY_S1 = "S1"          # critical / unsafe
SEVERITY_S2 = "S2"          # degraded, attention required
SEVERITY_INFO = "INFO"      # informational only; never drives red
SEVERITIES = (SEVERITY_S1, SEVERITY_S2, SEVERITY_INFO)

STATE_ACTIVE = "ACTIVE"
STATE_ACKNOWLEDGED = "ACKNOWLEDGED"
STATE_RESOLVED = "RESOLVED"
STATES = (STATE_ACTIVE, STATE_ACKNOWLEDGED, STATE_RESOLVED)

OPEN_STATES = (STATE_ACTIVE, STATE_ACKNOWLEDGED)

#: Which producer facts G04 accepts, and the severity the candidate assigns them. This is
#: candidate policy (see the ledger): it maps *producer* facts to severity and invents no
#: physical or agronomic fact of its own.
FACT_SEVERITY: dict[str, str] = {
    "tank_low": SEVERITY_S1,
    "no_flow": SEVERITY_S1,
    "reading_invalid": SEVERITY_S2,
    "reading_stale": SEVERITY_S2,
    "device_offline": SEVERITY_S2,
    "window_unknown": SEVERITY_S2,
    "capture_failed": SEVERITY_S2,
    "upload_failed": SEVERITY_S1,
    "inference_degraded": SEVERITY_S2,
    "g02_terminal_failure": SEVERITY_S1,
    "g02_blocked_dependency": SEVERITY_S2,
    "g02_outcome_uncertain": SEVERITY_S1,
}
FACT_KINDS = tuple(FACT_SEVERITY)

#: A producer fact that means "this alert's cause is gone", used as *recovery evidence*. It is not
#: an alert and never becomes one.
RECOVERY_KIND = "g02_recovery"

#: Producer availability. A missing or unreadable producer is `UNAVAILABLE`; it is never treated
#: as healthy, and no alert is invented in its place.
FACT_AVAILABLE = "AVAILABLE"
FACT_DEGRADED = "DEGRADED"
FACT_UNAVAILABLE = "UNAVAILABLE"
FACT_STALE = "STALE"

# --------------------------------------------------------------------------- #
# Deduplication, suppression and storm policy (candidate policy)
# --------------------------------------------------------------------------- #
#: Two facts with the same (scope, kind, producer identity) inside this window are the same event.
DEDUP_WINDOW_S = 300
#: More than this many admissions for one scope inside the window is a storm: further admissions
#: are suppressed rather than amplified.
STORM_LIMIT = 20
#: A fact older than this relative to the trusted clock is stale and refused as an alert cause.
FACT_FRESHNESS_S = 900

# --------------------------------------------------------------------------- #
# Outbox policy -- adopted from P7 (provenance in p7_adoption.py)
# --------------------------------------------------------------------------- #
MAX_ATTEMPTS = 4
RETRY_BACKOFF_SECONDS = (5, 10, 20)
DELIVERY_LEASE_S = 30

DELIVERY_PENDING = "PENDING"
DELIVERY_RETRY_WAIT = "RETRY_WAIT"
DELIVERY_LEASED = "LEASED"
DELIVERY_DELIVERED = "DELIVERED"
DELIVERY_PROVIDER_ERROR = "PROVIDER_ERROR"
DELIVERY_UNAVAILABLE = "UNAVAILABLE"
DELIVERY_TERMINAL_FAILED = "TERMINAL_FAILED"
DELIVERY_STATES = (DELIVERY_PENDING, DELIVERY_RETRY_WAIT, DELIVERY_LEASED, DELIVERY_DELIVERED,
                   DELIVERY_PROVIDER_ERROR, DELIVERY_UNAVAILABLE, DELIVERY_TERMINAL_FAILED)
#: `UNAVAILABLE` is a retry state whose cause is a missing provider, not a terminal verdict;
#: it stays claimable so an unconfigured provider does not silently swallow intents.
OPEN_DELIVERY_STATES = (DELIVERY_PENDING, DELIVERY_RETRY_WAIT, DELIVERY_LEASED,
                        DELIVERY_UNAVAILABLE)
CLAIMABLE_DELIVERY_STATES = (DELIVERY_PENDING, DELIVERY_RETRY_WAIT, DELIVERY_UNAVAILABLE)

#: Provider outcomes a caller may report. `delivered` is never inferred from `accepted`: the two
#: are different evidence and P7's vocabulary keeps them apart.
PROVIDER_ACCEPTED = "provider_accepted"
PROVIDER_DELIVERED = "delivered"
PROVIDER_ERROR = "provider_error"
PROVIDER_UNAVAILABLE = "provider_unavailable"
PROVIDER_OUTCOMES = (PROVIDER_ACCEPTED, PROVIDER_DELIVERED, PROVIDER_ERROR, PROVIDER_UNAVAILABLE)

# --------------------------------------------------------------------------- #
# Indicator intent (software only; no GPIO, no firmware)
# --------------------------------------------------------------------------- #
COLOUR_RED = "RED"
COLOUR_GREEN = "GREEN"
COLOUR_YELLOW = "YELLOW"
COLOUR_UNKNOWN = "UNKNOWN"
COLOURS = (COLOUR_RED, COLOUR_GREEN, COLOUR_YELLOW, COLOUR_UNKNOWN)

#: Adopted from P7 CP04: the yellow indication is a two-second, non-blocking window that follows a
#: **verified durable upload receipt**, not inference completion.
YELLOW_DURATION_SECONDS = 2

BUZZER_SILENT = "SILENT"
BUZZER_CRITICAL = "CRITICAL"

# --------------------------------------------------------------------------- #
# Authority mapping (bounded)
# --------------------------------------------------------------------------- #
#: GC-G06-S01 CP02: the alert-specific contract is now a reviewed G01 permission family, added with
#: an explicit role decision (OWNER/OPERATOR act, all members read, OWNER manages recipients). G04 no
#: longer borrows `inventory:read`/`device:manage`, and a caller holding an unrelated permission is
#: not admitted to an alert operation.
PERMISSION_READ = "alerts:read"
PERMISSION_ACT = "alerts:act"
PERMISSION_NOTIFY = "notifications:manage"
#: Node assignment is device administration, not an alert action: a node's (farm, plot) is an
#: authoritative fact about the installation, and the operator who manages devices declares it.
PERMISSION_DEVICE = "device:manage"

# --------------------------------------------------------------------------- #
# Refusal codes -- one per failed correspondence, so a control can assert the reason
# --------------------------------------------------------------------------- #
SCOPE_UNAVAILABLE = "SCOPE_UNAVAILABLE"
SCOPE_MISMATCH = "SCOPE_MISMATCH"
AUTHORITY_NOT_HELD = "AUTHORITY_NOT_HELD"
UNKNOWN_FACT_KIND = "UNKNOWN_FACT_KIND"
FACT_VOCABULARY_MISMATCH = "FACT_VOCABULARY_MISMATCH"
# CP01-B: the four failures that used to share FACT_VOCABULARY_MISMATCH, separated so an
# operator can tell a producer defect from a configuration defect from a broken adapter.
FACT_IDENTITY_INCOMPLETE = "FACT_IDENTITY_INCOMPLETE"
FACT_ADAPTER_FAILED = "FACT_ADAPTER_FAILED"
HANDOFF_VERSION_UNSUPPORTED = "HANDOFF_VERSION_UNSUPPORTED"
OUT_OF_SELECTED_SCOPE = "OUT_OF_SELECTED_SCOPE"
FACT_STALE_REFUSED = "FACT_STALE_REFUSED"
FACT_UNAVAILABLE_REFUSED = "FACT_UNAVAILABLE_REFUSED"
RECEIPT_UNVERIFIED = "RECEIPT_UNVERIFIED"
RESOLUTION_EVIDENCE_REQUIRED = "RESOLUTION_EVIDENCE_REQUIRED"
ALERT_NOT_FOUND = "ALERT_NOT_FOUND"
ALERT_NOT_OPEN = "ALERT_NOT_OPEN"
RECIPIENT_NOT_REGISTERED = "RECIPIENT_NOT_REGISTERED"
RECIPIENT_REVOKED = "RECIPIENT_REVOKED"
DELIVERY_NOT_LEASED = "DELIVERY_NOT_LEASED"
DELIVERY_TERMINAL = "DELIVERY_TERMINAL"
DELIVERY_UNKNOWN_OUTCOME = "DELIVERY_UNKNOWN_OUTCOME"
PROVIDER_UNAVAILABLE = "PROVIDER_UNAVAILABLE"
INDICATOR_EVIDENCE_INSUFFICIENT = "INDICATOR_EVIDENCE_INSUFFICIENT"
UNDECLARED_OPERATION = "UNDECLARED_OPERATION"
P7_REUSE_UNAVAILABLE = "P7_REUSE_UNAVAILABLE"

# --------------------------------------------------------------------------- #
# R1 (GC-G04-S01-R1) -- evidence authenticity, indicator truth, authority, fencing
# --------------------------------------------------------------------------- #
#: A timestamp further in the future than this is not "now-ish": it is a refusal.
CLOCK_SKEW_TOLERANCE_S = 60

#: The complete health evidence a node needs before G04 will say "green". One available fact is
#: not health: absence of a measurement is absence of evidence, and the remaining kinds are what
#: the node would have to report for the claim to be true.
REQUIRED_HEALTH_KINDS = ("tank_ok", "flow_ok", "reading_fresh", "device_online")

#: The accepted G02 durability contract G04 will accept recovery evidence under.
RECOVERY_EVIDENCE_VERSION = "g02-p7-handoff/1"
#: A recovery older than this cannot resolve a *current* incident.
RECOVERY_MAX_AGE_S = 900

#: Authorities that may emit producer facts, by provenance label. Anything else is refused.
DEFAULT_PRODUCERS = ("f01-sensor-gateway", "f02c-liveness-monitor", "f02c-freshness-monitor",
                     "g02-durable-scheduler", "g03-camera-lifecycle")

AUTHORITY_UNAVAILABLE = "AUTHORITY_UNAVAILABLE"
#: GC-G06-S01 CP02: a producer label is a claim, not proof of origin.
PRODUCER_UNVERIFIED = "PRODUCER_UNVERIFIED"
PRODUCER_UNSUPPORTED = "PRODUCER_UNSUPPORTED"
NODE_SCOPE_UNDECLARED = "NODE_SCOPE_UNDECLARED"
CLAIM_EXPIRED = "CLAIM_EXPIRED"
#: GC-G06-S01 R1: a health fact must be re-derivable from its producer's durable record.
PRODUCER_EVIDENCE_MISMATCH = "PRODUCER_EVIDENCE_MISMATCH"
#: No authoritative sensor producer is integrated in this candidate, so a sensor health claim has
#: nothing that can attest it.
SENSOR_PRODUCER_UNAVAILABLE = "SENSOR_PRODUCER_UNAVAILABLE"
#: A node's operational scope must come from an authoritative assignment, not from the caller.
NODE_NOT_ASSIGNED = "NODE_NOT_ASSIGNED"
CLAIM_SUPERSEDED = "CLAIM_SUPERSEDED"

#: An absolute bound on how long a notification claim may live before dispatch. Not a retry policy:
#: an expired claim is settled terminally rather than delivered late.
NOTIFICATION_CLAIM_TTL_S = 3600

#: Producer labels whose facts this candidate can *re-derive* from durable evidence.
VERIFIED_PRODUCERS = ("g02-durable-scheduler", "g03-camera-lifecycle")
#: Producer labels the accepted boundary does not expose a verifier for. Facts carrying them are
#: admitted as attention evidence only and can never support a healthy claim.
UNVERIFIED_PRODUCERS = ("f01-sensor-gateway", "f02c-liveness-monitor", "f02c-freshness-monitor")
AUTHORITY_SYNTHETIC_NOT_OPERATIONAL = "AUTHORITY_SYNTHETIC_NOT_OPERATIONAL"
PRODUCER_NOT_AUTHORIZED = "PRODUCER_NOT_AUTHORIZED"
STATE_CONFLICT = "STATE_CONFLICT"
DELIVERY_LEASE_EXPIRED = "DELIVERY_LEASE_EXPIRED"
DELIVERY_TOKEN_MISMATCH = "DELIVERY_TOKEN_MISMATCH"
EVIDENCE_NOT_DURABLE = "EVIDENCE_NOT_DURABLE"
RECOVERY_NOT_CAUSAL = "RECOVERY_NOT_CAUSAL"
RECOVERY_STALE = "RECOVERY_STALE"
RECOVERY_SCOPE_MISMATCH = "RECOVERY_SCOPE_MISMATCH"
RECOVERY_EVENT_UNVERIFIED = "RECOVERY_EVENT_UNVERIFIED"
RECOVERY_UNRELATED_SOURCE = "RECOVERY_UNRELATED_SOURCE"
RECEIPT_SCOPE_MISMATCH = "RECEIPT_SCOPE_MISMATCH"
FACT_FUTURE_REFUSED = "FACT_FUTURE_REFUSED"
HEALTH_EVIDENCE_INCOMPLETE = "HEALTH_EVIDENCE_INCOMPLETE"

#: Statuses this candidate may report. It never reports a delivery as delivered without a
#: provider outcome that says so.
STATUS_HEALTHY = "healthy"
STATUS_DEGRADED = "degraded"
STATUS_UNAVAILABLE = "unavailable"
