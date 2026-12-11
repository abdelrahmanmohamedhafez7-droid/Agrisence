"""Synthetic server-owned state for the A7-CP01 isolated harness.

The state in ``fixtures/synthetic_registry.json`` is the *server-owned* side of
the experiments: principal -> node mapping, tenant scope, deployment, binding
revision, capabilities, boot and session identity. Nothing here is derived from
a wire message, a topic string or a client identifier.

This is NOT an authoritative registry. F02-B4 owns the real registry, replay
and receipt semantics; F02-C owns freshness and recovery; F03 owns the command
ledger. The lifecycle mutators below exist only so the isolated authorization
harness can represent stale sessions, superseded boots and revoked credentials
without inventing policy for those milestones.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

HARNESS_ROOT = Path(__file__).resolve().parent.parent
FIXTURE_PATH = HARNESS_ROOT / "fixtures" / "synthetic_registry.json"


@dataclass
class NodeState:
    node_id: str
    tenant_id: str
    role: str
    principal: str
    credential_version: int
    lifecycle: str
    deployment_mode: str
    deployment_environment: str
    binding_revision: int
    binding_status: str
    streams: tuple[str, ...]
    channels: tuple[str, ...]
    resources: tuple[dict[str, str], ...]
    boot_id: str
    boot_state: str
    session_id: str
    session_state: str
    superseded_boots: tuple[str, ...] = field(default_factory=tuple)
    superseded_sessions: tuple[str, ...] = field(default_factory=tuple)
    acl_extra_write_streams: tuple[str, ...] = field(default_factory=tuple)

    def has_stream(self, stream: str) -> bool:
        return stream in self.streams

    def has_channel(self, channel_id: str) -> bool:
        return channel_id in self.channels

    def has_resource(self, resource_type: str, resource_key: str) -> bool:
        return any(
            r["resource_type"] == resource_type and r["resource_key"] == resource_key
            for r in self.resources
        )

    def resource_keys(self, resource_type: str) -> tuple[str, ...]:
        return tuple(
            r["resource_key"] for r in self.resources if r["resource_type"] == resource_type
        )


class SyntheticRegistry:
    """In-memory synthetic server-owned state. Disposable and non-authoritative."""

    def __init__(self, payload: dict[str, Any], directions: dict[str, str]):
        self._raw = payload
        self.expected_protocol_version: str = payload["expected_protocol_version"]
        self.topic_prefix: str = payload["topic_prefix"]
        self.trusted_prefix: str = payload["trusted_prefix"]
        self.directions = dict(directions)
        self._nodes: dict[str, NodeState] = {}
        self._by_principal: dict[str, str] = {}
        self.principals_without_node: tuple[str, ...] = tuple(
            payload.get("principals_without_node", ())
        )
        for entry in payload["nodes"]:
            node = NodeState(
                node_id=entry["node_id"],
                tenant_id=entry["tenant_id"],
                role=entry["role"],
                principal=entry["principal"],
                credential_version=entry["credential_version"],
                lifecycle=entry["lifecycle"],
                deployment_mode=entry["deployment"]["mode"],
                deployment_environment=entry["deployment"]["environment"],
                binding_revision=entry["binding"]["binding_revision"],
                binding_status=entry["binding"]["status"],
                streams=tuple(entry["binding"]["streams"]),
                channels=tuple(entry["binding"]["channels"]),
                resources=tuple(entry["binding"]["resources"]),
                boot_id=entry["boot"]["boot_id"],
                boot_state=entry["boot"]["state"],
                session_id=entry["session"]["session_id"],
                session_state=entry["session"]["state"],
                acl_extra_write_streams=tuple(entry.get("acl_extra_write_streams", ())),
            )
            self._nodes[node.node_id] = node
            self._by_principal[node.principal] = node.node_id

    # ---- read side -------------------------------------------------------
    def node(self, node_id: str) -> NodeState | None:
        return self._nodes.get(node_id)

    def node_for_principal(self, principal: str | None) -> NodeState | None:
        if principal is None:
            return None
        node_id = self._by_principal.get(principal)
        return None if node_id is None else self._nodes.get(node_id)

    def all_nodes(self) -> tuple[NodeState, ...]:
        return tuple(self._nodes.values())

    def direction_of(self, kind: str) -> str | None:
        return self.directions.get(kind)

    def up_streams(self, node: NodeState) -> tuple[str, ...]:
        return tuple(s for s in node.streams if self.directions.get(s) == "up")

    def down_streams(self, node: NodeState) -> tuple[str, ...]:
        return tuple(s for s in node.streams if self.directions.get(s) == "down")

    def topic_for(self, node: NodeState, stream: str) -> str:
        return f"{self.topic_prefix}/{node.tenant_id}/{node.node_id}/{stream}"

    def parse_topic(self, topic: str) -> tuple[str, str, str] | None:
        parts = topic.split("/")
        if len(parts) != 5:
            return None
        prefix = "/".join(parts[:2])
        if prefix != self.topic_prefix:
            return None
        return parts[2], parts[3], parts[4]

    # ---- lifecycle mutators (synthetic, non-authoritative) ---------------
    def rotate_session(self, node_id: str, new_session_id: str) -> NodeState:
        node = self._nodes[node_id]
        updated = replace(
            node,
            session_id=new_session_id,
            session_state="active",
            superseded_sessions=node.superseded_sessions + (node.session_id,),
        )
        self._nodes[node_id] = updated
        return updated

    def start_new_boot(self, node_id: str, new_boot_id: str, new_session_id: str) -> NodeState:
        node = self._nodes[node_id]
        updated = replace(
            node,
            boot_id=new_boot_id,
            boot_state="active",
            session_id=new_session_id,
            session_state="active",
            superseded_boots=node.superseded_boots + (node.boot_id,),
            superseded_sessions=node.superseded_sessions + (node.session_id,),
        )
        self._nodes[node_id] = updated
        return updated

    def set_binding_revision(self, node_id: str, revision: int) -> NodeState:
        node = self._nodes[node_id]
        updated = replace(node, binding_revision=revision)
        self._nodes[node_id] = updated
        return updated

    def revoke_principal(self, principal: str) -> NodeState | None:
        node_id = self._by_principal.get(principal)
        if node_id is None:
            return None
        node = self._nodes[node_id]
        updated = replace(node, lifecycle="revoked", session_state="invalidated")
        self._nodes[node_id] = updated
        return updated


def load_registry(directions: dict[str, str], path: Path | None = None) -> SyntheticRegistry:
    payload = json.loads((path or FIXTURE_PATH).read_text(encoding="utf-8"))
    if payload.get("a7_synthetic") is not True:
        raise ValueError("refusing to load a registry that is not marked synthetic")
    return SyntheticRegistry(payload, directions)
