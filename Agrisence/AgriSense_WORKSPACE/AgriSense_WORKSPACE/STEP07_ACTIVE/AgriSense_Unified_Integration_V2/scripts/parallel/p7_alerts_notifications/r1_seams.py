"""CP01-R1 isolated scope-comparison and evidence-proposal seams.

This module is deliberately a proposal/verification boundary only. It does not
create an alert event kind, derive freshness, authorize a tenant/device, resolve
an incident, persist a lifecycle, order observations, enqueue work, or dispatch.

Scope claims are read from caller input and compared to a separately supplied
context. The only context this isolated seam can issue is explicitly synthetic
fixture context; it is not authentication. Production authority remains outside
P7 and must be supplied by a future independently accepted P5/G01 identity
boundary, the applicable F02 device/session/binding authority, and F03's
resolved-scope admission boundary.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import Enum
import hashlib
import re
from pathlib import Path
from typing import Any

from iot.f02c_contracts import FRESHNESS_STATES, LIVENESS_STATES


ENTRY_COMMIT = "3649cc69e16ecd49d80ca08a0bf806738a1f888f"
F01_SOURCE_REF = "iot/f01_contracts.py"
F01_SOURCE_BLOB_SHA1 = "33b3d6330de56f6df14e97790a25e30c21a0f45f"
F02C_SOURCE_REF = "iot/f02c_contracts.py"
F02C_SOURCE_BLOB_SHA1 = "c5f32c298fcb751c91b5522e0ab1188ce060d0f5"
PROPOSAL_SCHEMA_VERSION = "p7-evidence-proposal/1"

SCOPE_DIMENSIONS = ("tenant_id", "farm_id", "plot_id", "crop_id", "device_id")
_FORBIDDEN_AUTHORITY_FIELDS = frozenset({
    "authority", "authority_ref", "authority_status", "is_authorized",
    "membership", "principal", "role", "scope_authority", "trusted_scope",
})
_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$", re.ASCII)
_BLOB_RE = re.compile(r"^[0-9a-f]{40}$", re.ASCII)


class ScopeError(ValueError):
    """Malformed or contradictory scope claim/context."""


class ScopeUnavailable(ScopeError):
    """A required scope dimension or separate context is absent."""


class ForgedScope(ScopeError):
    """Caller input attempts to provide an authority-bearing scope field."""


class InconsistentScope(ScopeError):
    """A payload contains multiple conflicting representations of scope."""


class ScopeMismatch(ScopeError):
    """One named claim dimension differs from the separate fixture context."""

    def __init__(self, dimension: str):
        self.dimension = dimension
        # Do not echo tenant/resource values in a refusal.
        super().__init__(f"scope dimension mismatch: {dimension}")


class AuthorityUnavailable(ScopeError):
    """No usable context exists; an unverified claim is never promoted."""


@dataclass(frozen=True)
class ScopeIdentity:
    """Five separate identifiers; none is an alias for another dimension."""

    tenant_id: str
    farm_id: str
    plot_id: str
    crop_id: str
    device_id: str

    def __post_init__(self) -> None:
        for name in SCOPE_DIMENSIONS:
            value = getattr(self, name)
            if (not isinstance(value, str) or not value or value != value.strip()
                    or "\x00" in value or not _ID_RE.fullmatch(value)):
                raise ScopeUnavailable(f"scope dimension {name!r} is missing or malformed")

    def as_tuple(self) -> tuple[str, str, str, str, str]:
        return tuple(getattr(self, name) for name in SCOPE_DIMENSIONS)  # type: ignore[return-value]

    @classmethod
    def from_mapping(cls, value: Mapping[str, Any]) -> "ScopeIdentity":
        if not isinstance(value, Mapping):
            raise ScopeUnavailable("scope dimensions must be an object")
        keys = set(value.keys())
        expected = set(SCOPE_DIMENSIONS)
        if keys != expected:
            missing = expected - keys
            extra = keys - expected
            if missing:
                raise ScopeUnavailable("one or more scope dimensions are missing")
            raise ScopeError("scope object contains unsupported fields")
        return cls(**{name: value[name] for name in SCOPE_DIMENSIONS})


@dataclass(frozen=True)
class ScopeClaims:
    """Caller-controlled identifiers, always claims and never authority."""

    identity: ScopeIdentity

    @classmethod
    def from_payload(cls, payload: object) -> "ScopeClaims":
        if not isinstance(payload, Mapping):
            raise ScopeUnavailable("caller scope claims must be an object")
        folded = {str(key).strip().lower() for key in payload.keys()}
        if folded & _FORBIDDEN_AUTHORITY_FIELDS:
            raise ForgedScope("caller payload may not carry scope authority")

        flat_keys = set(payload.keys()) & set(SCOPE_DIMENSIONS)
        has_nested = "scope" in payload
        if has_nested and flat_keys:
            raise InconsistentScope("flat and nested scope claims cannot coexist")
        if has_nested:
            if set(payload.keys()) != {"scope"}:
                raise ScopeError("nested scope payload contains unsupported fields")
            raw_scope = payload.get("scope")
            if not isinstance(raw_scope, Mapping):
                raise ScopeUnavailable("nested scope claim must be an object")
            return cls(ScopeIdentity.from_mapping(raw_scope))
        return cls(ScopeIdentity.from_mapping(payload))


@dataclass(frozen=True)
class TrustedScopeContext:
    """A separately supplied test context; the only issuable authority is synthetic."""

    identity: ScopeIdentity
    provenance: str
    context_ref: str

    def __post_init__(self) -> None:
        if not isinstance(self.identity, ScopeIdentity):
            raise ScopeUnavailable("separate scope context is malformed")
        if self.provenance not in ("synthetic_fixture", "unverified"):
            raise AuthorityUnavailable("no production scope authority is implemented here")
        if (not isinstance(self.context_ref, str) or not self.context_ref.strip()
                or "\x00" in self.context_ref):
            raise ScopeUnavailable("separate scope context reference is missing or malformed")


@dataclass(frozen=True)
class ScopeMatch:
    """A synthetic fixture comparison result, not authentication or dispatch permission."""

    identity: ScopeIdentity
    context_ref: str
    authority_status: str = field(default="SYNTHETIC_FIXTURE_ONLY", init=False)
    claims_are_authority: bool = field(default=False, init=False)
    dispatch_permitted: bool = field(default=False, init=False)


def synthetic_scope_context(identity: ScopeIdentity, *, context_ref: str = "fixture-scope-01") -> TrustedScopeContext:
    """Create visibly synthetic authority for isolated tests only."""
    if not isinstance(identity, ScopeIdentity):
        raise ScopeUnavailable("synthetic fixture requires a ScopeIdentity")
    return TrustedScopeContext(identity, "synthetic_fixture", context_ref)


def compare_scope_claims(*, trusted_context: TrustedScopeContext | None,
                         claims: ScopeClaims | Mapping[str, Any] | None) -> ScopeMatch:
    """Compare all five caller claims against a separate synthetic trusted context.

    A caller payload cannot create the context: it is a distinct argument with a
    distinct type and provenance. This helper rejects missing, forged, conflicting,
    and cross-tenant claims. A successful result is explicitly synthetic and never
    permits a notification, route, dispatch, or physical action.
    """
    if trusted_context is None:
        raise AuthorityUnavailable("separate scope authority context is unavailable")
    if not isinstance(trusted_context, TrustedScopeContext):
        raise AuthorityUnavailable("separate scope context has an unsupported type")
    if trusted_context.provenance != "synthetic_fixture":
        raise AuthorityUnavailable("scope authority is unverified; caller claims cannot authorize")
    if not isinstance(trusted_context.identity, ScopeIdentity):
        raise AuthorityUnavailable("trusted scope context is inconsistent")

    if claims is None:
        raise ScopeUnavailable("caller scope claims are unavailable")
    parsed = claims if isinstance(claims, ScopeClaims) else ScopeClaims.from_payload(claims)
    if not isinstance(parsed.identity, ScopeIdentity):
        raise ScopeUnavailable("caller scope claims are inconsistent")

    for dimension in SCOPE_DIMENSIONS:
        supplied_value = getattr(parsed.identity, dimension)
        authoritative_value = getattr(trusted_context.identity, dimension)
        if supplied_value != authoritative_value:
            raise ScopeMismatch(dimension)
    return ScopeMatch(trusted_context.identity, trusted_context.context_ref)


class ProposalClassification(str, Enum):
    RECOGNIZED_SOURCE_BACKED = "recognized_source_backed"
    SYNTHETIC_FIXTURE = "synthetic_fixture"
    UNSUPPORTED_SOURCE_VERSION = "unsupported_source_or_version"
    UNKNOWN_UNAVAILABLE = "unknown_or_unavailable"
    INVALID_EVIDENCE = "invalid_evidence"


class AuthorityStatus(str, Enum):
    UNVERIFIED = "unverified_authority"


@dataclass(frozen=True)
class EvidenceProposal:
    """Versioned, inert record; authority remains unverified in this seam."""

    classification: ProposalClassification
    reason_code: str
    source_family: str | None = None
    source_ref: str | None = None
    source_version: str | None = None
    source_blob_sha1: str | None = None
    source_record_id: str | None = None
    source_event_id: str | None = None
    source_state: str | None = None
    evidence_timestamp: str | None = None
    provenance: str | None = None
    synthetic: bool | None = None
    schema_version: str = field(default=PROPOSAL_SCHEMA_VERSION, init=False)
    authority_status: AuthorityStatus = field(default=AuthorityStatus.UNVERIFIED, init=False)
    dispatch_permitted: bool = field(default=False, init=False)
    persistence_permitted: bool = field(default=False, init=False)
    lifecycle_effect: bool = field(default=False, init=False)


@dataclass(frozen=True)
class _SourceBinding:
    source_ref: str
    blob_sha1: str
    source_version: str
    states: frozenset[str]


_F02C_BINDINGS = {
    "f02c.liveness": _SourceBinding(
        F02C_SOURCE_REF,
        F02C_SOURCE_BLOB_SHA1,
        f"git-blob-sha1:{F02C_SOURCE_BLOB_SHA1}",
        frozenset(LIVENESS_STATES),
    ),
    "f02c.freshness": _SourceBinding(
        F02C_SOURCE_REF,
        F02C_SOURCE_BLOB_SHA1,
        f"git-blob-sha1:{F02C_SOURCE_BLOB_SHA1}",
        frozenset(FRESHNESS_STATES),
    ),
}


def _active_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _git_blob_sha1(path: Path) -> str:
    data = path.read_bytes()
    header = f"blob {len(data)}\0".encode("ascii")
    return hashlib.sha1(header + data).hexdigest()


def _source_file_matches(source_ref: str, expected_blob: str) -> bool:
    path = _active_root() / source_ref
    try:
        return path.is_file() and _git_blob_sha1(path) == expected_blob
    except OSError:
        return False


def _text_field(data: Mapping[str, Any], name: str, *, limit: int = 256) -> str | None:
    value = data.get(name)
    if (not isinstance(value, str) or not value or value != value.strip()
            or "\x00" in value or len(value) > limit):
        return None
    return value


def _validate_f01_timestamp(value: object) -> tuple[str | None, str | None]:
    """Reuse F01's exact offset/UTC-representability validator; no age policy."""
    if not isinstance(value, str) or not value:
        return None, "INVALID_TIMESTAMP"
    try:
        from iot import f01_contracts as f01
    except (ImportError, ModuleNotFoundError):
        return None, "F01_VALIDATOR_UNAVAILABLE"
    source_path = (_active_root() / F01_SOURCE_REF).resolve()
    try:
        if (Path(f01.__file__).resolve() != source_path
                or _git_blob_sha1(source_path) != F01_SOURCE_BLOB_SHA1):
            return None, "F01_SOURCE_VERSION_UNSUPPORTED"
        # The pinned F01 source exposes this helper as its single timestamp
        # validation implementation. It checks RFC3339 offset syntax and UTC
        # representability, not freshness or a future/age threshold.
        return f01._timestamp(value, "evidence_timestamp"), None
    except f01.ContractRejected:
        return None, "INVALID_TIMESTAMP"
    except Exception:
        return None, "F01_VALIDATOR_UNAVAILABLE"


