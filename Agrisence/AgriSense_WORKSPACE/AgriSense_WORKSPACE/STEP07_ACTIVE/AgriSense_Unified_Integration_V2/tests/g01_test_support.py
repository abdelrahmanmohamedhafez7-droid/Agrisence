"""Explicit test-only authentication support for affected historical suites.

GC-S05 §5 replaces the earlier global ``TestClient`` patch, which silently
injected an Owner session into every client and could consume an already
configured database path.

Properties of this helper:

* it allocates its **own private disposable** authority database under a private
  0700 temporary directory and never reads or writes ``AGRISENCE_G01_DB`` from
  the ambient environment;
* authentication is a **real login** against that authority, not a fabricated
  principal;
* nothing is injected globally: a suite opts in by calling
  :func:`authenticated_client`, and anonymous-access controls can call
  :func:`anonymous_client` for the same application;
* the environment is restored by :func:`restore_environment`.
"""
from __future__ import annotations

import os
import tempfile

_USERNAME = "suite-qualification-owner"
_PASSWORD = "suite-qualification-owner-password"
_BOOTSTRAP = "suite-bootstrap-token-000000000"
_state: dict = {}


def _allocate() -> dict:
    if _state:
        return _state
    root = tempfile.mkdtemp(prefix="g01-suite-")
    os.chmod(root, 0o700)
    db_path = os.path.join(root, "authority.sqlite")
    previous = os.environ.get("AGRISENCE_G01_DB")
    os.environ["AGRISENCE_G01_DB"] = db_path
    os.environ["AGRISENCE_G01_BOOTSTRAP_TOKEN"] = _BOOTSTRAP
    try:
        from services.g01 import api_scope
        api_scope.reset_authority()
        authority = api_scope.authority()
        if not authority.membership_rows():
            authority.bootstrap_owner(username=_USERNAME, password=_PASSWORD,
                                      authority_token=_BOOTSTRAP)
        token = authority.authenticate(_USERNAME, _PASSWORD)
    finally:
        # the ambient environment is not left pointing at this allocation; the
        # authority object is already bound to its own path
        if previous is None:
            os.environ.pop("AGRISENCE_G01_DB", None)
        else:
            os.environ["AGRISENCE_G01_DB"] = previous
    _state.update(root=root, db_path=db_path, token=token, authority=authority,
                  previous=previous)
    return _state


def token() -> str:
    return _allocate()["token"]


def authority():
    return _allocate()["authority"]


def auth_headers() -> dict:
    return {"Authorization": f"Bearer {token()}"}


def _bind() -> dict:
    """Bind the process authority to this explicit private test allocation.

    Called for every client so the suites are independent of collection order
    and can never resolve to an ambient or owner-configured database.
    """
    state = _allocate()
    from services.g01 import api_scope
    os.environ["AGRISENCE_G01_DB"] = state["db_path"]
    api_scope.reset_authority()
    state["authority"] = api_scope.authority()
    return state


def authenticated_client(app, **kwargs):
    """A real client that presents a real session for its authorized cases."""
    from fastapi.testclient import TestClient
    _bind()
    headers = dict(kwargs.pop("headers", None) or {})
    headers.setdefault("Authorization", f"Bearer {token()}")
    return TestClient(app, headers=headers, **kwargs)


def anonymous_client(app, **kwargs):
    """The same application with no credentials, for refusal controls."""
    from fastapi.testclient import TestClient
    _bind()
    return TestClient(app, **kwargs)


def restore_environment() -> None:
    from services.g01 import api_scope
    if not _state:
        return
    previous = _state.get("previous")
    if previous is None:
        os.environ.pop("AGRISENCE_G01_DB", None)
    else:
        os.environ["AGRISENCE_G01_DB"] = previous
    api_scope.reset_authority()
