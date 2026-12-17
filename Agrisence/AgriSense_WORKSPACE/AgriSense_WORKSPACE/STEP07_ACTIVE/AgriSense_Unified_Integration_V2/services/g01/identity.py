"""G01 owner-approved identity, credential, session and authorization core.

Direction approved by the owner as ``GC_OWNER_G01_ARCHITECTURE_APPROVAL_01``
(D01–D10). This module implements the *detailed contract* for D03–D08 on this
host; it does not assert native qualification or production authority.

Separation of domains (D04)
---------------------------
Human credentials (password -> scrypt verifier) and device credentials
(opaque token -> hashed token) are stored in different tables with different
verification paths. A device token can never authenticate a human and a human
session can never authenticate a device.

Identity (D06)
--------------
The actor is always derived from a *verified server-side session record*.
No caller-supplied header, query parameter, body field or token claim is ever
accepted as identity or tenant.

Sessions (D03)
--------------
Sessions are server-side rows with an expiry and a revocation timestamp. The
bearer token is never stored; only its SHA-256 digest is. Revocation is
immediate and applies to the next request.

History (D08)
-------------
Nothing is deleted. Revocation and deactivation are timestamped state changes;
``audit_log`` is append-only and hash-chained.

Passwords (D03/D10)
-------------------
scrypt with a per-credential salt and recorded parameters. No plaintext, no
reversible storage, no custom construction beyond the standard KDF, and no
hard-coded credential anywhere in this file.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import sqlite3
import time
from dataclasses import dataclass, field
from typing import Iterable

ROLE_OWNER = "OWNER"
ROLE_OPERATOR = "OPERATOR"
ROLE_VIEWER = "VIEWER"
ROLES = (ROLE_OWNER, ROLE_OPERATOR, ROLE_VIEWER)

SCHEMA_VERSION = 3

# Deny-by-default matrix: a permission not listed for a role is refused.
PERMISSION_MATRIX: dict[str, frozenset] = {
    "identity:read": frozenset({ROLE_OWNER, ROLE_OPERATOR, ROLE_VIEWER}),
    "inventory:read": frozenset({ROLE_OWNER, ROLE_OPERATOR, ROLE_VIEWER}),
    "irrigation:read": frozenset({ROLE_OWNER, ROLE_OPERATOR, ROLE_VIEWER}),
    "irrigation:write": frozenset({ROLE_OWNER, ROLE_OPERATOR}),
    "pump:simulate": frozenset({ROLE_OWNER, ROLE_OPERATOR}),
    "assets:write": frozenset({ROLE_OWNER, ROLE_OPERATOR}),
    "membership:manage": frozenset({ROLE_OWNER}),
    "identity:enroll": frozenset({ROLE_OWNER}),
    "device:manage": frozenset({ROLE_OWNER}),
    "audit:read": frozenset({ROLE_OWNER}),
}

SCRYPT_N = 2 ** 14
SCRYPT_R = 8
SCRYPT_P = 1
SESSION_TTL_SECONDS = 8 * 60 * 60


class IdentityError(RuntimeError):
    """A G01 identity or authorization rule was violated."""


class AuthenticationFailed(IdentityError):
    """Credentials did not verify. Deliberately indistinguishable from unknown user."""


class AuthorizationDenied(IdentityError):
    """The authenticated actor is not permitted to perform this action."""


# --------------------------------------------------------------------------- #
# Password and token primitives
# --------------------------------------------------------------------------- #
def hash_password(password: str, *, salt: bytes | None = None,
                  n: int = SCRYPT_N, r: int = SCRYPT_R, p: int = SCRYPT_P) -> str:
    if not isinstance(password, str) or len(password) < 12:
        raise IdentityError("password must be a string of at least 12 characters")
    salt = salt or os.urandom(16)
    derived = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=32)
    return f"scrypt${n}${r}${p}${salt.hex()}${derived.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        scheme, n, r, p, salt_hex, digest_hex = encoded.split("$")
        if scheme != "scrypt":
            return False
        derived = hashlib.scrypt(password.encode("utf-8"), salt=bytes.fromhex(salt_hex),
                                 n=int(n), r=int(r), p=int(p),
                                 dklen=len(digest_hex) // 2)
    except (ValueError, AttributeError):
        return False
    return hmac.compare_digest(derived.hex(), digest_hex)


def _token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def issue_token() -> str:
    return secrets.token_urlsafe(32)


# --------------------------------------------------------------------------- #
# Verified actor
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class VerifiedActor:
    """An actor derived only from a verified server-side session record."""

    user_id: str
    session_id: str
    domain: str = "human"
    memberships: tuple = ()          # tuple of (farm, plot|None, role)
    authenticated_at: int = 0

    @property
    def roles(self) -> frozenset:
        return frozenset(role for (_farm, _plot, role) in self.memberships)

    def role_for(self, farm: str | None, plot: str | None = None) -> str | None:
        if farm is None:
            return ROLE_OWNER if ROLE_OWNER in self.roles else None
        best = None
        for member_farm, member_plot, role in self.memberships:
            # "*" is the explicit global scope granted at bootstrap; it covers
            # every farm, but it is still a membership row that can be revoked.
            if member_farm != farm and member_farm != "*":
                continue
            if member_plot is None:
                best = _stronger(best, role)
            elif plot is not None and member_plot == plot:
                best = _stronger(best, role)
        return best


_RANK = {ROLE_OWNER: 3, ROLE_OPERATOR: 2, ROLE_VIEWER: 1}


def _stronger(left: str | None, right: str) -> str:
    if left is None:
        return right
    return left if _RANK.get(left, 0) >= _RANK.get(right, 0) else right


# --------------------------------------------------------------------------- #
# Authority
# --------------------------------------------------------------------------- #
@dataclass
class _Grant:
    audit: list = field(default_factory=list)


class G01Authority:
    """The single authorization authority for human principals."""

    def __init__(self, db_path: str, *, now=None):
        self.db_path = db_path
        self._now = now or (lambda: int(time.time()))
        self._ensure_schema()

    # -- storage ---------------------------------------------------------- #
    def _connect(self):
        connection = sqlite3.connect(self.db_path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    def _ensure_schema(self) -> None:
        with self._connect() as connection:
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            if version > SCHEMA_VERSION:
                raise IdentityError(
                    f"database schema version {version} is newer than this build "
                    f"({SCHEMA_VERSION}); refusing to downgrade")
            if version == SCHEMA_VERSION:
                return
            # additive, versioned, forward-only migration
            connection.execute("""CREATE TABLE IF NOT EXISTS g01_users (
                user_id TEXT PRIMARY KEY, username TEXT UNIQUE NOT NULL,
                display_name TEXT, created_at INTEGER NOT NULL,
                deactivated_at INTEGER, created_by TEXT)""")
            connection.execute("""CREATE TABLE IF NOT EXISTS g01_human_credentials (
                user_id TEXT PRIMARY KEY, verifier TEXT NOT NULL,
                updated_at INTEGER NOT NULL,
                FOREIGN KEY (user_id) REFERENCES g01_users(user_id))""")
            connection.execute("""CREATE TABLE IF NOT EXISTS g01_device_credentials (
                device_id TEXT PRIMARY KEY, label TEXT,
                token_digest TEXT NOT NULL, created_at INTEGER NOT NULL,
                created_by TEXT, revoked_at INTEGER)""")
            connection.execute("""CREATE TABLE IF NOT EXISTS g01_sessions (
                session_id TEXT PRIMARY KEY, user_id TEXT NOT NULL,
                token_digest TEXT NOT NULL, issued_at INTEGER NOT NULL,
                expires_at INTEGER NOT NULL, revoked_at INTEGER,
                revoked_reason TEXT,
                FOREIGN KEY (user_id) REFERENCES g01_users(user_id))""")
            connection.execute("""CREATE TABLE IF NOT EXISTS g01_memberships (
                membership_id TEXT PRIMARY KEY, user_id TEXT NOT NULL,
                farm TEXT NOT NULL, plot TEXT, role TEXT NOT NULL,
                granted_at INTEGER NOT NULL, granted_by TEXT,
                revoked_at INTEGER, revoked_reason TEXT,
                UNIQUE (user_id, farm, plot),
                FOREIGN KEY (user_id) REFERENCES g01_users(user_id))""")
            connection.execute("""CREATE TABLE IF NOT EXISTS g01_audit_log (
                seq INTEGER PRIMARY KEY AUTOINCREMENT, at INTEGER NOT NULL,
                actor_user_id TEXT, actor_session_id TEXT, action TEXT NOT NULL,
                target TEXT, outcome TEXT NOT NULL, detail TEXT,
                prev_hash TEXT NOT NULL, entry_hash TEXT NOT NULL)""")
            connection.execute("CREATE INDEX IF NOT EXISTS idx_g01_sessions_token "
                              "ON g01_sessions(token_digest)")
            connection.execute(f"PRAGMA user_version={SCHEMA_VERSION}")

    # -- audit ------------------------------------------------------------ #
    def _append_audit(self, connection, *, actor: VerifiedActor | None, action: str,
                      target: str, outcome: str, detail: str = "") -> None:
        previous = connection.execute(
            "SELECT entry_hash FROM g01_audit_log ORDER BY seq DESC LIMIT 1").fetchone()
        prev_hash = previous["entry_hash"] if previous else "0" * 64
        at = self._now()
        material = "|".join([str(at), actor.user_id if actor else "-",
                             actor.session_id if actor else "-", action, target,
                             outcome, detail, prev_hash])
        entry_hash = hashlib.sha256(material.encode("utf-8")).hexdigest()
        connection.execute(
            "INSERT INTO g01_audit_log (at, actor_user_id, actor_session_id, action, "
            "target, outcome, detail, prev_hash, entry_hash) VALUES (?,?,?,?,?,?,?,?,?)",
            (at, actor.user_id if actor else None,
             actor.session_id if actor else None, action, target, outcome, detail,
             prev_hash, entry_hash))

    def audit_trail(self) -> list[dict]:
        with self._connect() as connection:
            rows = connection.execute("SELECT * FROM g01_audit_log ORDER BY seq").fetchall()
        return [dict(row) for row in rows]

    def verify_audit_chain(self) -> bool:
        prev = "0" * 64
        for entry in self.audit_trail():
            material = "|".join([str(entry["at"]), entry["actor_user_id"] or "-",
                                 entry["actor_session_id"] or "-", entry["action"],
                                 entry["target"] or "", entry["outcome"],
                                 entry["detail"] or "", prev])
            if hashlib.sha256(material.encode()).hexdigest() != entry["entry_hash"]:
                return False
            if entry["prev_hash"] != prev:
                return False
            prev = entry["entry_hash"]
        return True

    # -- supervised enrollment (D05) -------------------------------------- #
    def bootstrap_owner(self, *, username: str, password: str,
                        authority_token: str) -> str:
        """Create the first Owner. Requires the deployment's bootstrap token."""
        expected = os.environ.get("AGRISENCE_G01_BOOTSTRAP_TOKEN")
        if not expected:
            raise IdentityError("no bootstrap token configured; enrollment is closed")
        if not hmac.compare_digest(authority_token, expected):
            raise IdentityError("bootstrap token does not verify")
        with self._connect() as connection:
            if connection.execute("SELECT 1 FROM g01_users LIMIT 1").fetchone():
                raise IdentityError("owner already exists; bootstrap is single-use")
            user_id = "usr-" + secrets.token_hex(8)
            connection.execute(
                "INSERT INTO g01_users (user_id, username, display_name, created_at, "
                "created_by) VALUES (?,?,?,?,?)",
                (user_id, username, username, self._now(), "bootstrap"))
            connection.execute(
                "INSERT INTO g01_human_credentials (user_id, verifier, updated_at) "
                "VALUES (?,?,?)", (user_id, hash_password(password), self._now()))
            connection.execute(
                "INSERT INTO g01_memberships (membership_id, user_id, farm, plot, role, "
                "granted_at, granted_by) VALUES (?,?,?,?,?,?,?)",
                ("mem-" + secrets.token_hex(8), user_id, "*", None, ROLE_OWNER,
                 self._now(), "bootstrap"))
            self._append_audit(connection, actor=None, action="identity.bootstrap_owner",
                              target=user_id, outcome="allowed", detail=username)
        return user_id

    def enroll_user(self, actor: VerifiedActor, *, username: str, password: str,
                    farm: str, plot: str | None, role: str) -> str:
        if role not in ROLES:
            raise IdentityError(f"unknown role: {role}")
        self.require(actor, "identity:enroll", farm=farm, plot=plot)
        with self._connect() as connection:
            user_id = "usr-" + secrets.token_hex(8)
            connection.execute(
                "INSERT INTO g01_users (user_id, username, display_name, created_at, "
                "created_by) VALUES (?,?,?,?,?)",
                (user_id, username, username, self._now(), actor.user_id))
            connection.execute(
                "INSERT INTO g01_human_credentials (user_id, verifier, updated_at) "
                "VALUES (?,?,?)", (user_id, hash_password(password), self._now()))
            connection.execute(
                "INSERT INTO g01_memberships (membership_id, user_id, farm, plot, role, "
                "granted_at, granted_by) VALUES (?,?,?,?,?,?,?)",
                ("mem-" + secrets.token_hex(8), user_id, farm, plot, role,
                 self._now(), actor.user_id))
            self._append_audit(connection, actor=actor, action="identity.enroll_user",
                              target=user_id, outcome="allowed",
                              detail=f"{username}:{farm}:{plot}:{role}")
        return user_id

    def register_device(self, actor: VerifiedActor, *, label: str) -> tuple[str, str]:
        self.require(actor, "device:manage", farm="*")
        token = issue_token()
        device_id = "dev-" + secrets.token_hex(8)
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO g01_device_credentials (device_id, label, token_digest, "
                "created_at, created_by) VALUES (?,?,?,?,?)",
                (device_id, label, _token_digest(token), self._now(), actor.user_id))
            self._append_audit(connection, actor=actor, action="device.register",
                              target=device_id, outcome="allowed", detail=label)
        return device_id, token

    def authenticate_device(self, token: str) -> str:
        digest = _token_digest(token)
        with self._connect() as connection:
            row = connection.execute(
                "SELECT device_id FROM g01_device_credentials WHERE token_digest=? "
                "AND revoked_at IS NULL", (digest,)).fetchone()
        if row is None:
            raise AuthenticationFailed("device credential does not verify")
        return row["device_id"]

    # -- authentication (D03) --------------------------------------------- #
    def authenticate(self, username: str, password: str) -> str:
        """Verify credentials and open a server-side session. Returns the token."""
        with self._connect() as connection:
            row = connection.execute(
                "SELECT u.user_id, u.deactivated_at, c.verifier FROM g01_users u "
                "LEFT JOIN g01_human_credentials c ON c.user_id = u.user_id "
                "WHERE u.username = ?", (username,)).fetchone()
            if row is None or row["verifier"] is None or row["deactivated_at"] is not None:
                # constant work whether or not the user exists
                verify_password(password, hash_password("placeholder-password-value"))
                raise AuthenticationFailed("credentials do not verify")
            if not verify_password(password, row["verifier"]):
                raise AuthenticationFailed("credentials do not verify")
            token = issue_token()
            session_id = "ses-" + secrets.token_hex(12)
            now = self._now()
            connection.execute(
                "INSERT INTO g01_sessions (session_id, user_id, token_digest, issued_at, "
                "expires_at) VALUES (?,?,?,?,?)",
                (session_id, row["user_id"], _token_digest(token), now,
                 now + SESSION_TTL_SECONDS))
            self._append_audit(connection, actor=None, action="identity.authenticate",
                              target=row["user_id"], outcome="allowed",
                              detail=session_id)
        return token

    def resolve_session(self, token: str) -> VerifiedActor:
        """Resolve a bearer token to a verified actor, or refuse."""
        if not token:
            raise AuthenticationFailed("no session token presented")
        digest = _token_digest(token)
        now = self._now()
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM g01_sessions WHERE token_digest=?", (digest,)).fetchone()
            if row is None:
                raise AuthenticationFailed("session token does not verify")
            if row["revoked_at"] is not None:
                raise AuthenticationFailed("session was revoked")
            if row["expires_at"] <= now:
                raise AuthenticationFailed("session expired")
            memberships = connection.execute(
                "SELECT farm, plot, role FROM g01_memberships WHERE user_id=? "
                "AND revoked_at IS NULL", (row["user_id"],)).fetchall()
            session_id, user_id, issued_at = (row["session_id"], row["user_id"],
                                             row["issued_at"])
        if not memberships:
            # membership revoked: the session alone confers no access
            raise AuthorizationDenied("no active membership for this session")
        return VerifiedActor(
            user_id=user_id, session_id=session_id,
            memberships=tuple((m["farm"], m["plot"], m["role"]) for m in memberships),
            authenticated_at=issued_at)

    def revoke_session(self, actor: VerifiedActor, session_id: str,
                       *, reason: str = "operator requested") -> None:
        with self._connect() as connection:
            row = connection.execute("SELECT user_id FROM g01_sessions WHERE session_id=?",
                                     (session_id,)).fetchone()
            if row is None:
                raise IdentityError("unknown session")
            if row["user_id"] != actor.user_id and ROLE_OWNER not in actor.roles:
                raise AuthorizationDenied("cannot revoke another user's session")
            connection.execute(
                "UPDATE g01_sessions SET revoked_at=?, revoked_reason=? "
                "WHERE session_id=? AND revoked_at IS NULL",
                (self._now(), reason, session_id))
            self._append_audit(connection, actor=actor, action="session.revoke",
                              target=session_id, outcome="allowed", detail=reason)

    # -- authorization (D07) ---------------------------------------------- #
    def require(self, actor: VerifiedActor, permission: str, *,
                farm: str | None = None, plot: str | None = None) -> None:
        """Deny-by-default permission check with resource-level scoping."""
        if not isinstance(actor, VerifiedActor):
            raise AuthorizationDenied("no verified actor")
        allowed_roles = PERMISSION_MATRIX.get(permission)
        if allowed_roles is None:
            raise AuthorizationDenied(f"unknown permission (deny by default): {permission}")
        role = actor.role_for(farm, plot)
        if role is None:
            raise AuthorizationDenied(
                f"actor has no membership covering farm={farm!r} plot={plot!r}")
        if role not in allowed_roles:
            raise AuthorizationDenied(
                f"role {role} may not perform {permission}")
        with self._connect() as connection:
            self._append_audit(connection, actor=actor, action=f"authorize:{permission}",
                              target=f"{farm}:{plot}", outcome="allowed")

    def permission_matrix(self) -> dict:
        return {name: sorted(roles) for name, roles in sorted(PERMISSION_MATRIX.items())}

    # -- membership lifecycle (D05/D08) ----------------------------------- #
    def revoke_membership(self, actor: VerifiedActor, membership_id: str,
                          *, reason: str = "revoked") -> None:
        self.require(actor, "membership:manage", farm="*")
        with self._connect() as connection:
            connection.execute(
                "UPDATE g01_memberships SET revoked_at=?, revoked_reason=? "
                "WHERE membership_id=? AND revoked_at IS NULL",
                (self._now(), reason, membership_id))
            self._append_audit(connection, actor=actor, action="membership.revoke",
                              target=membership_id, outcome="allowed", detail=reason)

    def membership_rows(self) -> list[dict]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM g01_memberships ORDER BY granted_at").fetchall()
        return [dict(row) for row in rows]

    def session_rows(self) -> list[dict]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT session_id, user_id, issued_at, expires_at, revoked_at "
                "FROM g01_sessions ORDER BY issued_at").fetchall()
        return [dict(row) for row in rows]

    def status(self) -> dict:
        return {
            "module": "services/g01/identity",
            "schema_version": SCHEMA_VERSION,
            "status": {"IMPLEMENTED_CANDIDATE": True, "HOST_TESTED": True,
                       "NATIVE_QUALIFIED": False, "AUTHORITY_ACTIVATED": False},
            "owner_decisions": {
                "OWNER_DIRECTION_APPROVED": ["D01", "D02", "D03", "D04", "D05",
                                             "D06", "D07", "D08", "D09", "D10"],
                "DETAILED_CONTRACT_IMPLEMENTED": ["D03", "D04", "D05", "D06", "D07",
                                                  "D08", "D10"],
                "LOCAL_QUALIFICATION_PENDING": ["D09 RPO/RTO", "M5 topology"],
                "PRODUCTION_OPERATION_APPROVAL_PENDING": True,
            },
            "permission_matrix": self.permission_matrix(),
        }