def _proposal(classification: ProposalClassification, reason_code: str, **fields: Any) -> EvidenceProposal:
    allowed = {
        "source_family", "source_ref", "source_version", "source_blob_sha1",
        "source_record_id", "source_event_id", "source_state",
        "evidence_timestamp", "provenance", "synthetic",
    }
    return EvidenceProposal(classification, reason_code,
                            **{key: value for key, value in fields.items() if key in allowed})


def propose_source_record(record: object) -> EvidenceProposal:
    """Classify one source record without inventing freshness, health, or lifecycle.

    The v1 proposal accepts only the exact F02-C liveness/freshness source blob
    identities inventoried at the P7 entry, or a visibly synthetic fixture. The
    source version for these non-wire projections is the exact Git blob id (not a
    claimed product/schema release). Unknown/unavailable values remain unknown.
    """
    if not isinstance(record, dict):
        return _proposal(ProposalClassification.INVALID_EVIDENCE, "RECORD_NOT_OBJECT")

    if {str(key).strip().lower() for key in record} & _FORBIDDEN_AUTHORITY_FIELDS:
        return _proposal(ProposalClassification.INVALID_EVIDENCE, "CALLER_AUTHORITY_FIELD_REFUSED")
    required = {
        "source_family", "source_ref", "source_version", "source_blob_sha1",
        "source_record_id", "source_event_id", "source_state",
        "evidence_timestamp", "provenance", "synthetic",
    }
    if set(record.keys()) != required:
        return _proposal(ProposalClassification.INVALID_EVIDENCE, "FIELDS_MISSING_OR_UNSUPPORTED")

    names = {
        "source_family": 128, "source_ref": 256, "source_version": 128,
        "source_blob_sha1": 40, "source_record_id": 128,
        "source_event_id": 128, "source_state": 128, "provenance": 128,
    }
    values: dict[str, str] = {}
    for name, limit in names.items():
        value = _text_field(record, name, limit=limit)
        if value is None:
            return _proposal(ProposalClassification.INVALID_EVIDENCE,
                             f"INVALID_{name.upper()}")
        values[name] = value
    if not _BLOB_RE.fullmatch(values["source_blob_sha1"]):
        return _proposal(ProposalClassification.INVALID_EVIDENCE, "INVALID_SOURCE_BLOB_ID")
    synthetic = record.get("synthetic")
    if type(synthetic) is not bool:
        return _proposal(ProposalClassification.INVALID_EVIDENCE, "SYNTHETIC_MUST_BE_BOOLEAN")
    provenance = values["provenance"]
    if (provenance == "synthetic_fixture") != synthetic:
        return _proposal(ProposalClassification.INVALID_EVIDENCE,
                         "SYNTHETIC_PROVENANCE_FLAG_MISMATCH", **values, synthetic=synthetic)

    timestamp, timestamp_error = _validate_f01_timestamp(record.get("evidence_timestamp"))
    if timestamp_error == "F01_VALIDATOR_UNAVAILABLE":
        return _proposal(ProposalClassification.UNKNOWN_UNAVAILABLE,
                         "F01_TIMESTAMP_VALIDATOR_UNAVAILABLE", **values,
                         evidence_timestamp=record.get("evidence_timestamp"), synthetic=synthetic)
    if timestamp_error == "F01_SOURCE_VERSION_UNSUPPORTED":
        return _proposal(ProposalClassification.UNSUPPORTED_SOURCE_VERSION,
                         timestamp_error, **values,
                         evidence_timestamp=record.get("evidence_timestamp"), synthetic=synthetic)
    if timestamp_error is not None:
        return _proposal(ProposalClassification.INVALID_EVIDENCE, timestamp_error,
                         **values, evidence_timestamp=record.get("evidence_timestamp"), synthetic=synthetic)

    if synthetic:
        return _proposal(ProposalClassification.SYNTHETIC_FIXTURE, "EXPLICIT_SYNTHETIC_FIXTURE",
                         **values, evidence_timestamp=timestamp, synthetic=True)

    family = values["source_family"]
    binding = _F02C_BINDINGS.get(family)
    if binding is None:
        return _proposal(ProposalClassification.UNSUPPORTED_SOURCE_VERSION,
                         "SOURCE_FAMILY_NOT_REGISTERED", **values,
                         evidence_timestamp=timestamp, synthetic=False)
    if (values["source_ref"] != binding.source_ref
            or values["source_blob_sha1"] != binding.blob_sha1
            or values["source_version"] != binding.source_version
            or not _source_file_matches(binding.source_ref, binding.blob_sha1)):
        return _proposal(ProposalClassification.UNSUPPORTED_SOURCE_VERSION,
                         "SOURCE_REF_OR_VERSION_NOT_PINNED", **values,
                         evidence_timestamp=timestamp, synthetic=False)
    if values["source_state"] not in binding.states:
        return _proposal(ProposalClassification.INVALID_EVIDENCE,
                         "STATE_OUTSIDE_PINNED_SOURCE_VOCABULARY", **values,
                         evidence_timestamp=timestamp, synthetic=False)
    if values["source_state"] in {"UNKNOWN", "UNAVAILABLE"}:
        return _proposal(ProposalClassification.UNKNOWN_UNAVAILABLE,
                         "SOURCE_STATE_UNKNOWN_OR_UNAVAILABLE", **values,
                         evidence_timestamp=timestamp, synthetic=False)
    return _proposal(ProposalClassification.RECOGNIZED_SOURCE_BACKED,
                     "SOURCE_REF_AND_STATE_RECOGNIZED", **values,
                     evidence_timestamp=timestamp, synthetic=False)


