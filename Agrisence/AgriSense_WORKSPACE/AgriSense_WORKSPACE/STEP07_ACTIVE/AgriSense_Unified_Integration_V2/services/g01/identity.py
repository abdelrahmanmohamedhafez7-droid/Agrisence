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
import json
import os
import secrets
import sqlite3
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

ROLE_OWNER = "OWNER"
ROLE_OPERATOR = "OPERATOR"
ROLE_VIEWER = "VIEWER"
ROLES = (ROLE_OWNER, ROLE_OPERATOR, ROLE_VIEWER)

# 8 (UX-CP02-B): adds g01_farms and g01_plots. The migration body is entirely
# `CREATE TABLE IF NOT EXISTS`, so an existing version-7 allocation gains the two tables in
# place and keeps every row it had; a version-8 database is refused by older builds, which is
# the forward-only rule this authority already states.
SCHEMA_VERSION = 8

# --------------------------------------------------------------------------- #
# Allocation provenance (GC-S10 §3, Central defect D04)
#
# A path is not provenance and a filename prefix is not provenance. An authority
# database is authoritative only when it lives in an allocation this build created
# or adopted: a private (0700), owned, canonical directory carrying a marker that
# names the database. A restored snapshot therefore cannot become live merely by
# pointing AGRISENCE_G01_DB at its file, and an arbitrary pre-existing configured
# database is refused instead of being silently adopted.
# --------------------------------------------------------------------------- #
ALLOCATION_MARKER = ".g01-allocation.json"
ALLOCATION_SCHEMA = "g01-allocation-v1"


def _canonical_db_path(db_path) -> "os.PathLike":
    return Path(os.path.abspath(os.fspath(db_path)))


def _assert_private_owned_directory(directory: Path, *, what: str) -> os.stat_result:
    if directory.is_symlink():
        raise IdentityError(f"{what} is a symlink")
    if not directory.is_dir():
        raise IdentityError(f"{what} is not a directory: {directory}")
    if Path(os.path.abspath(directory)) != directory:
        raise IdentityError(f"{what} is not a canonical path")
    stat = directory.lstat()
    if stat.st_uid != os.geteuid():
        raise IdentityError(f"{what} is owned by a different user")
    if stat.st_mode & 0o077:
        raise IdentityError(
            f"{what} is not private (mode {oct(stat.st_mode & 0o777)}); a shared "
            f"directory is not an authority allocation")
    return stat


def provision_allocation(db_path) -> dict:
    """Create or extend a private G01 allocation and record its provenance."""
    path = _canonical_db_path(db_path)
    parent = path.parent
    if not parent.exists():
        parent.mkdir(mode=0o700, parents=True)
        os.chmod(parent, 0o700)
    _assert_private_owned_directory(parent, what="authority allocation root")
    marker = parent / ALLOCATION_MARKER
    payload = {"schema": ALLOCATION_SCHEMA,
               "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
               "members": []}
    if marker.exists():
        if marker.is_symlink():
            raise IdentityError("the allocation marker is a symlink")
        payload = json.loads(marker.read_text())
        if payload.get("schema") != ALLOCATION_SCHEMA:
            raise IdentityError("the allocation marker schema is not supported")
        payload.setdefault("members", [])
    if path.name not in payload["members"]:
        payload["members"].append(path.name)
    marker.write_text(json.dumps(payload, indent=1, sort_keys=True))
    os.chmod(marker, 0o600)
    # SQLite creates the file with the process umask (usually 0644). An authority
    # store is private state, so the allocation normalizes it.
    if path.is_file() and not path.is_symlink():
        os.chmod(path, 0o600)
    return {"root": str(parent), "marker": str(marker),
            "members": sorted(payload["members"])}


def allocation_provenance(db_path) -> dict:
    """Verify and describe the allocation a database belongs to (or refuse)."""
    path = _canonical_db_path(db_path)
    parent = path.parent
    _assert_private_owned_directory(parent, what="authority allocation root")
    if path.exists() or path.is_symlink():
        if path.is_symlink():
            raise IdentityError("the authority database is a symlink")
        if not path.is_file():
            raise IdentityError("the authority database is not a regular file")
        stat = path.lstat()
        if stat.st_uid != os.geteuid():
            raise IdentityError("the authority database is owned by a different user")
        if stat.st_mode & 0o077:
            raise IdentityError(
                "the authority database is not private (mode must be 0600)")
    marker = parent / ALLOCATION_MARKER
    if not marker.is_file():
        raise IdentityError(
            "the database is not in a provisioned G01 allocation; an existing "
            "configured database that this build did not allocate is refused")
    payload = json.loads(marker.read_text())
    if payload.get("schema") != ALLOCATION_SCHEMA:
        raise IdentityError("the allocation marker schema is not supported")
    if path.name not in (payload.get("members") or []):
        raise IdentityError(
            "the allocation marker does not name this database; it is a foreign "
            "subject inside an otherwise provisioned allocation")
    # A closed allocation (an incomplete migration recovery) must not be opened,
    # even though its provenance marker is intact.
    from services.g01.storage_adoption import recovery_blocked

    blocked = recovery_blocked(parent)
    if blocked is not None:
        raise IdentityError(
            "the allocation is closed by an incomplete migration recovery: "
            f"{blocked.get('reason')}")
    return {"root": str(parent), "marker": str(marker),
            "members": sorted(payload.get("members") or []),
            "database": path.name}


def assert_allocation_provenance(db_path) -> dict:
    """The single gate used by every authoritative-open boundary."""
    return allocation_provenance(db_path)


# Deny-by-default matrix: a permission not listed for a role is refused.
PERMISSION_MATRIX: dict[str, frozenset] = {
    "identity:read": frozenset({ROLE_OWNER, ROLE_OPERATOR, ROLE_VIEWER}),
    "inventory:read": frozenset({ROLE_OWNER, ROLE_OPERATOR, ROLE_VIEWER}),
    "irrigation:read": frozenset({ROLE_OWNER, ROLE_OPERATOR, ROLE_VIEWER}),
    "irrigation:write": frozenset({ROLE_OWNER, ROLE_OPERATOR}),
    "pump:simulate": frozenset({ROLE_OWNER, ROLE_OPERATOR}),
    "vent:simulate": frozenset({ROLE_OWNER, ROLE_OPERATOR}),
    "assets:write": frozenset({ROLE_OWNER, ROLE_OPERATOR}),
    "membership:manage": frozenset({ROLE_OWNER}),
    "identity:enroll": frozenset({ROLE_OWNER}),
    "device:manage": frozenset({ROLE_OWNER}),
    "crops:read": frozenset({ROLE_OWNER, ROLE_OPERATOR, ROLE_VIEWER}),
    "crops:write": frozenset({ROLE_OWNER, ROLE_OPERATOR}),
    "audit:read": frozenset({ROLE_OWNER}),
    # GC-G06-S01 CP02, alert-specific contract (reviewed role decision, not borrowed):
    #   alerts:read          -- any verified member of the scope may read its alerts
    #   alerts:act           -- acknowledging/resolving/muting is an operational act
    #   notifications:manage -- registering or revoking a recipient is administrative
    "alerts:read": frozenset({ROLE_OWNER, ROLE_OPERATOR, ROLE_VIEWER}),
    "alerts:act": frozenset({ROLE_OWNER, ROLE_OPERATOR}),
    "notifications:manage": frozenset({ROLE_OWNER}),
    # GC-G06-S02 CP00, workflow evaluation (reviewed role decision, not borrowed):
    #   workflow:evaluate -- evaluating a workflow for a farm/plot produces durable scope
    #   state (irrigation evaluation and its persisted state), so it is an operational act
    #   rather than a read. OWNER and OPERATOR hold it on their own scope; a VIEWER reads
    #   results through the read routes and is refused here.
    "workflow:evaluate": frozenset({ROLE_OWNER, ROLE_OPERATOR}),
}

