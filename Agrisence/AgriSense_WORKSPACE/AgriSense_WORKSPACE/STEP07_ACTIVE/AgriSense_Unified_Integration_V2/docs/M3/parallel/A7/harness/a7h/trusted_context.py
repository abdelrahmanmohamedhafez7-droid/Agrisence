"""Trusted transport context evaluation for the A7-CP01 isolated harness.

This module models the *server-owned* decision that a future F02-B4 ingestion
boundary would have to make, using only:

  * broker-derived transport metadata (the authenticated principal, the source
    topic, the transport flags), and
  * synthetic server-owned state (``synthetic.SyntheticRegistry``), and
  * the accepted F01 authorities (``f01reuse.F01Authorities``).

It is an isolated feasibility model. It is NOT an authoritative registry, NOT a
replay ledger, NOT a command ledger and NOT a production gateway. It records no
durable state: every evaluation is a pure function of its inputs plus the
in-memory synthetic state of the current experiment.

Stage naming is deliberately explicit so each negative control can report the
actual causal rejection stage.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
from dataclasses import dataclass, field
from typing import Any

from .f01reuse import F01Authorities
from .synthetic import SyntheticRegistry

# --- stage identifiers -----------------------------------------------------
ST_ENVELOPE = "trusted_context.envelope_structure"
ST_PRINCIPAL_PRESENT = "trusted_context.principal_present"
ST_PRINCIPAL_MAPPING = "trusted_context.principal_mapping"
ST_LIFECYCLE = "trusted_context.credential_lifecycle"
ST_TOPIC_BINDING = "trusted_context.source_topic_binding"
ST_RAW_PARSE = "trusted_context.raw_json_parse"
ST_F01 = "trusted_context.f01_validation"
ST_IDENTITY_CLAIM = "trusted_context.identity_claim"
ST_SESSION = "trusted_context.session_binding"
ST_BOOT = "trusted_context.boot_binding"
ST_BINDING_REVISION = "trusted_context.binding_revision"
ST_STREAM_CAPABILITY = "trusted_context.stream_capability"
ST_CHANNEL_CAPABILITY = "trusted_context.channel_capability"
ST_RESOURCE_CAPABILITY = "trusted_context.resource_capability"
ST_TRANSPORT_POLICY = "trusted_context.transport_policy"
ST_TRANSPORT_RETAIN = "trusted_context.transport_policy_retain"
ST_ACCEPTED = "trusted_context.accepted"

ALL_STAGES = (
    ST_ENVELOPE,
    ST_PRINCIPAL_PRESENT,
    ST_PRINCIPAL_MAPPING,
    ST_LIFECYCLE,
    ST_TOPIC_BINDING,
    ST_RAW_PARSE,
    ST_F01,
    ST_IDENTITY_CLAIM,
    ST_SESSION,
    ST_BOOT,
    ST_BINDING_REVISION,
    ST_STREAM_CAPABILITY,
    ST_CHANNEL_CAPABILITY,
    ST_RESOURCE_CAPABILITY,
    ST_TRANSPORT_POLICY,
    ST_TRANSPORT_RETAIN,
    ST_ACCEPTED,
)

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

BROKER_PROPERTY_KEYS = (
    "a7-authenticated",
    "a7-authenticated-principal",
    "a7-client-id",
    "a7-source-topic",
    "a7-synthetic",
)


@dataclass
class Decision:
    admitted: bool
    stage: str
    reason: str
    trusted: dict[str, Any] = field(default_factory=dict)
    claims: dict[str, Any] = field(default_factory=dict)
    transport: dict[str, Any] = field(default_factory=dict)
    detail: dict[str, Any] = field(default_factory=dict)
    f01_outcome: str = "not_reached"  # not_reached | accepted | rejected
    f01_rejection_stage: str | None = None
    f01_rejection_reason: str | None = None

    def summary(self) -> dict[str, Any]:
        return {
            "admitted": self.admitted,
            "stage": self.stage,
            "reason": self.reason,
            "f01_outcome": self.f01_outcome,
            "f01_rejection_stage": self.f01_rejection_stage,
            "f01_rejection_reason": self.f01_rejection_reason,
            "trusted": self.trusted,
            "claims": self.claims,
            "transport": self.transport,
            "detail": self.detail,
        }


class TrustedContextEvaluator:
    def __init__(
        self,
        registry: SyntheticRegistry,
        f01: F01Authorities,
        *,
        allow_image_upload_over_mqtt: bool = False,
    ):
        self.registry = registry
        self.f01 = f01
        self.allow_image_upload_over_mqtt = allow_image_upload_over_mqtt

    # ------------------------------------------------------------------
    # entry points
    # ------------------------------------------------------------------
    def evaluate_envelope(
        self,
        received_payload: bytes,
        *,
        observed_topic: str,
        observed_qos: int,
        observed_retain: bool,
        observed_dup: bool,
        observed_user_properties: tuple[tuple[str, str], ...] = (),
    ) -> Decision:
        transport = {
            "mode": "envelope",
            "observed_topic": observed_topic,
            "observed_qos": observed_qos,
            "observed_retain": observed_retain,
            "observed_dup": observed_dup,
            "observed_user_properties": [list(p) for p in observed_user_properties],
            "received_payload_len": len(received_payload),
            "received_payload_sha256": hashlib.sha256(received_payload).hexdigest(),
        }

        try:
            envelope = json.loads(received_payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            return Decision(False, ST_ENVELOPE, f"envelope is not UTF-8 JSON: {exc}", transport=transport)
        if not isinstance(envelope, dict):
            return Decision(False, ST_ENVELOPE, "envelope is not a JSON object", transport=transport)
        missing = [k for k in ENVELOPE_REQUIRED_KEYS if k not in envelope]
        if missing:
            return Decision(
                False, ST_ENVELOPE, f"envelope missing keys: {missing}", transport=transport
            )
        if envelope.get("a7_synthetic") is not True:
            return Decision(False, ST_ENVELOPE, "envelope is not marked synthetic", transport=transport)
        if envelope.get("a7_envelope") != "1":
            return Decision(
                False, ST_ENVELOPE, f"unsupported envelope version {envelope.get('a7_envelope')!r}",
                transport=transport,
            )

        try:
            raw = base64.b64decode(envelope["a7_payload_b64"], validate=True)
        except (binascii.Error, TypeError, ValueError) as exc:
            return Decision(False, ST_ENVELOPE, f"payload base64 invalid: {exc}", transport=transport)
        if len(raw) != envelope["a7_payload_len"]:
            return Decision(
                False,
                ST_ENVELOPE,
                f"payload length mismatch: declared {envelope['a7_payload_len']} actual {len(raw)}",
                transport=transport,
            )

        source_topic = envelope["a7_source_topic"]
        if not isinstance(source_topic, str) or not source_topic:
            return Decision(False, ST_ENVELOPE, "source topic missing", transport=transport)
        expected_topic = self.registry.trusted_prefix + source_topic
        if observed_topic != expected_topic:
            return Decision(
                False,
                ST_ENVELOPE,
                f"envelope delivered on unexpected topic {observed_topic!r} (expected {expected_topic!r})",
                transport=transport,
            )

        transport.update(
            {
                "broker_source_topic": source_topic,
                "broker_client_id": envelope.get("a7_client_id"),
                "broker_qos": envelope.get("a7_qos"),
                "broker_retain": envelope.get("a7_retain"),
                "broker_authenticated_flag": envelope.get("a7_authenticated"),
                "raw_bytes_len": len(raw),
                "raw_bytes_sha256": hashlib.sha256(raw).hexdigest(),
            }
        )

        principal = envelope.get("a7_authenticated_username")
        authenticated = envelope.get("a7_authenticated") is True
        return self._evaluate_common(
            principal if isinstance(principal, str) else None,
            authenticated,
            source_topic,
            raw,
            transport,
        )

    def evaluate_properties(
        self,
        raw: bytes,
        *,
        observed_topic: str,
        observed_qos: int,
        observed_retain: bool,
        observed_dup: bool,
        observed_user_properties: tuple[tuple[str, str], ...],
    ) -> Decision:
        props = dict(observed_user_properties)
        transport = {
            "mode": "property",
            "observed_topic": observed_topic,
            "observed_qos": observed_qos,
            "observed_retain": observed_retain,
            "observed_dup": observed_dup,
            "observed_user_properties": [list(p) for p in observed_user_properties],
            "received_payload_len": len(raw),
            "received_payload_sha256": hashlib.sha256(raw).hexdigest(),
            "raw_bytes_len": len(raw),
            "raw_bytes_sha256": hashlib.sha256(raw).hexdigest(),
        }
        unknown = sorted(k for k in props if k.startswith("a7-") and k not in BROKER_PROPERTY_KEYS)
        if unknown:
            return Decision(
                False, ST_ENVELOPE, f"unexpected a7-* user properties: {unknown}", transport=transport
            )
        missing = [k for k in BROKER_PROPERTY_KEYS if k not in props]
        if missing:
            return Decision(
                False, ST_ENVELOPE, f"missing broker user properties: {missing}", transport=transport
            )
        if props.get("a7-synthetic") != "true":
            return Decision(False, ST_ENVELOPE, "a7-synthetic property is not 'true'", transport=transport)
        source_topic = props.get("a7-source-topic", "")
        if not source_topic:
            return Decision(False, ST_ENVELOPE, "a7-source-topic property empty", transport=transport)
        # Property mode does not relocate the message: the delivered topic must be
        # exactly the topic the broker says it came from. This is the strongest
        # check available without a broker-side MAC; see the property-mode forgery
        # control for what it does not cover.
        if observed_topic != source_topic:
            return Decision(
                False,
                ST_ENVELOPE,
                f"properties delivered on unexpected topic {observed_topic!r} "
                f"(broker-declared source {source_topic!r})",
                transport=transport,
            )
        authenticated = props.get("a7-authenticated") == "true"
        principal = props.get("a7-authenticated-principal")
        transport.update(
            {
                "broker_source_topic": source_topic,
                "broker_client_id": props.get("a7-client-id"),
                "broker_authenticated_flag": authenticated,
            }
        )
        return self._evaluate_common(
            principal if isinstance(principal, str) and principal else None,
            authenticated,
            source_topic,
            raw,
            transport,
        )

    def evaluate_plain(
        self,
        raw: bytes,
        *,
        observed_topic: str,
        observed_qos: int,
        observed_retain: bool,
        observed_dup: bool,
        observed_user_properties: tuple[tuple[str, str], ...] = (),
    ) -> Decision:
        """Ordinary subscriber baseline: no broker-derived principal is available."""
        transport = {
            "mode": "plain_subscriber",
            "observed_topic": observed_topic,
            "observed_qos": observed_qos,
            "observed_retain": observed_retain,
            "observed_dup": observed_dup,
            "observed_user_properties": [list(p) for p in observed_user_properties],
            "received_payload_len": len(raw),
            "received_payload_sha256": hashlib.sha256(raw).hexdigest(),
            "raw_bytes_len": len(raw),
            "raw_bytes_sha256": hashlib.sha256(raw).hexdigest(),
        }
        return Decision(
            False,
            ST_PRINCIPAL_PRESENT,
            "ordinary MQTT subscriber observation carries no broker-derived publisher principal; "
            "caller-supplied properties and topic strings are not authenticated",
            transport=transport,
        )

    # ------------------------------------------------------------------
    # shared staged evaluation
    # ------------------------------------------------------------------
    def _evaluate_common(
        self,
        principal: str | None,
        authenticated: bool,
        source_topic: str,
        raw: bytes,
        transport: dict[str, Any],
    ) -> Decision:
        if not authenticated or not principal:
            return Decision(
                False,
                ST_PRINCIPAL_PRESENT,
                "no broker-authenticated principal is present on this transport observation",
                transport=transport,
            )

        node = self.registry.node_for_principal(principal)
        if node is None:
            return Decision(
                False,
                ST_PRINCIPAL_MAPPING,
                f"authenticated principal {principal!r} has no server-owned node mapping",
                transport=transport,
                trusted={"trusted_principal": principal},
            )
        if node.lifecycle != "active":
            return Decision(
                False,
                ST_LIFECYCLE,
                f"node {node.node_id} lifecycle is {node.lifecycle!r}; credential_version="
                f"{node.credential_version}",
                transport=transport,
                trusted={"trusted_principal": principal, "trusted_node_id": node.node_id},
            )

        trusted = {
            "trusted_principal": principal,
            "trusted_node_id": node.node_id,
            "trusted_tenant_id": node.tenant_id,
            "trusted_role": node.role,
            "trusted_deployment": {
                "mode": node.deployment_mode,
                "environment": node.deployment_environment,
            },
            "trusted_binding_revision": node.binding_revision,
            "trusted_session_id": node.session_id,
            "trusted_boot_id": node.boot_id,
            "trusted_source_topic": source_topic,
            "trusted_transport_metadata_source": transport.get("mode"),
        }

        parsed_topic = self.registry.parse_topic(source_topic)
        if parsed_topic is None:
            return Decision(
                False,
                ST_TOPIC_BINDING,
                f"source topic {source_topic!r} is not in the server-owned topic shape",
                transport=transport,
                trusted=trusted,
            )
        topic_tenant, topic_node, topic_stream = parsed_topic
        if topic_tenant != node.tenant_id or topic_node != node.node_id:
            return Decision(
                False,
                ST_TOPIC_BINDING,
                f"source topic {source_topic!r} does not match the principal's server-owned "
                f"tenant/node ({node.tenant_id}/{node.node_id})",
                transport=transport,
                trusted=trusted,
            )

        try:
            self.f01.parse_strict_json(raw)
        except self.f01.ContractRejected as exc:
            return Decision(
                False, ST_RAW_PARSE, f"accepted strict JSON parse rejected: {exc}",
                transport=transport, trusted=trusted,
                f01_outcome="rejected",
                f01_rejection_stage=ST_RAW_PARSE,
                f01_rejection_reason=str(exc),
            )

        expected_deployment = self.f01.Deployment(node.deployment_mode, node.deployment_environment)
        try:
            message = self.f01.validate_message(
                raw,
                expected_deployment=expected_deployment,
                expected_protocol_version=self.registry.expected_protocol_version,
            )
        except self.f01.ContractRejected as exc:
            return Decision(
                False,
                ST_F01,
                f"accepted F01 validation rejected: {exc}",
                transport=transport,
                trusted=trusted,
                f01_outcome="rejected",
                f01_rejection_stage=ST_F01,
                f01_rejection_reason=str(exc),
            )

        try:
            wrapper = self.f01.parse_strict_json(raw)
            content = wrapper["content"]
            body = content["body"]
        except Exception as exc:  # pragma: no cover - validate_message already parsed
            return Decision(False, ST_F01, f"unexpected re-parse failure: {exc}", transport=transport, trusted=trusted)

        accepted_f01 = {"f01_outcome": "accepted"}
        claims = {
            "claimed_node_id": content["node_id"],
            "claimed_boot_id": content["boot_id"],
            "claimed_session_id": wrapper["session_id"],
            "claimed_binding_revision": content["binding_revision"],
            "claimed_mode": content["mode"],
            "claimed_environment": content["environment"],
            "claimed_stream": content["stream"],
            "claimed_kind": content["kind"],
            "claimed_direction": content["direction"],
            "claimed_sequence": content["sequence"],
            "claimed_event_id": content["event_id"],
            "claimed_sent_at": content["sent_at"],
            "claimed_sha256": wrapper["sha256"],
            "f01_protocol_version": message.protocol_version,
            "f01_digest": message.content_sha256,
        }

        if content["node_id"] != node.node_id:
            return Decision(
                False,
                ST_IDENTITY_CLAIM,
                f"payload claims node_id {content['node_id']!r} but the authenticated principal maps "
                f"to {node.node_id!r}; the trusted principal is authoritative",
                transport=transport,
                trusted=trusted,
                claims=claims,
                **accepted_f01,
            )
        if wrapper["session_id"] != node.session_id:
            return Decision(
                False,
                ST_SESSION,
                f"payload session_id {wrapper['session_id']!r} is not the active server-owned session "
                f"{node.session_id!r}",
                transport=transport,
                trusted=trusted,
                claims=claims,
                **accepted_f01,
            )
        if content["boot_id"] != node.boot_id:
            return Decision(
                False,
                ST_BOOT,
                f"payload boot_id {content['boot_id']!r} is not the active server-owned boot "
                f"{node.boot_id!r}",
                transport=transport,
                trusted=trusted,
                claims=claims,
                **accepted_f01,
            )
        if content["binding_revision"] != node.binding_revision:
            return Decision(
                False,
                ST_BINDING_REVISION,
                f"payload binding_revision {content['binding_revision']} is not the active server-owned "
                f"revision {node.binding_revision}",
                transport=transport,
                trusted=trusted,
                claims=claims,
                **accepted_f01,
            )

        stream = content["stream"]
        direction = self.registry.direction_of(stream)
        if direction != "up":
            return Decision(
                False,
                ST_STREAM_CAPABILITY,
                f"stream {stream!r} is direction {direction!r}; a device principal may not publish it",
                transport=transport,
                trusted=trusted,
                claims=claims,
                **accepted_f01,
            )
        if stream != topic_stream:
            return Decision(
                False,
                ST_STREAM_CAPABILITY,
                f"payload stream {stream!r} does not match source topic stream {topic_stream!r}",
                transport=transport,
                trusted=trusted,
                claims=claims,
                **accepted_f01,
            )
        if not node.has_stream(stream):
            return Decision(
                False,
                ST_STREAM_CAPABILITY,
                f"node {node.node_id} is not bound to stream {stream!r}; bound streams={list(node.streams)}",
                transport=transport,
                trusted=trusted,
                claims=claims,
                **accepted_f01,
            )

        if stream == "telemetry":
            readings = body.get("readings", [])
            channels = [r.get("channel_id") for r in readings if isinstance(r, dict)]
            claims["claimed_channel_ids"] = channels
            unauthorized = [c for c in channels if not node.has_channel(c)]
            if unauthorized:
                return Decision(
                    False,
                    ST_CHANNEL_CAPABILITY,
                    f"node {node.node_id} is not bound to channel(s) {unauthorized}; "
                    f"bound channels={list(node.channels)}",
                    transport=transport,
                    trusted=trusted,
                    claims=claims,
                    **accepted_f01,
                )

        resource_type = body.get("resource_type")
        resource_key = body.get("resource_key")
        if isinstance(resource_type, str) and isinstance(resource_key, str):
            claims["claimed_resource_type"] = resource_type
            claims["claimed_resource_key"] = resource_key
            if not node.has_resource(resource_type, resource_key):
                return Decision(
                    False,
                    ST_RESOURCE_CAPABILITY,
                    f"node {node.node_id} holds no {resource_type} grant for {resource_key!r}; "
                    f"granted={list(node.resource_keys(resource_type))}",
                    transport=transport,
                    trusted=trusted,
                    claims=claims,
                    **accepted_f01,
                )

        if transport.get("broker_retain") is True:
            return Decision(
                False,
                ST_TRANSPORT_RETAIN,
                "retained inbound delivery is refused: no accepted F01 or registry authority "
                "defines a retained upstream class, so retention is never treated as freshness",
                transport=transport,
                trusted=trusted,
                claims=claims,
                **accepted_f01,
            )

        if stream == "image_upload" and not self.allow_image_upload_over_mqtt:
            return Decision(
                False,
                ST_TRANSPORT_POLICY,
                "image_upload is refused on the MQTT transport: the accepted camera upload boundary "
                "is HTTPS with its own identity and capability; no camera bytes or inference are "
                "carried here",
                transport=transport,
                trusted=trusted,
                claims=claims,
                **accepted_f01,
            )

        return Decision(
            True,
            ST_ACCEPTED,
            "broker-authenticated principal mapped to server-owned node; all server-owned bindings "
            "and capabilities satisfied",
            transport=transport,
            trusted=trusted,
            claims=claims,
            **accepted_f01,
        )