def propose_f01_message(raw: str | bytes, *, expected_deployment: object,
                        expected_protocol_version: str) -> EvidenceProposal:
    """Validate a raw F01 frame with the pinned F01 contract before proposing it.

    F01 validation establishes structural/version/digest validity only. It does
    not authenticate the node, session, tenant, farm, plot, crop, or device and it
    does not authorize a notification or actuation.
    """
    if not isinstance(raw, (str, bytes)):
        return _proposal(ProposalClassification.INVALID_EVIDENCE, "RAW_F01_MESSAGE_REQUIRED")
    try:
        from iot import f01_contracts as f01
    except (ImportError, ModuleNotFoundError):
        return _proposal(ProposalClassification.UNKNOWN_UNAVAILABLE,
                         "F01_VALIDATOR_UNAVAILABLE", source_ref=F01_SOURCE_REF,
                         source_version=expected_protocol_version if isinstance(expected_protocol_version, str) else None,
                         source_blob_sha1=F01_SOURCE_BLOB_SHA1)

    supported_versions = {
        f01.PROTOCOL_VERSION, f01.PROTOCOL_VERSION_V2, f01.PROTOCOL_VERSION_V3,
    }
    if (not isinstance(expected_protocol_version, str)
            or expected_protocol_version not in supported_versions):
        return _proposal(ProposalClassification.UNSUPPORTED_SOURCE_VERSION,
                         "F01_PROTOCOL_VERSION_UNSUPPORTED", source_ref=F01_SOURCE_REF,
                         source_version=expected_protocol_version if isinstance(expected_protocol_version, str) else None,
                         source_blob_sha1=F01_SOURCE_BLOB_SHA1)
    source_path = (_active_root() / F01_SOURCE_REF).resolve()
    try:
        source_matches = (Path(f01.__file__).resolve() == source_path
                          and _git_blob_sha1(source_path) == F01_SOURCE_BLOB_SHA1)
    except OSError:
        source_matches = False
    if not source_matches:
        return _proposal(ProposalClassification.UNSUPPORTED_SOURCE_VERSION,
                         "F01_SOURCE_BLOB_NOT_PINNED", source_ref=F01_SOURCE_REF,
                         source_version=expected_protocol_version,
                         source_blob_sha1=F01_SOURCE_BLOB_SHA1)

    try:
        parsed = f01.parse_strict_json(raw)
        if not isinstance(parsed, dict) or not isinstance(parsed.get("content"), dict):
            return _proposal(ProposalClassification.INVALID_EVIDENCE,
                             "F01_WRAPPER_OR_CONTENT_INVALID", source_ref=F01_SOURCE_REF,
                             source_version=expected_protocol_version,
                             source_blob_sha1=F01_SOURCE_BLOB_SHA1)
        content_version = parsed["content"].get("protocol_version")
        if content_version != expected_protocol_version:
            return _proposal(ProposalClassification.UNSUPPORTED_SOURCE_VERSION,
                             "F01_PROTOCOL_VERSION_MISMATCH", source_ref=F01_SOURCE_REF,
                             source_version=(content_version if isinstance(content_version, str) else None),
                             source_blob_sha1=F01_SOURCE_BLOB_SHA1)
        deployment_type = getattr(f01, "Deployment", None)
        if deployment_type is None or not isinstance(expected_deployment, deployment_type):
            return _proposal(ProposalClassification.UNKNOWN_UNAVAILABLE,
                             "TRUSTED_EXPECTED_DEPLOYMENT_UNAVAILABLE", source_ref=F01_SOURCE_REF,
                             source_version=expected_protocol_version,
                             source_blob_sha1=F01_SOURCE_BLOB_SHA1)
        message = f01.validate_message(
            raw,
            expected_deployment=expected_deployment,
            expected_protocol_version=expected_protocol_version,
        )
    except f01.ContractRejected:
        return _proposal(ProposalClassification.INVALID_EVIDENCE,
                         "F01_CONTRACT_REJECTED", source_ref=F01_SOURCE_REF,
                         source_version=expected_protocol_version,
                         source_blob_sha1=F01_SOURCE_BLOB_SHA1)
    except Exception:
        return _proposal(ProposalClassification.INVALID_EVIDENCE,
                         "F01_VALIDATION_FAILED", source_ref=F01_SOURCE_REF,
                         source_version=expected_protocol_version,
                         source_blob_sha1=F01_SOURCE_BLOB_SHA1)

    kind = message.kind
    if kind not in {"telemetry", "heartbeat", "result", "operation_evidence",
                    "capture_status", "image_upload", "image_receipt"}:
        return _proposal(ProposalClassification.INVALID_EVIDENCE,
                         "F01_KIND_IS_NOT_EVIDENCE", source_ref=F01_SOURCE_REF,
                         source_version=message.protocol_version,
                         source_blob_sha1=F01_SOURCE_BLOB_SHA1,
                         source_family=f"f01.{kind}", source_event_id=message.event_id,
                         source_record_id=message.event_id, source_state=kind)

    body = message.body
    evidence = getattr(body, "evidence", None)
    state = getattr(body, "outcome", None) or getattr(body, "status", None) or kind
    quality = getattr(evidence, "quality", None)
    if quality is None and isinstance(body, tuple):
        qualities = tuple(getattr(item, "quality", None) for item in body)
        if any(value in ("unknown", "unavailable") for value in qualities):
            quality = "unknown"
    provenance = (getattr(evidence, "calibration_provenance", None)
                  or getattr(evidence, "provenance", None))
    synthetic = getattr(evidence, "synthetic", None)
    evidence_timestamp = (getattr(evidence, "evidence_timestamp", None)
                          or getattr(body, "observed_at", None)
                          or getattr(body, "expires_at", None)
                          or message.sent_at)
    if provenance == "synthetic_fixture":
        # F01's window evidence uses provenance alone; pump evidence additionally
        # requires synthetic=true in its own frozen validator.
        is_fixture = synthetic is True or not hasattr(evidence, "synthetic")
        if not is_fixture:
            return _proposal(ProposalClassification.INVALID_EVIDENCE,
                             "F01_SYNTHETIC_PROVENANCE_FLAG_MISMATCH",
                             source_ref=F01_SOURCE_REF, source_version=message.protocol_version,
                             source_blob_sha1=F01_SOURCE_BLOB_SHA1,
                             source_family=f"f01.{kind}", source_record_id=message.event_id,
                             source_event_id=message.event_id, source_state=str(state),
                             evidence_timestamp=evidence_timestamp,
                             provenance=provenance, synthetic=synthetic)
        classification = ProposalClassification.SYNTHETIC_FIXTURE
        reason_code = "F01_EXPLICIT_SYNTHETIC_FIXTURE"
    elif (state in ("unknown", "unavailable")
          or quality in ("unknown", "unavailable")):
        classification = ProposalClassification.UNKNOWN_UNAVAILABLE
        reason_code = "F01_UNKNOWN_OR_UNAVAILABLE_STATE"
    else:
        classification = ProposalClassification.RECOGNIZED_SOURCE_BACKED
        reason_code = "F01_MESSAGE_VALIDATED_SOURCE_UNVERIFIED"

    return _proposal(classification, reason_code,
                     source_ref=F01_SOURCE_REF,
                     source_version=message.protocol_version,
                     source_blob_sha1=F01_SOURCE_BLOB_SHA1,
                     source_family=f"f01.{kind}",
                     source_record_id=message.event_id,
                     source_event_id=message.event_id,
                     source_state=str(state),
                     evidence_timestamp=evidence_timestamp,
                     provenance=provenance,
                     synthetic=synthetic)


__all__ = [
    "AuthorityStatus", "AuthorityUnavailable", "EvidenceProposal", "ForgedScope",
    "InconsistentScope", "PROPOSAL_SCHEMA_VERSION", "ProposalClassification",
    "SCOPE_DIMENSIONS", "ScopeClaims", "ScopeError", "ScopeIdentity",
    "ScopeMatch", "ScopeMismatch", "ScopeUnavailable", "TrustedScopeContext",
    "compare_scope_claims", "propose_f01_message", "propose_source_record",
    "synthetic_scope_context",
]