SCRYPT_N = 2 ** 14
SCRYPT_R = 8
SCRYPT_P = 1
SESSION_TTL_SECONDS = 8 * 60 * 60

#: Bounded local login-abuse policy. Small, durable and deliberately blunt: an
#: attacker cannot buy unlimited guesses, and a legitimate user recovers from a
#: temporary restriction without an operator.
LOGIN_FAILURE_LIMIT = 5
LOGIN_FAILURE_WINDOW_SECONDS = 15 * 60
LOGIN_LOCK_SECONDS = 5 * 60
#: One message for every authentication outcome so responses never enumerate users.
LOGIN_FAILURE_MESSAGE = "credentials do not verify"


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


#: The one membership scope that is allocation-wide. It is a real membership row -- granted
#: at bootstrap, revocable like any other -- not a role or a service identity.
ALLOCATION_WIDE_SCOPE = "*"


def allocation_wide_role(memberships) -> str | None:
    """The strongest role this principal holds *at allocation scope*, or ``None``.

    GC-G02-S03-R2. ``VerifiedActor.role_for(None)`` answers "is an Owner among the roles",
    which a farm-only membership satisfies. Any allocation-wide act -- one whose effect
    reaches every node in the environment, such as the F02-C projection -- needs the
    principal to hold the permission *at allocation scope*, i.e. through the explicit ``*``
    membership. Farm-only authority is never widened into allocation-wide authority.
    """
    best = None
    for member_farm, member_plot, role in memberships or ():
        if (member_farm or "").strip() != ALLOCATION_WIDE_SCOPE:
            continue
        if (member_plot or "").strip() not in ("", ALLOCATION_WIDE_SCOPE):
            continue
        best = _stronger(best, role)
    return best


