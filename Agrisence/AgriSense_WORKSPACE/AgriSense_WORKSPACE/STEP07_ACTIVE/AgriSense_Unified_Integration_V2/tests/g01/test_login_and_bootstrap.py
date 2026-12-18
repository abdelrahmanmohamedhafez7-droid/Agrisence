"""GC-S06 §5 — bounded login abuse protection, atomic bootstrap, harness honesty.

These are real controls against the production code path (``G01Authority``), not
simulated behaviour. No credential or token is written to evidence: only
booleans, counters and status codes are asserted.
"""
from __future__ import annotations

import os
import sqlite3
import tempfile
import threading

import pytest

from services.g01.identity import (
    LOGIN_FAILURE_LIMIT,
    AuthenticationFailed,
    G01Authority,
    IdentityError,
)

BOOTSTRAP = "s06-bootstrap-token-000000001"
PASSWORD = "owner-strong-password-value"


@pytest.fixture()
def fresh(monkeypatch):
    monkeypatch.setenv("AGRISENCE_G01_BOOTSTRAP_TOKEN", BOOTSTRAP)
    authority = G01Authority(os.path.join(tempfile.mkdtemp(), "authority.sqlite"))
    authority.bootstrap_owner(username="owner", password=PASSWORD,
                              authority_token=BOOTSTRAP)
    return authority


# --------------------------------------------------------------------------- #
# login abuse
# --------------------------------------------------------------------------- #
def test_repeated_failures_are_bounded_and_identical(fresh):
    messages = set()
    for _ in range(LOGIN_FAILURE_LIMIT + 2):
        with pytest.raises(AuthenticationFailed) as exc:
            fresh.authenticate("owner", "definitely-wrong-password")
        messages.add(str(exc.value))
    # no enumeration signal, no progressive detail
    assert messages == {"credentials do not verify"}


def test_a_temporary_restriction_blocks_even_the_correct_password(fresh):
    for _ in range(LOGIN_FAILURE_LIMIT):
        with pytest.raises(AuthenticationFailed):
            fresh.authenticate("owner", "definitely-wrong-password")
    with pytest.raises(AuthenticationFailed):
        fresh.authenticate("owner", PASSWORD)


def test_unknown_user_is_indistinguishable_from_a_wrong_password(fresh):
    with pytest.raises(AuthenticationFailed) as unknown:
        fresh.authenticate("no-such-user", "whatever-value-here")
    with pytest.raises(AuthenticationFailed) as wrong:
        fresh.authenticate("owner", "whatever-value-here")
    assert str(unknown.value) == str(wrong.value)


def test_the_restriction_expires_and_login_recovers(fresh):
    for _ in range(LOGIN_FAILURE_LIMIT):
        with pytest.raises(AuthenticationFailed):
            fresh.authenticate("owner", "definitely-wrong-password")
    # advance the recorded restriction instead of waiting five minutes
    with sqlite3.connect(fresh.db_path) as connection:
        connection.execute("UPDATE g01_login_attempts SET locked_until = 1")
    assert fresh.authenticate("owner", PASSWORD)


def test_the_restriction_survives_a_restart(fresh):
    for _ in range(LOGIN_FAILURE_LIMIT):
        with pytest.raises(AuthenticationFailed):
            fresh.authenticate("owner", "definitely-wrong-password")
    reopened = G01Authority(fresh.db_path)
    with pytest.raises(AuthenticationFailed):
        reopened.authenticate("owner", PASSWORD)


def test_a_successful_login_clears_the_failure_counter(fresh):
    for _ in range(LOGIN_FAILURE_LIMIT - 1):
        with pytest.raises(AuthenticationFailed):
            fresh.authenticate("owner", "definitely-wrong-password")
    assert fresh.authenticate("owner", PASSWORD)
    with sqlite3.connect(fresh.db_path) as connection:
        counted = connection.execute(
            "SELECT COUNT(*) FROM g01_login_attempts").fetchone()[0]
    assert counted == 0


