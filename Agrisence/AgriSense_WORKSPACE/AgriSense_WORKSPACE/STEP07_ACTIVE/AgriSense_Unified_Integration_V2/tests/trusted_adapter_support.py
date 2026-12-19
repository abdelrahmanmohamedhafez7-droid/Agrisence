"""G06-S02-R1 CP03: an allocation-local trusted internal adapter credential.

The accepted boundary (`services/g01/route_policy._trusted_internal_ok` and
`api.app._trusted_adapter`) is a **deployment-configured shared secret** presented in
`x-agrisence-trusted-adapter-token`. It is not a human session and it is not a farm/plot
scope: scope is a partition key, the token is the internal-adapter proof.

Nothing here ever reads, prints or commits a production credential. Each call generates a
fresh, high-entropy value for this process and installs it through `monkeypatch`, so the
value disappears with the test. Tests that need to prove a refusal pass a *different*
value (or no header at all) and never the provisioned one.
"""
from __future__ import annotations

import secrets

HEADER = "x-agrisence-trusted-adapter-token"
ENVIRONMENT = "AGRISENCE_TRUSTED_ADAPTER_TOKEN"


def new_token() -> str:
    """A fresh allocation-local credential. Never logged, never asserted on in messages."""
    return secrets.token_urlsafe(32)


def adapter_headers(monkeypatch, *, token: str | None = None) -> dict[str, str]:
    """Configure this process as the trusted adapter and return the header a caller must send."""
    value = token or new_token()
    monkeypatch.setenv(ENVIRONMENT, value)
    return {HEADER: value}


def redacted(value: str | None) -> str:
    """The only form of a credential that may appear in a failure message."""
    return "<unset>" if not value else f"<set:{len(value)} chars>"