def holds_allocation_wide(memberships, permission: str) -> bool:
    """Does this principal hold ``permission`` at allocation scope?"""
    allowed_roles = PERMISSION_MATRIX.get(permission)
    if allowed_roles is None:
        return False
    role = allocation_wide_role(memberships)
    return role is not None and role in allowed_roles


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
        # The authority is not a second connection authority: every connection
        # it opens is an observed managed open of the same instrumentation that
        # the storage adapter uses, so its opens appear in the A6 population.
        from services.g01.sqlite_open_reconciliation import ManagedSqliteOpener
        self._opener = ManagedSqliteOpener(
            campaign_id=f"g01-authority:{os.path.basename(str(db_path))}")
        self._operation_seq = 0
        self._ensure_schema()

    # -- storage ---------------------------------------------------------- #
    @contextmanager
    def _connect(self):
        """Every authority connection is a managed, observed open."""
        self._operation_seq += 1
        with self._opener.managed_connection(
                self.db_path, operation_id=f"authority-{self._operation_seq:04d}") as connection:
            connection.row_factory = sqlite3.Row
            yield connection

    def opens_ledger(self):
        """The observations produced by this authority's actual connections."""
        return self._opener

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
            # GC-S08 §2: human-side ownership of an EXISTING device identity. This
            # table mints nothing; it records which farm/plot an Owner granted to a
            # node whose credential/session/binding authority already exists in F02/F03.
            connection.execute("""CREATE TABLE IF NOT EXISTS g01_device_bindings (
                binding_id TEXT PRIMARY KEY, node_id TEXT NOT NULL, farm TEXT NOT NULL,
                plot TEXT, device_id TEXT NOT NULL, credential_id TEXT NOT NULL,
                binding_revision INTEGER NOT NULL, authority_revision INTEGER NOT NULL,
                granted_at INTEGER NOT NULL, granted_by TEXT NOT NULL,
                revoked_at INTEGER, revoke_reason TEXT)""")
            connection.execute("""CREATE UNIQUE INDEX IF NOT EXISTS
                g01_device_bindings_live ON g01_device_bindings(node_id)
                WHERE revoked_at IS NULL""")
            connection.execute("""CREATE TABLE IF NOT EXISTS g01_login_attempts (
                username TEXT PRIMARY KEY, failures INTEGER NOT NULL,
                first_failure_at INTEGER NOT NULL, locked_until INTEGER)""")
            connection.execute("""CREATE TABLE IF NOT EXISTS g01_audit_seal (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                entry_count INTEGER NOT NULL, head_hash TEXT NOT NULL,
                updated_at INTEGER NOT NULL)""")
            # GC-S10 §7: the persisted crop-session resource the V7 handoff
            # requires. It introduces no second farm/plot authority: ownership is
            # the existing membership scope, and the (farm, plot) pair on the row
            # is the authoritative nested resource identity.
            # UX-CP02-B: the farm and plot a membership names. Until now a membership
            # referred to a farm by string and nothing owned that name: no label, no
            # timezone, no plot list, no greenhouse characteristics. These two tables are
            # the additive domain contract for that identity — they describe a farm, they
            # never grant access to one (memberships still do), and a farm row on its own
            # is not a permission.
            connection.execute("""CREATE TABLE IF NOT EXISTS g01_farms (
                farm_id TEXT PRIMARY KEY, label TEXT NOT NULL,
                timezone TEXT NOT NULL, characteristics_json TEXT NOT NULL DEFAULT '{}',
                created_at INTEGER NOT NULL, created_by TEXT,
                updated_at INTEGER NOT NULL, revision INTEGER NOT NULL,
                FOREIGN KEY (created_by) REFERENCES g01_users(user_id))""")
            connection.execute("""CREATE TABLE IF NOT EXISTS g01_plots (
                farm_id TEXT NOT NULL, plot_id TEXT NOT NULL, label TEXT NOT NULL,
                environment TEXT NOT NULL CHECK (environment IN ('open_field','greenhouse')),
                characteristics_json TEXT NOT NULL DEFAULT '{}',
                created_at INTEGER NOT NULL, created_by TEXT,
                updated_at INTEGER NOT NULL, revision INTEGER NOT NULL,
                PRIMARY KEY (farm_id, plot_id),
                FOREIGN KEY (farm_id) REFERENCES g01_farms(farm_id))""")
            connection.execute("""CREATE TABLE IF NOT EXISTS g01_crop_sessions (
                crop_session_id TEXT PRIMARY KEY, farm TEXT NOT NULL, plot TEXT,
                crop TEXT NOT NULL, status TEXT NOT NULL CHECK (status IN
                ('ACTIVE','ENDED')), started_at INTEGER NOT NULL, ended_at INTEGER,
                close_reason TEXT, created_by TEXT NOT NULL, revision INTEGER NOT NULL,
                FOREIGN KEY (created_by) REFERENCES g01_users(user_id))""")
            connection.execute("""CREATE UNIQUE INDEX IF NOT EXISTS
                g01_crop_sessions_live ON g01_crop_sessions(farm, plot, crop)
                WHERE status = 'ACTIVE'""")
            self._install_audit_guards(connection)
            connection.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
            provision_allocation(self.db_path)

    @staticmethod
    def _install_audit_guards(connection) -> None:
        """Append-only enforcement at the database boundary (D03).

        Triggers reject UPDATE, DELETE and replacement on the audit log and on
        the seal, so the chain cannot be rewound or re-written through a normal
        SQL writer. The seal carries the durable sequence/head conservation
        state, which is what detects a truncated tail. An attacker with
        unrestricted filesystem access to the database file is outside this
        threat model and is not claimed to be prevented.
        """
        guards = (
            ("g01_audit_no_update", "UPDATE", "g01_audit_log"),
            ("g01_audit_no_delete", "DELETE", "g01_audit_log"),
            ("g01_seal_no_delete", "DELETE", "g01_audit_seal"),
        )
        for name, event, table in guards:
            connection.execute(
                f"CREATE TRIGGER IF NOT EXISTS {name} BEFORE {event} ON {table} "
                f"BEGIN SELECT RAISE(ABORT, '{table} is append-only'); END")
        connection.execute(
            "CREATE TRIGGER IF NOT EXISTS g01_seal_no_shrink BEFORE UPDATE ON "
            "g01_audit_seal WHEN NEW.entry_count < OLD.entry_count OR "
            "NEW.entry_count > OLD.entry_count + 1 OR NEW.id != OLD.id "
            "BEGIN SELECT RAISE(ABORT, 'audit seal must advance by exactly one'); END")
        connection.execute(
            "CREATE TRIGGER IF NOT EXISTS g01_seal_no_insert BEFORE INSERT ON "
            "g01_audit_seal WHEN EXISTS (SELECT 1 FROM g01_audit_seal) "
            "BEGIN SELECT RAISE(ABORT, 'audit seal already initialised'); END")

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
        seal = connection.execute(
            "SELECT entry_count, head_hash FROM g01_audit_seal WHERE id = 1").fetchone()
        if seal is None:
            count = connection.execute(
                "SELECT COUNT(*) FROM g01_audit_log").fetchone()[0]
            connection.execute(
                "INSERT INTO g01_audit_seal (id, entry_count, head_hash, updated_at) "
                "VALUES (1,?,?,?)", (count, entry_hash, at))
        else:
            connection.execute(
                "UPDATE g01_audit_seal SET entry_count=?, head_hash=?, updated_at=? "
                "WHERE id=1", (seal["entry_count"] + 1, entry_hash, at))

    def audit_trail(self) -> list[dict]:
        with self._connect() as connection:
            rows = connection.execute("SELECT * FROM g01_audit_log ORDER BY seq").fetchall()
        return [dict(row) for row in rows]

    def verify_audit_chain(self) -> bool:
        """Verify the chain *and* that the durable tail is conserved (D03)."""
        with self._connect() as connection:
            seal = connection.execute(
                "SELECT entry_count, head_hash FROM g01_audit_seal WHERE id = 1").fetchone()
            entries = connection.execute(
                "SELECT * FROM g01_audit_log ORDER BY seq").fetchall()
        if seal is None:
            return not entries
        if len(entries) != seal["entry_count"]:
            # a deleted or appended-but-unofficial tail row
            return False
        if entries and entries[-1]["entry_hash"] != seal["head_hash"]:
            return False
        prev = "0" * 64
        for entry in entries:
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
        self._ensure_schema()
        self._operation_seq += 1
        with self._opener.managed_connection(
                self.db_path,
                operation_id=f"authority-bootstrap-{self._operation_seq:04d}",
                isolation_level=None, commit_on_success=False) as connection:
            connection.row_factory = sqlite3.Row
            # single-use is enforced inside the write transaction, so two
            # concurrent bootstraps cannot both observe an empty table
            connection.execute("BEGIN IMMEDIATE")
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
            connection.execute("COMMIT")
        return user_id

    def enroll_user(self, actor: VerifiedActor, *, username: str, password: str,
                    farm: str, plot: str | None, role: str) -> str:
        if role not in ROLES:
            raise IdentityError(f"unknown role: {role}")
        with self.protected_operation(actor, "identity:enroll", farm=farm,
                                      plot=plot) as (connection, actor):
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
        """Issue a device credential.

        3B: the G01 device table is **not** bound to the F02/F04 device
        lifecycle, so this unqualified alternate issuer is closed unless the
        deployment explicitly re-enables it for host qualification. It never
        constitutes device authentication while the binding is incomplete.
        """
        raise IdentityError(
            "G01_DEVICE_AUTHORITY_UNBOUND: no device credential may be issued here; "
            "device identity must come from the F02/F04 lifecycle")

    def issue_unqualified_device_for_qualification(self, actor: VerifiedActor, *,
                                                   label: str) -> tuple[str, str]:
        """TEST-ONLY negative-control factory. Never reachable from the application.

        It exists so a host-only test can prove that a credential minted outside
        the F02/F04 lifecycle is *not* accepted as device authority. It is not
        bound to any environment switch, so no deployment configuration can
        reopen the alternate issuer.
        """
        token = issue_token()
        device_id = "dev-" + secrets.token_hex(8)
        with self.protected_operation(actor, "device:manage", farm="*") as (
                connection, actor):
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
        """Verify credentials and open a server-side session. Returns the token.

        Login abuse is bounded durably and atomically: the failure counter, the
        lock and the session are decided inside one ``BEGIN IMMEDIATE``
        transaction, so concurrent attempts cannot slip past the limit and a
        restart preserves a temporary restriction. Every failure — unknown user,
        wrong password, active restriction — returns the same message.
        """
        key = (username or "").strip().lower()
        now = self._now()
        self._ensure_schema()
        self._operation_seq += 1
        with self._opener.managed_connection(
                self.db_path,
                operation_id=f"authority-login-{self._operation_seq:04d}",
                isolation_level=None, commit_on_success=False) as connection:
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN IMMEDIATE")
            attempt = connection.execute(
                "SELECT failures, first_failure_at, locked_until FROM g01_login_attempts "
                "WHERE username = ?", (key,)).fetchone()
            locked_until = attempt["locked_until"] if attempt else None
            if locked_until is not None and locked_until <= now:
                # a temporary restriction expires on its own; recoverable
                connection.execute("DELETE FROM g01_login_attempts WHERE username = ?",
                                   (key,))
                attempt, locked_until = None, None
            if locked_until is not None:
                connection.execute("COMMIT")
                verify_password(password, hash_password("placeholder-password-value"))
                raise AuthenticationFailed(LOGIN_FAILURE_MESSAGE)

            row = connection.execute(
                "SELECT u.user_id, u.deactivated_at, c.verifier FROM g01_users u "
                "LEFT JOIN g01_human_credentials c ON c.user_id = u.user_id "
                "WHERE u.username = ?", (username,)).fetchone()
            verified = False
            if row is not None and row["verifier"] is not None \
                    and row["deactivated_at"] is None:
                verified = verify_password(password, row["verifier"])
            if not verified:
                # constant work whether or not the user exists
                if row is None or row["verifier"] is None:
                    verify_password(password, hash_password("placeholder-password-value"))
                failures = (attempt["failures"] if attempt else 0) + 1
                window_start = (attempt["first_failure_at"] if attempt else now)
                if failures >= LOGIN_FAILURE_LIMIT:
                    connection.execute(
                        "INSERT INTO g01_login_attempts "
                        "(username, failures, first_failure_at, locked_until) "
                        "VALUES (?,?,?,?) ON CONFLICT(username) DO UPDATE SET "
                        "failures=excluded.failures, first_failure_at=excluded.first_failure_at, "
                        "locked_until=excluded.locked_until",
                        (key, failures, window_start, now + LOGIN_LOCK_SECONDS))
                    connection.execute("COMMIT")
                    self._record_login_failure(key)
                    raise AuthenticationFailed(LOGIN_FAILURE_MESSAGE)
                if now - window_start > LOGIN_FAILURE_WINDOW_SECONDS:
                    failures, window_start = 1, now
                connection.execute(
                    "INSERT INTO g01_login_attempts "
                    "(username, failures, first_failure_at, locked_until) "
                    "VALUES (?,?,?,NULL) ON CONFLICT(username) DO UPDATE SET "
                    "failures=excluded.failures, first_failure_at=excluded.first_failure_at",
                    (key, failures, window_start))
                connection.execute("COMMIT")
                self._record_login_failure(key)
                raise AuthenticationFailed(LOGIN_FAILURE_MESSAGE)

            token = issue_token()
            session_id = "ses-" + secrets.token_hex(12)
            connection.execute("DELETE FROM g01_login_attempts WHERE username = ?", (key,))
            connection.execute(
                "INSERT INTO g01_sessions (session_id, user_id, token_digest, issued_at, "
                "expires_at) VALUES (?,?,?,?,?)",
                (session_id, row["user_id"], _token_digest(token), now,
                 now + SESSION_TTL_SECONDS))
            self._append_audit(connection, actor=None, action="identity.authenticate",
                              target=row["user_id"], outcome="allowed",
                              detail=session_id)
            connection.execute("COMMIT")
        return token

    def _record_login_failure(self, key: str) -> None:
        """Audit a refusal outside the transaction that recorded the counter."""
        try:
            with self._connect() as connection:
                self._append_audit(connection, actor=None,
                                   action="identity.authenticate", target=key,
                                   outcome="refused", detail="bounded-failure")
        except Exception:          # auditing must never change the refusal
            pass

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
            user = connection.execute(
                "SELECT deactivated_at FROM g01_users WHERE user_id=?",
                (row["user_id"],)).fetchone()
            if user is None or user["deactivated_at"] is not None:
                raise AuthorizationDenied("account is not active")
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
        """Revoke a session with authoritative admission, in one transaction.

        I02: the previous implementation trusted ``actor.user_id`` and
        ``actor.roles`` from the caller's snapshot, so a fabricated actor could
        revoke a real user's session. Admission now uses the authoritative
        actor, and self-logout still works.
        """
        try:
            with self._admitted_transaction(actor) as (connection, fresh):
                row = connection.execute(
                    "SELECT user_id FROM g01_sessions WHERE session_id=?",
                    (session_id,)).fetchone()
                if row is None:
                    raise IdentityError("unknown session")
                if row["user_id"] != fresh.user_id:
                    # operator-level revocation of another principal's session is
                    # an administrative act, not an identity-read side effect
                    if ROLE_OWNER not in fresh.roles:
                        raise AuthorizationDenied(
                            "cannot revoke another user's session")
                    self._check_permission(fresh, "membership:manage", "*", None)
                connection.execute(
                    "UPDATE g01_sessions SET revoked_at=?, revoked_reason=? "
                    "WHERE session_id=? AND revoked_at IS NULL",
                    (self._now(), reason, session_id))
                self._append_audit(connection, actor=fresh, action="session.revoke",
                                  target=session_id, outcome="allowed", detail=reason)
        except AuthorizationDenied as exc:
            self._record_denial(actor, "identity:read", "*", None, str(exc))
            raise

    def change_password(self, actor: VerifiedActor, *, current_password: str,
                        new_password: str) -> dict:
        """A user changes their own password; their other sessions end with it.

        UX-CP02-A: G01 is the only authority for a credential, so the change lives here
        and not in a frontend, and it is verified the only way a credential can be:
        against the stored verifier, inside the same ``BEGIN IMMEDIATE`` transaction that
        writes the new one. The caller's *claim* about the current password is never
        trusted, and the new verifier is produced by the same primitive enrolment uses.

        Every other open session of this user is revoked in the same transaction. A
        password change that left a session opened with the old password alive would not
        have changed the authority anything is held under, so this is part of the change,
        not a courtesy. The current session is kept: the user is at the keyboard, and
        forcing a re-login would hand them a second chance to lose the new password.
        """
        if not isinstance(new_password, str) or len(new_password) < 12:
            raise IdentityError("password must be a string of at least 12 characters")
        if isinstance(current_password, str) and current_password == new_password:
            raise IdentityError("the new password must differ from the current one")
        revoked = 0
        try:
            with self._admitted_transaction(actor) as (connection, fresh):
                row = connection.execute(
                    "SELECT verifier FROM g01_human_credentials WHERE user_id=?",
                    (fresh.user_id,)).fetchone()
                if row is None or not verify_password(current_password, row["verifier"] or ""):
                    # The actor is authenticated; the secret they offered is not theirs.
                    # Nothing about the account's existence is disclosed by saying so.
                    raise AuthenticationFailed("the current password does not verify")
                connection.execute(
                    "UPDATE g01_human_credentials SET verifier=?, updated_at=? "
                    "WHERE user_id=?",
                    (hash_password(new_password), self._now(), fresh.user_id))
                others = connection.execute(
                    "SELECT session_id FROM g01_sessions WHERE user_id=? "
                    "AND revoked_at IS NULL AND session_id<>?",
                    (fresh.user_id, fresh.session_id)).fetchall()
                for other in others:
                    connection.execute(
                        "UPDATE g01_sessions SET revoked_at=?, revoked_reason=? "
                        "WHERE session_id=? AND revoked_at IS NULL",
                        (self._now(), "password changed", other["session_id"]))
                revoked = len(others)
                self._append_audit(connection, actor=fresh, action="identity.change_password",
                                  target=fresh.user_id, outcome="allowed",
                                  detail=f"credential rehashed; {revoked} other session(s) ended")
        except AuthenticationFailed as exc:
            self._record_denial(actor, "identity:change_password", "*", None, str(exc))
            raise
        return {"changed": True, "user_id": actor.user_id,
                "sessions_revoked": revoked, "current_session": "kept"}

    # -- authoritative revalidation (D01/D02) ------------------------------ #
    def _authoritative_actor(self, connection, actor: VerifiedActor) -> VerifiedActor:
        """Re-derive the actor from authoritative state.

        A ``VerifiedActor`` is a *snapshot*, never a grant. Public construction
        of the dataclass, a cached object from an earlier request, or a session
        that has since been revoked or had its membership removed all fail here.
        """
        if not isinstance(actor, VerifiedActor):
            raise AuthorizationDenied("no verified actor")
        # I01: an actor claiming another credential domain must not be silently
        # normalized into a human grant. The domain is validated, not rewritten.
        if actor.domain != "human":
            raise AuthorizationDenied(
                f"actor claims domain {actor.domain!r}; this boundary admits only "
                "verified human sessions")
        row = connection.execute(
            "SELECT * FROM g01_sessions WHERE session_id = ?",
            (actor.session_id,)).fetchone()
        if row is None:
            raise AuthorizationDenied(
                "actor names no authoritative session (fabricated identity)")
        if row["user_id"] != actor.user_id:
            raise AuthorizationDenied("actor does not match its authoritative session")
        if row["revoked_at"] is not None:
            raise AuthorizationDenied("session was revoked")
        if row["expires_at"] <= self._now():
            raise AuthorizationDenied("session expired")
        user = connection.execute(
            "SELECT deactivated_at FROM g01_users WHERE user_id = ?",
            (row["user_id"],)).fetchone()
        if user is None or user["deactivated_at"] is not None:
            raise AuthorizationDenied("account is not active")
        members = connection.execute(
            "SELECT farm, plot, role FROM g01_memberships WHERE user_id = ? "
            "AND revoked_at IS NULL", (row["user_id"],)).fetchall()
        if not members:
            raise AuthorizationDenied("no active membership")
        return VerifiedActor(
            user_id=row["user_id"], session_id=row["session_id"], domain="human",
            memberships=tuple((m["farm"], m["plot"], m["role"]) for m in members),
            authenticated_at=row["issued_at"])

    def _authorize(self, connection, actor: VerifiedActor, permission: str,
                   farm: str | None, plot: str | None) -> str:
        allowed_roles = PERMISSION_MATRIX.get(permission)
        if allowed_roles is None:
            raise AuthorizationDenied(
                f"unknown permission (deny by default): {permission}")
        role = actor.role_for(farm, plot)
        if role is None:
            raise AuthorizationDenied(
                f"actor has no membership covering farm={farm!r} plot={plot!r}")
        if role not in allowed_roles:
            raise AuthorizationDenied(f"role {role} may not perform {permission}")
        self._append_audit(connection, actor=actor, action=f"authorize:{permission}",
                           target=f"{farm}:{plot}", outcome="allowed")
        return role

    def _check_permission(self, actor: VerifiedActor, permission: str,
                          farm, plot) -> None:
        allowed_roles = PERMISSION_MATRIX.get(permission)
        if allowed_roles is None:
            raise AuthorizationDenied(f"unknown permission: {permission}")
        role = actor.role_for(farm, plot)
        if role is None or role not in allowed_roles:
            raise AuthorizationDenied(f"role {role} may not perform {permission}")

    def _record_denial(self, actor, permission: str, farm, plot, detail: str) -> None:
        """Denials are audited outside the failed transaction, then re-raised."""
        try:
            with self._connect() as connection:
                self._append_audit(
                    connection,
                    actor=actor if isinstance(actor, VerifiedActor) else None,
                    action=f"authorize:{permission}",
                    target=f"{farm}:{plot}", outcome="denied", detail=detail[:200])
        except sqlite3.Error:
            pass

    def revalidate(self, actor: VerifiedActor, permission: str, *, connection,
                   farm: str | None = None, plot: str | None = None) -> VerifiedActor:
        """Re-derive the actor and its permission ON A CONNECTION THE CALLER HOLDS.

        GC-G02-S03-R1. A caller that already holds this store's writer exclusion (the
        accepted ``binding_ordering_guard``) cannot open a second writing connection: its
        audit insert would have to wait for a lock it itself holds. This entry point is
        therefore a READ -- authoritative actor, then the permission matrix -- performed
        inside the exclusion, on the excluded connection. The allow-audit for the decision
        belongs to the caller's own durable record (the scheduler's effect receipt and
        audit), which is where the effect is committed.
        """
        fresh = self._authoritative_actor(connection, actor)
        self._check_permission(fresh, permission, farm, plot)
        return fresh

    def require(self, actor: VerifiedActor, permission: str, *,
                farm: str | None = None, plot: str | None = None) -> VerifiedActor:
        """Deny-by-default check against *authoritative* state, not the snapshot."""
        try:
            with self._connect() as connection:
                fresh = self._authoritative_actor(connection, actor)
                self._authorize(connection, fresh, permission, farm, plot)
            return fresh
        except AuthorizationDenied as exc:
            self._record_denial(actor, permission, farm, plot, str(exc))
            raise

    def fresh_memberships(self, actor: VerifiedActor):
        """Authoritative memberships of a still-valid session.

        Used by data-selection constraints so the scope population is read from
        the authority at the moment of selection, not from a request-time
        snapshot. A revoked session or membership raises here.
        """
        with self._connect() as connection:
            fresh = self._authoritative_actor(connection, actor)
        return tuple(fresh.memberships)

    def require_any(self, actor: VerifiedActor, permission: str) -> VerifiedActor:
        """Permission held in *at least one* membership scope.

        Used only by the route middleware for operations whose real scope is a
        resource that is resolved later: the middleware proves the principal
        holds the permission somewhere and the handler binds it to the actual
        farm/plot. It never substitutes for the scoped check.
        """
        with self._connect() as connection:
            fresh = self._authoritative_actor(connection, actor)
            allowed_roles = PERMISSION_MATRIX.get(permission)
            if allowed_roles is None:
                raise AuthorizationDenied(
                    f"unknown permission (deny by default): {permission}")
            held = {role for (_farm, _plot, role) in fresh.memberships}
            if not (held & set(allowed_roles)):
                raise AuthorizationDenied(
                    f"no membership of this principal grants {permission}")
            self._append_audit(connection, actor=fresh,
                               action=f"authorize:{permission}", target="any-scope",
                               outcome="allowed")
            return fresh

    @contextmanager
    def _admitted_transaction(self, actor: VerifiedActor):
        """Revalidate the actor inside the write transaction, without a farm scope.

        Used for acts that are authorized by identity relationship (self-logout)
        or by an administrative role checked explicitly by the caller.
        """
        self._operation_seq += 1
        with self._opener.managed_connection(
                self.db_path,
                operation_id=f"authority-admitted-{self._operation_seq:04d}",
                isolation_level=None, commit_on_success=False) as connection:
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN IMMEDIATE")
            fresh = self._authoritative_actor(connection, actor)
            yield connection, fresh
            connection.execute("COMMIT")

    @contextmanager
    def protected_operation(self, actor: VerifiedActor, permission: str, *,
                            farm: str | None = None, plot: str | None = None):
        """Admission and mutation in one ``BEGIN IMMEDIATE`` transaction.

        The revalidation of session, account and membership happens inside the
        same write transaction that the caller's mutation uses, so a revocation
        that commits before this transaction's admission is seen, and a
        revocation that commits after it is linearized after the mutation. That
        is the check-to-use boundary; there is no window in between.

        Yields ``(connection, fresh_actor)``.
        """
        self._operation_seq += 1
        with self._opener.managed_connection(
                self.db_path,
                operation_id=f"authority-protected-{self._operation_seq:04d}",
                isolation_level=None, commit_on_success=False) as connection:
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN IMMEDIATE")
            fresh = self._authoritative_actor(connection, actor)
            self._authorize(connection, fresh, permission, farm, plot)
            yield connection, fresh
            connection.execute("COMMIT")

    # -- crop sessions (GC-S10 §7) ----------------------------------------- #
    def _crop_session_row(self, connection, crop_session_id: str) -> dict | None:
        row = connection.execute(
            "SELECT * FROM g01_crop_sessions WHERE crop_session_id=?",
            (str(crop_session_id),)).fetchone()
        return dict(row) if row is not None else None

    @staticmethod
    def _crop_scope_covers(memberships, farm, plot) -> bool:
        """Directional coverage, identical to :mod:`services.g01.resource_scope`.

        A global ``*`` membership covers everything, a farm-wide membership covers
        that farm and its plots, a plot membership covers exactly that plot and
        never the farm-wide scope.
        """
        farm = (farm or "").strip().lower()
        plot = ((plot or "").strip().lower() or None)
        if any((f or "").strip().lower() == "*" for (f, _p, _r) in memberships):
            return True
        for (f, p, _role) in memberships:
            if (f or "").strip().lower() != farm:
                continue
            if (p or "").strip().lower() in ("", "*") or p is None:
                return True
            if plot is not None and (p or "").strip().lower() == plot:
                return True
        return False

    def create_crop_session(self, actor: VerifiedActor, *, farm: str, plot: str | None,
                            crop: str, now: int | None = None) -> dict:
        """Create one persisted crop session inside an authoritative scope."""
        farm_n = str(farm or "").strip().lower()
        plot_n = (str(plot).strip().lower() or None) if plot is not None else None
        crop_n = str(crop or "").strip()
        if not farm_n:
            raise IdentityError("a crop session requires an explicit farm")
        if not crop_n or len(crop_n) > 96:
            raise IdentityError("a crop session requires a bounded crop name")
        with self.protected_operation(actor, "crops:write", farm=farm_n,
                                      plot=plot_n) as (connection, fresh):
            # the farm/plot pair must already exist as an authoritative membership
            # resource: a crop session cannot invent a tenant or a plot.
            exists = connection.execute(
                "SELECT 1 FROM g01_memberships WHERE revoked_at IS NULL AND farm=? "
                "AND (plot IS NULL OR plot=?)", (farm_n, plot_n)).fetchone()
            if exists is None:
                raise AuthorizationDenied(
                    f"no authoritative farm/plot resource {farm_n}/{plot_n}")
            live = connection.execute(
                "SELECT crop_session_id FROM g01_crop_sessions WHERE farm=? AND "
                "plot IS ? AND crop=? AND status='ACTIVE'",
                (farm_n, plot_n, crop_n)).fetchone()
            if live is not None:
                raise IdentityError(
                    "an active crop session already exists for this farm/plot/crop")
            session_id = "cs_" + secrets.token_hex(8)
            at = int(now if now is not None else self._now())
            connection.execute(
                "INSERT INTO g01_crop_sessions (crop_session_id, farm, plot, crop, "
                "status, started_at, created_by, revision) VALUES (?,?,?,?,?,?,?,1)",
                (session_id, farm_n, plot_n, crop_n, "ACTIVE", at, fresh.user_id))
            self._append_audit(connection, actor=fresh, action="crop_session.create",
                               target=session_id, outcome="allowed",
                               detail=f"{farm_n}:{plot_n}:{crop_n}")
            return {"crop_session_id": session_id, "farm": farm_n, "plot": plot_n,
                    "crop": crop_n, "status": "ACTIVE", "started_at": at,
                    "ended_at": None, "revision": 1}

    def crop_sessions(self, actor: VerifiedActor) -> list[dict]:
        """Selection constrained at the source by the authoritative scope."""
        memberships = self.fresh_memberships(actor)
        global_scope = any((f or "").strip().lower() == "*"
                           for (f, _p, _r) in memberships)
        with self._connect() as connection:
            rows = [dict(row) for row in connection.execute(
                "SELECT * FROM g01_crop_sessions ORDER BY started_at, crop_session_id")]
        if global_scope:
            return rows
        return [row for row in rows
                if self._crop_scope_covers(memberships, row["farm"], row["plot"])]

    def crop_session(self, actor: VerifiedActor, crop_session_id: str) -> dict:
        """Resolve one crop session by identity, then admit its own scope."""
        memberships = self.fresh_memberships(actor)
        with self._connect() as connection:
            row = self._crop_session_row(connection, crop_session_id)
        if row is None:
            raise IdentityError("unknown crop session")
        if not self._crop_scope_covers(memberships, row["farm"], row["plot"]):
            # an authorized farm never authorizes another tenant's session
            raise AuthorizationDenied(
                "the caller's scope does not cover this crop session")
        return row

    def close_crop_session(self, actor: VerifiedActor, crop_session_id: str, *,
                           reason: str = "ended", now: int | None = None) -> dict:
        with self._connect() as connection:
            row = self._crop_session_row(connection, crop_session_id)
        if row is None:
            raise IdentityError("unknown crop session")
        with self.protected_operation(actor, "crops:write", farm=row["farm"],
                                      plot=row["plot"]) as (connection, fresh):
            current = self._crop_session_row(connection, crop_session_id)
            if current is None or current["status"] != "ACTIVE":
                raise IdentityError("crop session is not active")
            at = int(now if now is not None else self._now())
            connection.execute(
                "UPDATE g01_crop_sessions SET status='ENDED', ended_at=?, "
                "close_reason=?, revision=revision+1 WHERE crop_session_id=?",
                (at, reason, crop_session_id))
            self._append_audit(connection, actor=fresh, action="crop_session.close",
                               target=crop_session_id, outcome="allowed", detail=reason)
            closed = self._crop_session_row(connection, crop_session_id)
        return dict(closed)

    # -- farm / plot / greenhouse entity (UX-CP02-B) ------------------------ #
    ENVIRONMENTS = ("open_field", "greenhouse")

    @staticmethod
    def _entity_id(value: str, what: str) -> str:
        """A tenant identifier is a concrete name. `*` is a wildcard, never a farm."""
        text = str(value or "").strip()
        if not text:
            raise IdentityError(f"a {what} id is required")
        if text == "*":
            raise IdentityError(f"'*' is not a {what} id; it is the global lane, not an entity")
        if len(text) > 64:
            raise IdentityError(f"a {what} id is at most 64 characters")
        if any(character in text for character in "/\\"):
            raise IdentityError(f"a {what} id may not contain a separator")
        return text

    @classmethod
    def _validated_characteristics(cls, environment: str, characteristics) -> dict:
        """Keep what the caller declared, in its declared types, and nothing made up.

        A greenhouse's structure (ventilation type and capacity, window area, roof coverage,
        insulation, controls, heat load) is a *user assumption* the scientific layer reads.
        Storing it here records what was declared; it does not make it measured, and a blank
        field stays blank instead of becoming a zero the models would believe.
        """
        if characteristics in (None, {}):
            return {}
        if not isinstance(characteristics, dict):
            raise IdentityError("characteristics must be an object")
        allowed = {
            "open_field": set(),
            "greenhouse": {"ventilation_type", "ventilation_capacity_m3_h", "window_area_sqm",
                           "heat_load_kw", "wind_shield_installed", "roof_coverage_percent",
                           "roof_insulation_installed", "ventilation_controls_present"},
        }[environment]
        cleaned: dict = {}
        for key, value in characteristics.items():
            if key not in allowed:
                raise IdentityError(f"{key} is not a {environment} characteristic")
            if value is None:
                continue
            if isinstance(value, bool):
                cleaned[key] = value
            elif isinstance(value, (int, float)):
                if value < 0:
                    raise IdentityError(f"{key} may not be negative")
                cleaned[key] = value
            elif isinstance(value, str):
                cleaned[key] = value.strip()[:64]
            else:
                raise IdentityError(f"{key} must be a number, a boolean or a string")
        return cleaned

    def upsert_farm(self, actor: VerifiedActor, *, farm_id: str, label: str,
                    timezone_name: str = "UTC", expected_revision: int | None = None,
                    characteristics: dict | None = None) -> dict:
        """Create or edit a farm's own record. Owner-only, and never a permission grant."""
        farm = self._entity_id(farm_id, "farm")
        clean_label = str(label or "").strip()
        if not clean_label:
            raise IdentityError("a farm needs a label")
        clean_tz = str(timezone_name or "UTC").strip()[:64] or "UTC"
        blob = self._validated_characteristics("open_field", characteristics or {})
        with self.protected_operation(actor, "membership:manage", farm="*") as (
                connection, fresh):
            row = connection.execute("SELECT * FROM g01_farms WHERE farm_id=?",
                                     (farm,)).fetchone()
            now = self._now()
            if row is None:
                if expected_revision not in (None, 0):
                    raise IdentityError("CONFLICT_REVISION: this farm does not exist yet")
                connection.execute(
                    "INSERT INTO g01_farms (farm_id, label, timezone, characteristics_json,"
                    " created_at, created_by, updated_at, revision) VALUES (?,?,?,?,?,?,?,1)",
                    (farm, clean_label, clean_tz, json.dumps(blob, sort_keys=True), now,
                     fresh.user_id, now))
                action, revision = "farm.create", 1
            else:
                if expected_revision is not None and int(expected_revision) != row["revision"]:
                    raise IdentityError(
                        f"CONFLICT_REVISION: this farm is at revision {row['revision']}, "
                        f"the caller observed {expected_revision}")
                revision = row["revision"] + 1
                connection.execute(
                    "UPDATE g01_farms SET label=?, timezone=?, characteristics_json=?,"
                    " updated_at=?, revision=? WHERE farm_id=?",
                    (clean_label, clean_tz, json.dumps(blob, sort_keys=True), now, revision,
                     farm))
                action = "farm.update"
            self._append_audit(connection, actor=fresh, action=action, target=farm,
                               outcome="allowed", detail=f"revision {revision}")
        return self.farm(actor, farm)

    def upsert_plot(self, actor: VerifiedActor, *, farm_id: str, plot_id: str, label: str,
                    environment: str, characteristics: dict | None = None,
                    expected_revision: int | None = None) -> dict:
        """Create or edit a plot (and, for a greenhouse, its declared structure)."""
        farm = self._entity_id(farm_id, "farm")
        plot = self._entity_id(plot_id, "plot")
        if environment not in self.ENVIRONMENTS:
            raise IdentityError(
                f"environment must be one of {', '.join(self.ENVIRONMENTS)}")
        clean_label = str(label or "").strip() or plot
        blob = self._validated_characteristics(environment, characteristics or {})
        # Authorization is the farm's own: an owner of that farm, or the global owner.
        with self.protected_operation(actor, "crops:write", farm=farm) as (connection, fresh):
            parent = connection.execute("SELECT farm_id FROM g01_farms WHERE farm_id=?",
                                        (farm,)).fetchone()
            if parent is None:
                raise IdentityError(f"FARM_UNKNOWN: no farm {farm!r} to place a plot in")
            row = connection.execute(
                "SELECT * FROM g01_plots WHERE farm_id=? AND plot_id=?",
                (farm, plot)).fetchone()
            now = self._now()
            if row is None:
                if expected_revision not in (None, 0):
                    raise IdentityError("CONFLICT_REVISION: this plot does not exist yet")
                connection.execute(
                    "INSERT INTO g01_plots (farm_id, plot_id, label, environment,"
                    " characteristics_json, created_at, created_by, updated_at, revision)"
                    " VALUES (?,?,?,?,?,?,?,?,1)",
                    (farm, plot, clean_label, environment,
                     json.dumps(blob, sort_keys=True), now, fresh.user_id, now))
                action, revision = "plot.create", 1
            else:
                if expected_revision is not None and int(expected_revision) != row["revision"]:
                    raise IdentityError(
                        f"CONFLICT_REVISION: this plot is at revision {row['revision']}, "
                        f"the caller observed {expected_revision}")
                revision = row["revision"] + 1
                connection.execute(
                    "UPDATE g01_plots SET label=?, environment=?, characteristics_json=?,"
                    " updated_at=?, revision=? WHERE farm_id=? AND plot_id=?",
                    (clean_label, environment, json.dumps(blob, sort_keys=True), now,
                     revision, farm, plot))
                action = "plot.update"
            self._append_audit(connection, actor=fresh, action=action,
                               target=f"{farm}:{plot}", outcome="allowed",
                               detail=f"{environment}; revision {revision}")
        return self.plot(actor, farm, plot)

    def _visible_farms(self, actor: VerifiedActor) -> list[str]:
        if ROLE_OWNER in actor.roles and any(f == "*" for f, _p, _r in actor.memberships):
            return []
        farms = {farm for farm, _plot, _role in actor.memberships if farm != "*"}
        return sorted(farms)

    def farms(self, actor: VerifiedActor) -> dict:
        """Every farm this actor may see, described as far as the farm's own record goes.

        A membership that names a farm with no entity row is reported as `described: false`
        — the membership is real, the description is absent, and the notebook must not
        invent a label for it.
        """
        is_global = ROLE_OWNER in actor.roles and any(f == "*" for f, _p, _r in actor.memberships)
        wanted = set(self._visible_farms(actor))
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute("SELECT * FROM g01_farms ORDER BY farm_id").fetchall()
            plots = connection.execute("SELECT * FROM g01_plots ORDER BY farm_id, plot_id").fetchall()
        described = {row["farm_id"]: row for row in rows}
        names = sorted(set(described) | wanted) if not is_global else sorted(described)
        result = []
        for farm in names:
            row = described.get(farm)
            role = actor.role_for(farm, None)
            if not is_global and farm not in wanted:
                continue
            result.append({
                "farm": farm,
                "label": row["label"] if row else None,
                "timezone": row["timezone"] if row else None,
                "characteristics": json.loads(row["characteristics_json"]) if row else {},
                "revision": row["revision"] if row else None,
                "described": row is not None,
                "role": role,
                "plots": [
                    {"plot": plot["plot_id"], "label": plot["label"],
                     "environment": plot["environment"],
                     "characteristics": json.loads(plot["characteristics_json"]),
                     "revision": plot["revision"]}
                    for plot in plots
                    if plot["farm_id"] == farm
                    and (is_global or actor.role_for(farm, plot["plot_id"]) is not None
                         or actor.role_for(farm, None) is not None)
                ]
            })
        return {"count": len(result), "farms": result}

    def farm(self, actor: VerifiedActor, farm_id: str) -> dict:
        for row in self.farms(actor)["farms"]:
            if row["farm"] == farm_id:
                return row
        raise AuthorizationDenied("this farm is not in the caller's scope")

    def plot(self, actor: VerifiedActor, farm_id: str, plot_id: str) -> dict:
        for row in self.farms(actor)["farms"]:
            if row["farm"] != farm_id:
                continue
            for plot in row["plots"]:
                if plot["plot"] == plot_id:
                    return {"farm": farm_id, **plot}
        raise AuthorizationDenied("this plot is not in the caller's scope")

    def capabilities(self, actor: VerifiedActor) -> dict:
        """What THIS actor may do, computed from G01's own matrix and its own memberships.

        UX-CP02-A: a page that shows "what you may do here" must not keep a second copy of
        the permission matrix, because the copy is what drifts. The answer is derived per
        declared scope, so a farm-wide operator and a plot-scoped viewer see different
        lists, and a scope the actor holds nothing in is absent rather than empty.
        """
        scopes = []
        for farm, plot, _role in actor.memberships:
            scopes.append((farm, plot))
        if not scopes:
            scopes.append((None, None))
        result = []
        for farm, plot in scopes:
            role = actor.role_for(farm, plot)
            if role is None:
                continue
            granted = sorted(permission for permission, roles in PERMISSION_MATRIX.items()
                             if role in roles)
            result.append({"farm": farm, "plot": plot, "role": role, "permissions": granted})
        return {"user_id": actor.user_id, "roles": sorted(actor.roles), "scopes": result}

    def permission_matrix(self) -> dict:
        return {name: sorted(roles) for name, roles in sorted(PERMISSION_MATRIX.items())}

    # -- membership lifecycle (D05/D08) ----------------------------------- #
    def revoke_membership(self, actor: VerifiedActor, membership_id: str,
                          *, reason: str = "revoked") -> None:
        with self.protected_operation(actor, "membership:manage", farm="*") as (
                connection, actor):
            connection.execute(
                "UPDATE g01_memberships SET revoked_at=?, revoked_reason=? "
                "WHERE membership_id=? AND revoked_at IS NULL",
                (self._now(), reason, membership_id))
            self._append_audit(connection, actor=actor, action="membership.revoke",
                              target=membership_id, outcome="allowed", detail=reason)

    def assign_membership(self, actor: VerifiedActor, *, user_id: str, farm: str,
                          plot: str | None, role: str) -> dict:
        """Give an EXISTING user a membership, on the Owner's authority (A6-G02).

        GC-S17 CP03. Until this existed a membership could only be created at enrolment,
        so managing the membership of an existing user -- which is what A6-G02 asks for --
        had no entry point. The scope comes from the caller's own authority, never from a
        body claim: ``membership:manage`` is checked against the farm/plot being granted,
        and a caller cannot grant beyond their own scope.

        ``g01_memberships`` is unique on ``(user_id, farm, plot)`` and revocation is soft,
        so a re-grant of a previously revoked membership reactivates that row rather than
        failing on the unique key. An already-active membership is refused: silently
        rewriting a role through an assign call would change authority without an audit
        entry of its own.
        """
        import secrets

        if role not in ROLES:
            raise IdentityError(f"unknown role: {role}")
        farm = (farm or "").strip().lower()
        plot = (plot or "").strip().lower() or None
        if not farm:
            raise IdentityError("a membership requires a farm")
        with self.protected_operation(actor, "membership:manage", farm=farm,
                                      plot=plot) as (connection, actor):
            user = connection.execute(
                "SELECT deactivated_at FROM g01_users WHERE user_id = ?",
                (user_id,)).fetchone()
            if user is None:
                raise IdentityError("unknown user")
            if user["deactivated_at"] is not None:
                raise IdentityError("user is deactivated")
            existing = connection.execute(
                "SELECT membership_id, revoked_at FROM g01_memberships "
                "WHERE user_id = ? AND farm = ? AND plot IS ?",
                (user_id, farm, plot)).fetchone()
            now = self._now()
            if existing is not None and existing["revoked_at"] is None:
                raise IdentityError("an active membership already exists for that scope")
            if existing is not None:
                membership_id = existing["membership_id"]
                connection.execute(
                    "UPDATE g01_memberships SET revoked_at = NULL, revoked_reason = NULL, "
                    "role = ?, granted_at = ?, granted_by = ? WHERE membership_id = ?",
                    (role, now, actor.user_id, membership_id))
            else:
                membership_id = "mem-" + secrets.token_hex(8)
                connection.execute(
                    "INSERT INTO g01_memberships (membership_id, user_id, farm, plot, "
                    "role, granted_at, granted_by) VALUES (?,?,?,?,?,?,?)",
                    (membership_id, user_id, farm, plot, role, now, actor.user_id))
            self._append_audit(connection, actor=actor, action="identity.membership_assign",
                              target=membership_id, outcome="allowed",
                              detail=f"{user_id}:{farm}:{plot}:{role}")
        return {"membership_id": membership_id, "user_id": user_id, "farm": farm,
                "plot": plot, "role": role}

    def change_membership_role(self, actor: VerifiedActor, membership_id: str, *,
                               role: str) -> dict:
        """Change the role of an existing live membership (A6-G03).

        Audit-preserving by construction: the previous role is recorded in the audit
        detail, so a downgrade is reconstructible rather than being a silent overwrite.
        """
        if role not in ROLES:
            raise IdentityError(f"unknown role: {role}")
        with self.protected_operation(actor, "membership:manage",
                                      farm="*") as (connection, actor):
            row = connection.execute(
                "SELECT user_id, farm, plot, role, revoked_at FROM g01_memberships "
                "WHERE membership_id = ?", (membership_id,)).fetchone()
            if row is None or row["revoked_at"] is not None:
                raise IdentityError("unknown or revoked membership")
            previous = row["role"]
            if previous == role:
                return {"membership_id": membership_id, "previous_role": previous,
                        "role": role, "changed": False}
            connection.execute(
                "UPDATE g01_memberships SET role = ? WHERE membership_id = ?",
                (role, membership_id))
            self._append_audit(connection, actor=actor,
                              action="identity.membership_role_change",
                              target=membership_id, outcome="allowed",
                              detail=f"{previous}->{role}")
        return {"membership_id": membership_id, "previous_role": previous,
                "role": role, "changed": True}

    def team(self, actor: VerifiedActor, *, farm: str | None = None,
             plot: str | None = None) -> list[dict]:
        """The people who may act in one scope, read on that scope's own authority.

        UX-CP05-A. Until this existed the notebook could *create* an account and never show
        who had one: the only listing was ``membership_rows()``, which is unscoped and would
        have disclosed every farm's staff. This filters by the caller's own scope and returns
        the membership facts an owner needs -- who, where, in what role -- and nothing else:
        no verifier, no session, no audit rows.
        """
        farm_n = (farm or "").strip().lower() or None
        plot_n = (plot or "").strip().lower() or None
        if farm_n is None:
            # An unscoped read is an allocation-wide act: only a principal that holds the
            # whole authority may ask it, and the authority decides, not this method.
            self.require(actor, "membership:manage", farm="*", plot=None)
        else:
            self.require(actor, "membership:manage", farm=farm_n, plot=plot_n)
        with self._connect() as connection:
            sql = ("SELECT m.membership_id, m.user_id, m.farm, m.plot, m.role, m.granted_at,"
                   " m.granted_by, m.revoked_at, u.username, u.display_name,"
                   " u.deactivated_at FROM g01_memberships m"
                   " JOIN g01_users u ON u.user_id = m.user_id")
            clauses, params = [], []
            if farm_n is not None:
                clauses.append("m.farm = ?")
                params.append(farm_n)
            if plot_n is not None:
                clauses.append("(m.plot IS NULL OR m.plot = ?)")
                params.append(plot_n)
            if clauses:
                sql += " WHERE " + " AND ".join(clauses)
            sql += " ORDER BY m.farm, m.plot, u.username"
            rows = connection.execute(sql, tuple(params)).fetchall()
        return [{"membership_id": row["membership_id"], "user_id": row["user_id"],
                 "username": row["username"], "display_name": row["display_name"],
                 "farm": row["farm"], "plot": row["plot"], "role": row["role"],
                 "granted_at": row["granted_at"], "granted_by": row["granted_by"],
                 "revoked_at": row["revoked_at"],
                 "deactivated_at": row["deactivated_at"]} for row in rows]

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