def test_concurrent_attempts_cannot_bypass_the_limit(fresh):
    attempts = LOGIN_FAILURE_LIMIT + 6
    outcomes = []
    lock = threading.Lock()

    def attempt():
        try:
            fresh.authenticate("owner", "definitely-wrong-password")
            result = "allowed"
        except AuthenticationFailed:
            result = "refused"
        with lock:
            outcomes.append(result)

    threads = [threading.Thread(target=attempt) for _ in range(attempts)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert outcomes.count("allowed") == 0
    with sqlite3.connect(fresh.db_path) as connection:
        row = connection.execute(
            "SELECT failures, locked_until FROM g01_login_attempts WHERE username='owner'"
        ).fetchone()
    assert row is not None and row[0] >= LOGIN_FAILURE_LIMIT and row[1] is not None
    # and the correct password is still refused while the restriction is active
    with pytest.raises(AuthenticationFailed):
        fresh.authenticate("owner", PASSWORD)


# --------------------------------------------------------------------------- #
# durable atomic single-use bootstrap
# --------------------------------------------------------------------------- #
def test_bootstrap_is_single_use(monkeypatch):
    monkeypatch.setenv("AGRISENCE_G01_BOOTSTRAP_TOKEN", BOOTSTRAP)
    authority = G01Authority(os.path.join(tempfile.mkdtemp(), "authority.sqlite"))
    authority.bootstrap_owner(username="owner", password=PASSWORD,
                              authority_token=BOOTSTRAP)
    with pytest.raises(IdentityError):
        authority.bootstrap_owner(username="second", password=PASSWORD,
                                  authority_token=BOOTSTRAP)


def test_concurrent_bootstrap_produces_exactly_one_owner(monkeypatch):
    monkeypatch.setenv("AGRISENCE_G01_BOOTSTRAP_TOKEN", BOOTSTRAP)
    path = os.path.join(tempfile.mkdtemp(), "authority.sqlite")
    results = []
    lock = threading.Lock()

    def bootstrap():
        authority = G01Authority(path)
        try:
            authority.bootstrap_owner(username="owner", password=PASSWORD,
                                      authority_token=BOOTSTRAP)
            outcome = "created"
        except IdentityError:
            outcome = "refused"
        with lock:
            results.append(outcome)

    threads = [threading.Thread(target=bootstrap) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert results.count("created") == 1
    with sqlite3.connect(path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM g01_users").fetchone()[0] == 1


def test_bootstrap_requires_the_configured_token(monkeypatch):
    monkeypatch.setenv("AGRISENCE_G01_BOOTSTRAP_TOKEN", BOOTSTRAP)
    authority = G01Authority(os.path.join(tempfile.mkdtemp(), "authority.sqlite"))
    with pytest.raises(IdentityError):
        authority.bootstrap_owner(username="owner", password=PASSWORD,
                                  authority_token="not-the-token")
    assert authority.membership_rows() == []


def test_unconfigured_authority_never_activates_a_default_principal(monkeypatch):
    monkeypatch.delenv("AGRISENCE_G01_BOOTSTRAP_TOKEN", raising=False)
    authority = G01Authority(os.path.join(tempfile.mkdtemp(), "authority.sqlite"))
    with pytest.raises(IdentityError):
        authority.bootstrap_owner(username="owner", password=PASSWORD,
                                  authority_token="anything")
    assert authority.membership_rows() == []


# --------------------------------------------------------------------------- #
# harness honesty (Central reproduced this defect)
# --------------------------------------------------------------------------- #
def test_harness_restores_every_variable_it_touches():
    """The allocation must leave no bootstrap token (and no bound DB) behind."""
    import tests.g01_test_support as support
    state = support._allocate()
    assert "AGRISENCE_G01_BOOTSTRAP_TOKEN" not in os.environ or \
        os.environ["AGRISENCE_G01_BOOTSTRAP_TOKEN"] == state["previous_bootstrap"]
    assert support.bootstrap_token_restored() is True
    support._bind()                      # a client construction binds the DB
    support.restore_environment()        # and this is the documented undo
    assert os.environ.get("AGRISENCE_G01_BOOTSTRAP_TOKEN") == state["previous_bootstrap"]
    assert os.environ.get("AGRISENCE_G01_DB") == state["previous"]
    # idempotent: a second restore changes nothing
    support.restore_environment()
    assert os.environ.get("AGRISENCE_G01_DB") == state["previous"]


def test_harness_allocation_is_private_and_disposable():
    from tests.g01_test_support import _allocate
    state = _allocate()
    assert os.path.isdir(state["root"])
    assert oct(os.stat(state["root"]).st_mode)[-3:] == "700"
    assert state["db_path"].startswith(state["root"])
    assert state["db_path"] != os.environ.get("AGRISENCE_G01_DB")
