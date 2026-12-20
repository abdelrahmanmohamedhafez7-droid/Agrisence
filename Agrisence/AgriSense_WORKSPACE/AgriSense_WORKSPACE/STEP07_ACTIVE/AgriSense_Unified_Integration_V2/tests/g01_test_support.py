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

import contextlib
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
    previous_bootstrap = os.environ.get("AGRISENCE_G01_BOOTSTRAP_TOKEN")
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
        # authority object is already bound to its own path. Every variable this
        # helper touched is restored, including the bootstrap token (Central
        # reproduced the S05 defect: the token was left set).
        _restore_variable("AGRISENCE_G01_DB", previous)
        _restore_variable("AGRISENCE_G01_BOOTSTRAP_TOKEN", previous_bootstrap)
    _state.update(root=root, db_path=db_path, token=token, authority=authority,
                  previous=previous, previous_bootstrap=previous_bootstrap)
    return _state


def _restore_variable(name: str, previous) -> None:
    if previous is None:
        os.environ.pop(name, None)
    else:
        os.environ[name] = previous


def bootstrap_token_restored() -> bool:
    """True when the allocation left no bootstrap token in the environment."""
    return "AGRISENCE_G01_BOOTSTRAP_TOKEN" not in os.environ or \
        os.environ.get("AGRISENCE_G01_BOOTSTRAP_TOKEN") == _state.get("previous_bootstrap")


@contextlib.contextmanager
def isolated_app_state():
    """Point the application's persistence at a private disposable database.

    The G01 authority allocation only covered the identity database; the
    application store (pump/vent/irrigation records) still resolved to the
    configured path. Resource-qualification suites need real nonempty records, so
    they must not write into a configured or owner-owned database. Originals are
    restored on exit.
    """
    import api.app as appmod
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation
    from services.vent_simulation import VentSimulation

    root = tempfile.mkdtemp(prefix="g01-app-state-")
    os.chmod(root, 0o700)
    db_path = os.path.join(root, "app_state.sqlite3")
    previous = (appmod.store, appmod.pump_sim, appmod.vent_sim,
                os.environ.get("AGRISENSE_DB_PATH"), appmod.observation_history)
    # `previous[4]` is the ledger object, not an environment value: the env restore below
    # takes index 3 and the object restore takes index 4, so the two never get swapped.
    store = GreenhouseStore(db_path, timezone=appmod._irrigation_tz)
    appmod.store = store
    appmod.pump_sim = PumpSimulation(store)
    appmod.vent_sim = VentSimulation(store)
    # UX-CP03-A: the accepted-reading ledger shares the allocation, so it is swapped too.
    # The read surface keeps its own handle; both are pointed at the disposable file and
    # restored afterwards, so a suite can never write into an owner's runtime database.
    from api import observations as observations_api
    from services.observations import ObservationHistory

    appmod.observation_history = ObservationHistory(db_path)
    observations_api.configure(db_path)
    os.environ["AGRISENSE_DB_PATH"] = db_path
    try:
        yield {"root": root, "db_path": db_path}
    finally:
        appmod.store, appmod.pump_sim, appmod.vent_sim = previous[:3]
        appmod.observation_history = previous[4]
        observations_api.reset()
        _restore_variable("AGRISENSE_DB_PATH", previous[3])
        import shutil
        shutil.rmtree(root, ignore_errors=True)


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
    _restore_variable("AGRISENCE_G01_DB", _state.get("previous"))
    _restore_variable("AGRISENCE_G01_BOOTSTRAP_TOKEN",
                      _state.get("previous_bootstrap"))
    api_scope.reset_authority()
