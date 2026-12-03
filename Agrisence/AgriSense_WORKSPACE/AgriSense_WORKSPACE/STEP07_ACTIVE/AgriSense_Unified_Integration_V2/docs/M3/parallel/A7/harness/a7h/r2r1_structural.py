"""G01 — actual structural ingress evaluation for unparsable canonical vectors.

Why this module exists
----------------------
The selected broker adapter always produces a *well-formed* envelope: the
original device bytes are carried base64-encoded inside
``a7_payload_b64`` (see ``a7_build_envelope`` in ``plugin/a7_identity_forward.c``).
A canonical vector whose own bytes are not valid JSON (``duplicate_keys``,
``underflow``, ``malformed``) therefore cannot be rejected at the boundary's
outer envelope parse. R2 nevertheless predicted ``raw_json_parse`` for them and
never started a receiver, so its "refused before the boundary" bookkeeping was
not an observation at all.

This module states, and a control then verifies, the *actual* causal chain: the
payload survives transport byte-for-byte inside the envelope and is rejected by
the accepted strict parser when the boundary decodes it. ``eval_structure``
performs exactly the decode the boundary performs and then calls the pinned F01
strict parser, so the expected stage is derived from the live authorities rather
than asserted.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
from typing import Any

from a7h.f01reuse import F01Authorities

#: Envelope keys the selected adapter emits and the boundary requires.
ENVELOPE_REQUIRED_KEYS = (
    "a7_envelope",
    "a7_synthetic",
    "a7_authenticated",
    "a7_authenticated_username",
    "a7_client_id",
    "a7_source_topic",
    "a7_qos",
    "a7_retain",
    "a7_payload_len",
    "a7_payload_b64",
)

#: The stage at which a structurally invalid decoded payload must terminate.
STRUCTURAL_STAGE = "trusted_context.raw_json_parse"


def decode_envelope(envelope: bytes) -> dict[str, Any]:
    """Decode the adapter envelope exactly as the boundary does (no leniency)."""
    import json

    parsed = json.loads(envelope.decode("utf-8"))
    missing = [k for k in ENVELOPE_REQUIRED_KEYS if k not in parsed]
    if missing:
        raise ValueError(f"envelope missing required keys: {missing}")
    try:
        payload = base64.b64decode(parsed["a7_payload_b64"], validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError(f"a7_payload_b64 is not valid base64: {exc}") from exc
    parsed["_decoded_payload"] = payload
    parsed["_decoded_payload_sha256"] = hashlib.sha256(payload).hexdigest()
    parsed["_decoded_payload_len"] = len(payload)
    return parsed


def eval_structure(f01: F01Authorities, raw_vector_bytes: bytes) -> dict[str, Any]:
    """Derive what the accepted parser does with these exact canonical bytes.

    Returns the derived stage and reason, and the same call the boundary makes
    (``parse_strict_json``) is the one used here, so the derivation cannot drift
    from the accepted validation authority.
    """
    result: dict[str, Any] = {
        "canonical_bytes_len": len(raw_vector_bytes),
        "canonical_bytes_sha256": hashlib.sha256(raw_vector_bytes).hexdigest(),
        "derived_stage": None,
        "derived_reason": None,
        "derived_admitted": False,
    }
    try:
        f01.parse_strict_json(raw_vector_bytes)
    except f01.ContractRejected as exc:  # type: ignore[attr-defined]
        result["derived_stage"] = STRUCTURAL_STAGE
        result["derived_reason"] = str(exc)
        return result
    result["derived_stage"] = "trusted_context.envelope_structure"
    result["derived_reason"] = "unexpected: canonical bytes parsed as strict JSON"
    return result


def transport_preserves_bytes(envelope: dict[str, Any], raw_vector_bytes: bytes) -> bool:
    """The decoded envelope payload must equal the canonical bytes exactly."""
    return envelope["_decoded_payload"] == raw_vector_bytes


def evaluate_received_envelope(f01: F01Authorities, envelope: bytes) -> dict[str, Any]:
    """Full structural evaluation of one *actually received* envelope.

    Mirrors the boundary: decode envelope -> decode payload -> strict parse.
    """
    decoded = decode_envelope(envelope)
    payload = decoded["_decoded_payload"]
    evaluation = eval_structure(f01, payload)
    return {
        "decoded": decoded,
        "payload_sha256": decoded["_decoded_payload_sha256"],
        "payload_len": decoded["_decoded_payload_len"],
        **{f"payload_{k}": v for k, v in evaluation.items()},
    }
