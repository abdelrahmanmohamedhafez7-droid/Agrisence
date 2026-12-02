"""Narrow development ACL check for an envelope-mode candidate.

This is not a complete broker configuration preflight. It does not validate
listeners, authentication, plugins, config includes, path races, or the ACL
actually read by a broker. Do not use this result as authorization evidence.
"""
from __future__ import annotations

import hashlib

from a7h.infra import build_acl_text


class UnsafeACL(ValueError):
    pass


def validate_synthetic_acl(text: str, registry, *, boundary_principal: str, observer_principal: str) -> str:
    """Reject all ACL deviations from the finite synthetic baseline.

    Exact comparison rejects extra lines, anonymous grants, patterns and
    includes. The independent prefix check also rejects any write grant
    outside the literal source namespace, even if a generator regresses.
    """
    expected = build_acl_text(registry, boundary_principal=boundary_principal,
                              observer_principal=observer_principal)
    if text != expected:
        raise UnsafeACL("ACL differs from finite synthetic baseline")
    active_user = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) == 2 and parts[0] == "user":
            active_user = parts[1]
            continue
        if len(parts) != 3 or parts[0] != "topic" or parts[1] not in {"read", "write", "readwrite"}:
            raise UnsafeACL("unsupported ACL syntax")
        if active_user is None:
            raise UnsafeACL("anonymous ACL entry")
        if parts[1] in {"write", "readwrite"} and not parts[2].startswith("a7/v1/"):
            raise UnsafeACL("write rule is not anchored to the source namespace")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
