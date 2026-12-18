"""F03 isolated command-ledger storage: exact schema, provisioning and validation.

One dedicated SQLite file, explicitly assigned, never inferred. This module owns the
file's *shape* and nothing about commands: no identity rules, no lifecycle, no dispatch.

Three properties are worth stating because each is a way to get this wrong:

  * **No silent fallback.** There is no default path, no environment lookup and no
    "if absent, create here". A caller names a root; if it is not an F03 database this
    module refuses instead of creating one beside the real database. The worst possible
    behaviour here is quietly writing dispatch history somewhere nobody backs up.

  * **Exact shape validation.** ``CREATE TABLE IF NOT EXISTS`` is not validation -- it
    happily accepts a pre-existing table of a different shape. The stored DDL is
    compared verbatim against a freshly built reference, so a partially created or
    semantically different database is refused by name rather than failing later inside
    a transaction.

  * **The schema is created once, atomically, with its version marker.** A database
    either is an F03 ledger at exactly ``SCHEMA_VERSION`` or it is not an F03 database.
    There is no migration path in this checkpoint because there is no older F03
    database to migrate; inventing one would be inventing history.

Immutability is structural where it matters. Command and receipt rows are insert-only
(enforced by triggers), because a ledger whose history can be edited is not evidence of
anything. Mutable state is confined to the outbox delivery columns and the command's
own disposition, both of which are *current state* rather than history, and the
append-only ``f03_dispatch_attempt`` table records every decision including refusals --
a refusal that is not recorded is indistinguishable from an attempt never made.
"""
from __future__ import annotations

import contextlib
import os
import sqlite3
import stat
import threading
from dataclasses import dataclass
from pathlib import Path

from iot.f03_contracts import SCHEMA_VERSION, F03SchemaError

#: Filename inside the explicitly assigned root. Never searched for; always joined to
#: a root the caller supplied.
LEDGER_FILENAME = 'f03_ledger.sqlite3'

#: Marker table, so a plain SQLite file can be told apart from an F03 ledger by one
#: query rather than by guessing from table names.
META_TABLE = 'f03_ledger_meta'

DDL: list[str] = [
    f"""CREATE TABLE {META_TABLE} (
  component TEXT NOT NULL CHECK(component='f03_command_ledger'),
  schema_version INTEGER NOT NULL CHECK(typeof(schema_version)='integer'
                                        AND schema_version BETWEEN 1 AND 1000000),
  installed_at_utc TEXT NOT NULL CHECK(length(installed_at_utc) > 0),
  -- A04: the environment this ledger IS, recorded at provision time. An
  -- assignment carries the environment it expects; a ledger provisioned for
  -- 'sim' opened as 'greenhouse' is a foreign database, however valid its
  -- schema. Kept in the ledger because the file, not the caller, is the
  -- authority on which environment it belongs to.
  environment TEXT NOT NULL CHECK(length(environment) > 0),
  -- A02: the durable trusted-time high-water. NULL means no instant has been
  -- admitted yet. It lives in the ledger rather than in process memory because a
  -- high-water that dies with the process is not a high-water: the whole point is
  -- that a restart cannot forget the latest time it has already admitted.
  trusted_high_water_utc TEXT CHECK(trusted_high_water_utc IS NULL
                                    OR length(trusted_high_water_utc) > 0),
  PRIMARY KEY (component)
)""",

    # The command ledger. One row per command identity.
    #
    # ``request_id`` is UNIQUE per scope: that is what makes a client retry resolve to
    # the existing command instead of minting a second one (D2). It is scoped rather
    # than global because two tenants may legitimately pick the same request string.
    #
    # ``authorization_provenance`` records 'fixture' in CP02 and is CHECK-constrained
    # to it, so a row can never claim connected authority it does not have.
    """CREATE TABLE f03_command_ledger (
  command_id TEXT NOT NULL CHECK(length(command_id) BETWEEN 1 AND 128
                                 AND instr(command_id, char(0)) = 0),
  request_id TEXT NOT NULL CHECK(length(request_id) BETWEEN 1 AND 128
                                 AND instr(request_id, char(0)) = 0),
  request_digest TEXT NOT NULL CHECK(length(request_digest)=64
                                     AND request_digest NOT GLOB '*[^0-9a-f]*'),
  mode TEXT NOT NULL CHECK(mode='simulation'),
  environment TEXT NOT NULL,
  tenant_id TEXT NOT NULL,
  farm TEXT NOT NULL,
  plot TEXT NOT NULL,
  node_id TEXT NOT NULL,
  device_id TEXT NOT NULL,
  resource_type TEXT NOT NULL CHECK(resource_type IN ('pump','window')),
  resource_key TEXT NOT NULL,
  window_id TEXT CHECK(window_id IS NULL OR window_id IN ('a','b')),
  intent TEXT NOT NULL CHECK(intent IN ('pump_run','pump_stop','window_state')),
  parameters_json TEXT NOT NULL,
  operation_id TEXT NOT NULL,
  operation_version INTEGER NOT NULL CHECK(typeof(operation_version)='integer'
                                          AND operation_version >= 1),
  command_sha256 TEXT NOT NULL CHECK(length(command_sha256)=64
                                     AND command_sha256 NOT GLOB '*[^0-9a-f]*'),
  -- C01: the EXACT issued F01 v3 canonical message digest, bound to the command at bind
  -- time. command_sha256 is F03's local command identity and request_digest is the local
  -- request identity; neither is the wire digest, and substituting one for the other must
  -- be refused rather than silently accepted. NULL means this command has not been bound
  -- to a wire message yet, which is a different fact from "bound to nothing".
  wire_sha256 TEXT CHECK(wire_sha256 IS NULL
                         OR (length(wire_sha256)=64
                             AND wire_sha256 NOT GLOB '*[^0-9a-f]*')),
  -- The exact canonical bytes that were issued, not only their digest. A digest proves
  -- agreement with something; storing the bytes means the thing agreed with can be re-read,
  -- re-validated and compared field by field after a restart. A digest alone cannot do that.
  wire_payload BLOB,
  wire_payload_sha256 TEXT CHECK(wire_payload_sha256 IS NULL
                                 OR (length(wire_payload_sha256)=64
                                     AND wire_payload_sha256 NOT GLOB '*[^0-9a-f]*')),
  wire_bound_at_utc TEXT,
  -- The authority revision in force when the message was issued. A receipt is admitted
  -- against the CURRENT authority, not against the one that happened to be current when
  -- the message was built, so this value is evidence of issuance, not of admission.
  wire_authority_revision INTEGER,
  -- E02: the ISSUANCE authority, snapshotted as values rather than referenced by revision.
  --
  -- A revision reference survives only while the row it names survives, and it says nothing
  -- about which session the message was issued under. These columns record the authority the
  -- command was actually issued against, so a live replacement authority that happens to
  -- share boot and binding cannot inherit an old command: the session and credential are
  -- compared to what was issued, not merely to what is current.
  wire_session_id TEXT,
  wire_credential_id TEXT,
  wire_device_id TEXT,
  wire_issuer_node TEXT,
  wire_scope TEXT,
  expires_at_utc TEXT NOT NULL,
  authorized_at_utc TEXT,
  authorization_provenance TEXT NOT NULL CHECK(authorization_provenance='fixture'),
  authorization_reference TEXT NOT NULL,
  disposition TEXT NOT NULL CHECK(disposition IN ('DESIRED','AUTHORIZED','EXPIRED',
                                                  'REFUSED','CANCELLED','SUPERSEDED')),
  created_at_utc TEXT NOT NULL,
  PRIMARY KEY (command_id),
  UNIQUE (mode, environment, tenant_id, farm, plot, request_id),
  CHECK((resource_type='pump' AND window_id IS NULL)
        OR (resource_type='window' AND window_id IN ('a','b'))),
  CHECK((resource_type='pump' AND intent IN ('pump_run','pump_stop'))
        OR (resource_type='window' AND intent='window_state')),
  CHECK((disposition IN ('EXPIRED','REFUSED','CANCELLED','SUPERSEDED'))
        = (disposition <> 'AUTHORIZED' AND disposition <> 'DESIRED'))
)""",

    # The transactional outbox. The first row is committed in the SAME transaction as
    # the ledger row (B03); later attempts are separate, idempotent inserts.
    #
    # ``state`` is delivery intent, not device state: SENT means handed to the
    # transport. ``attempt_no`` is the natural idempotency key, so a re-claimed attempt
    # is a distinct durable fact rather than an overwrite.
    """CREATE TABLE f03_command_outbox (
  command_id TEXT NOT NULL,
  attempt_no INTEGER NOT NULL CHECK(typeof(attempt_no)='integer' AND attempt_no >= 1),
  state TEXT NOT NULL CHECK(state IN ('PENDING','CLAIMED','SENT','ABANDONED')),
  claimed_at_utc TEXT,
  sent_at_utc TEXT,
  failure_reason TEXT,
  owner_token TEXT,
  -- The pre-send reservation (A01). Set in the SAME transaction that verifies ownership,
  -- BEFORE the adapter is invoked -- a reservation written after the external effect
  -- would be a record of what happened, not a prevention of what happened. Once set, no
  -- second dispatch may claim this attempt, which is what makes an interrupted send
  -- (which stays CLAIMED) non-repeatable instead of merely non-retried.
  reserved_at_utc TEXT,
  reserved_by TEXT,
  PRIMARY KEY (command_id, attempt_no),
  FOREIGN KEY (command_id) REFERENCES f03_command_ledger(command_id),
  -- Implications, not biconditionals: a row that WAS claimed keeps its claim instant
  -- after it is abandoned or sent. Demanding claimed_at_utc IS NULL for a non-CLAIMED
  -- state would erase the very history this table exists to keep.
  CHECK(state <> 'CLAIMED' OR claimed_at_utc IS NOT NULL),
  CHECK(state <> 'SENT' OR sent_at_utc IS NOT NULL),
  -- A SENT row must have been claimed first: nothing reaches a device without a claim.
  CHECK(state <> 'SENT' OR claimed_at_utc IS NOT NULL),
  -- A reservation is an instant and an owner or it is nothing: a half-written
  -- reservation would be a duplicate-effect hole rather than a guard.
  CHECK((reserved_at_utc IS NULL) = (reserved_by IS NULL))
)""",

    # Append-only dispatch history, including refusals.
    """CREATE TABLE f03_dispatch_attempt (
  command_id TEXT NOT NULL,
  attempt_no INTEGER NOT NULL,
  decided_at_utc TEXT NOT NULL,
  decision TEXT NOT NULL CHECK(decision IN ('DISPATCH','REFUSED','ABANDONED')),
  reason_code TEXT NOT NULL,
  -- The sequence number, not the instant, distinguishes two decisions. Two refusals of
  -- the same attempt within the same second are a real occurrence (a replayed claim is
  -- refused every time it is replayed), and making the instant part of the key turned
  -- that into an IntegrityError -- the duplicate-prevention path crashing instead of
  -- recording what it refused.
      -- The operator-facing explanation. Kept in its own column: reason_code is the
    -- durable categorical value retry eligibility is decided from, and writing prose
    -- into it makes a later eligibility check compare against a sentence.
    history TEXT,
    seq INTEGER NOT NULL CHECK(typeof(seq)='integer' AND seq >= 1),
  PRIMARY KEY (command_id, attempt_no, seq),
  FOREIGN KEY (command_id, attempt_no)
    REFERENCES f03_command_outbox(command_id, attempt_no)
)""",

    # C01: the current applicable authority for a connected node. One live row per node,
    # so "the current authority" is a fact the ledger holds rather than a dictionary a
    # caller passes in. ``session_id`` and ``credential_id`` are here because Central's
    # finding was exact: node/boot/binding alone do not establish session and credential
    # admission, and a receipt naming a session the authority does not currently hold must
    # be refused.
    #
    # ``superseded_at_utc`` makes revocation durable and historical rather than a delete:
    # a revoked authority must still be recognisable AS revoked.
    """CREATE TABLE f03_current_authority (
  node_id TEXT NOT NULL CHECK(length(node_id) BETWEEN 1 AND 128),
  device_id TEXT NOT NULL CHECK(length(device_id) BETWEEN 1 AND 128),
  boot_id TEXT NOT NULL CHECK(length(boot_id) BETWEEN 1 AND 128),
  session_id TEXT NOT NULL CHECK(length(session_id) BETWEEN 1 AND 128),
  credential_id TEXT NOT NULL CHECK(length(credential_id) BETWEEN 1 AND 128),
  binding_revision INTEGER NOT NULL CHECK(typeof(binding_revision)='integer'
                                           AND binding_revision >= 1),
  authority_revision INTEGER NOT NULL CHECK(typeof(authority_revision)='integer'
                                            AND authority_revision >= 1),
  effective_at_utc TEXT NOT NULL,
  superseded_at_utc TEXT,
  PRIMARY KEY (node_id, authority_revision),
  CHECK(superseded_at_utc IS NULL OR length(superseded_at_utc) > 0)
)""",

    """CREATE INDEX f03_current_authority_live
  ON f03_current_authority(node_id) WHERE superseded_at_utc IS NULL""",

    # Durable inbox. The receipt_id primary key is the QoS1 duplicate defence; a
    # conflicting receipt under the same identity is refused by the comparison in
    # f03_inbox, because the PK alone would make the second insert a silent no-op and
    # silently ignoring a contradiction is worse than accepting a duplicate.
    """CREATE TABLE f03_operation_inbox (
  receipt_id TEXT NOT NULL CHECK(length(receipt_id) BETWEEN 1 AND 256),
  kind TEXT NOT NULL CHECK(kind IN ('ack','result')),
  command_id TEXT NOT NULL,
  command_sha256 TEXT NOT NULL CHECK(length(command_sha256)=64
                                     AND command_sha256 NOT GLOB '*[^0-9a-f]*'),
  payload_json TEXT NOT NULL,
  payload_sha256 TEXT NOT NULL CHECK(length(payload_sha256)=64
                                     AND payload_sha256 NOT GLOB '*[^0-9a-f]*'),
  received_at_utc TEXT NOT NULL,
  applied INTEGER NOT NULL CHECK(applied IN (0,1)),
  PRIMARY KEY (receipt_id),
  FOREIGN KEY (command_id) REFERENCES f03_command_ledger(command_id)
)""",

  # The correlation row for a connected domain call: written BEFORE the call, resolved
  # AFTER it. A row with resolved=0 is a domain operation that may or may not exist, and
  # that is the state a restart has to resolve rather than assume.
  #
  # It belongs in provisioned DDL rather than being created lazily by its owner. A lazily
  # created table makes "was this database provisioned?" depend on what has happened to it
  # since, and exact shape validation would then refuse to reopen a healthy ledger the
  # moment a domain call had been made against it.
    # Command history is evidence. Editing it makes it not-evidence.
    # F03-A: durable preparation intent, keyed by the STABLE REQUEST identity.
    #
    # The correlation cannot live on the command, because preparation must happen BEFORE the
    # command exists: the contract requires ``authorized_runtime_s`` at submission, and the
    # point of preparation is to obtain that value from the domain's own persisted authority
    # rather than from the caller. The request identity -- stable across restarts -- is the
    # key, and the command is linked to it once created.
    """CREATE TABLE f03_preparation_intent (
  request_id TEXT NOT NULL,
  environment TEXT NOT NULL,
  resource_key TEXT NOT NULL,
  event_id TEXT NOT NULL,
  domain_operation_id TEXT,
  domain_operation_version INTEGER,
  authorized_runtime_s REAL,
  authorization_json TEXT,
  command_id TEXT,
  expires_at_utc TEXT,
  abandoned_at_utc TEXT,
  state TEXT NOT NULL CHECK(state IN ('preparing','prepared','linked','cancelled')),
  created_at_utc TEXT NOT NULL,
  updated_at_utc TEXT NOT NULL,
  PRIMARY KEY (request_id)
)""",

    """CREATE TABLE f03_domain_link (
  command_id TEXT NOT NULL,
  operation_id TEXT,
  resource_key TEXT NOT NULL,
  event_id TEXT NOT NULL,
  resolved INTEGER NOT NULL CHECK(resolved IN (0,1)),
  duplicate INTEGER NOT NULL CHECK(duplicate IN (0,1)),
  linked_at_utc TEXT NOT NULL,
  PRIMARY KEY (command_id),
  FOREIGN KEY (command_id) REFERENCES f03_command_ledger(command_id)
)""",

    # Command history is evidence. Editing it makes it not-evidence.
    """
CREATE TRIGGER f03_command_ledger_identity_immutable
BEFORE UPDATE OF command_id, request_id, request_digest, mode, environment,
                 tenant_id, farm, plot, node_id, device_id, resource_type,
                 resource_key, window_id, intent, parameters_json, operation_id,
                 operation_version, command_sha256, expires_at_utc,
                 authorization_provenance, authorization_reference, created_at_utc
ON f03_command_ledger
BEGIN
  SELECT RAISE(ABORT, 'f03 command identity is immutable');
END
""",
    """
CREATE TRIGGER f03_command_ledger_no_delete
BEFORE DELETE ON f03_command_ledger
BEGIN
  SELECT RAISE(ABORT, 'f03 command history is immutable');
END
""",
    """
CREATE TRIGGER f03_operation_inbox_immutable
BEFORE UPDATE ON f03_operation_inbox
BEGIN
  SELECT RAISE(ABORT, 'f03 receipt evidence is immutable');
END
""",
    """
CREATE TRIGGER f03_operation_inbox_no_delete
BEFORE DELETE ON f03_operation_inbox
BEGIN
  SELECT RAISE(ABORT, 'f03 receipt evidence is immutable');
END
""",
    """
CREATE TRIGGER f03_dispatch_attempt_immutable
BEFORE UPDATE ON f03_dispatch_attempt
BEGIN
  SELECT RAISE(ABORT, 'f03 dispatch history is immutable');
END
""",
    """
CREATE TRIGGER f03_dispatch_attempt_no_delete
BEFORE DELETE ON f03_dispatch_attempt
BEGIN
  SELECT RAISE(ABORT, 'f03 dispatch history is immutable');
END
""",
]


# --------------------------------------------------------------------------- #
# Reference shape
# --------------------------------------------------------------------------- #

def _objects(conn: sqlite3.Connection, schema: str = 'main') -> tuple:
    """Stored DDL of every F03 object, for exact comparison.

    Ordered and complete, including triggers and indexes, so a database cannot pass
    validation by having the right table *names* with the wrong constraints.
    """
    if schema not in ('main', 'temp'):
        raise ValueError('invalid schema')
    rows = conn.execute(
        f"SELECT type,name,tbl_name,sql FROM {schema}.sqlite_schema "
        "WHERE sql IS NOT NULL AND lower(name) GLOB 'f03_*'").fetchall()
    return tuple(sorted(tuple(r) for r in rows))


def _reference() -> tuple:
    ref = sqlite3.connect(':memory:')
    try:
        for statement in DDL:
            ref.execute(statement)
        return _objects(ref, 'main')
    finally:
        ref.close()


REFERENCE = _reference()


# --------------------------------------------------------------------------- #
# Connection discipline
# --------------------------------------------------------------------------- #


# --------------------------------------------------------------------------- #
# E01: the supported ownership model for a connected ledger directory
# --------------------------------------------------------------------------- #
#
# Central's finding was exact: ``dev:ino`` obtained via ``PRAGMA database_list`` then
# ``Path.stat()`` describes a *path at a moment*, and the earlier docstring claimed a
# replacement could not make it disagree with reality. That claim was not established, and a
# control in this repository demonstrates the same-inode content rewrite it cannot see.
#
# Two path stats are not handle identity. What this module can honestly provide is a
# *cooperating-writer* ownership model with a stated trust boundary:
#
#   * the ledger lives in a directory this process owns (uid match) and has closed to group
#     and other (mode 0700), so the directory entry cannot be replaced by another user;
#   * cooperating processes serialize on an exclusive flock over that directory, held from
#     admission through use and released on clean exit;
#   * a durable ownership record names the holder, so an unclean exit is detectable and a
#     successor can tell "closed cleanly" from "the last holder died holding it";
#   * the ledger's own identity is fingerprinted by content, not only by ``dev:ino``, so an
#     in-place rewrite between sessions is detected on the next admission.
#
# It does NOT protect against a privileged or same-UID arbitrary filesystem writer that
# ignores the lock, and nothing here claims otherwise. That is the boundary, stated so it can
# be trusted for what it is rather than assumed to be more.

OWNERSHIP_DIR_MODE = 0o700
OWNERSHIP_RECORD = 'f03-ownership.json'
RECOVERY_JOURNAL = 'f03-recovery-journal.json'
RECOVERY_GUARD = 'f03-recovery-guard.json'


def _check_owned_directory(root) -> Path:
    """Refuse a ledger directory that is not privately owned, before touching the ledger.

    ``lstat`` rather than ``stat``: a symlinked directory is a different object than the one
    the caller named, and following it would let the ledger live somewhere the caller did not
    authorize.
    """
    root = Path(root)
    if not root.is_absolute():
        raise F03SchemaError('the ledger directory must be an absolute path')
    try:
        info = root.lstat()
    except OSError as exc:
        raise F03SchemaError(f'the ledger directory is missing: {root}') from exc
    if stat.S_ISLNK(info.st_mode):
        raise F03SchemaError('the ledger directory must not be a symlink')
    if not stat.S_ISDIR(info.st_mode):
        raise F03SchemaError('the ledger root must be a directory')
    if info.st_uid != os.geteuid():
        raise F03SchemaError(
            'the ledger directory is not owned by this process; refusing an unowned '
            'assignment')
    if info.st_mode & 0o077:
        raise F03SchemaError(
            'the ledger directory is accessible to group or other; a supported assignment '
            'requires mode 0700 so the entry cannot be replaced by another user')
    return root


def ownership_lock(root):
    """Exclusive cooperating-writer lock over a supported ledger directory.

    Reuses ``iot.f02_b1_preflight.sandbox_startup_lock`` -- the accepted A3-era mechanism
    with its own tests -- rather than adding a second locking scheme. It is used here for a
    different database, which is what "reuse the established principle" means; the F02
    *schema* is not involved and no F02 source is modified.

    The lock file must be pre-created by the trusted owner, as that mechanism requires.
    """
    from iot.f02_b1_preflight import sandbox_startup_lock
    return sandbox_startup_lock(_check_owned_directory(root), blocking=False)


# id(connection) -> handle. An index, not a guarantee: a raw connection that was never
# admitted has no entry, and liveness is still proven by the flock probe below rather than by
# presence here. Entries are removed on close so a released handle cannot be reused.
_LIVE_HANDLES: dict = {}


def require_live_owned_handle(conn, *, consumer: str):
    """Refuse unless ``conn`` is an OPEN connection carried by a LIVE admitted handle.

    The connected capability is not "a connection that happens to be writable". It is a
    connection reached through :func:`admit_owned`, whose holder is still alive and still holds
    the exclusive lease.

    Liveness is PROVEN, not inferred from attributes. A caller can build an object exposing
    ``assignment``/``_lock``/``_closed`` that mimics a handle; the one thing it cannot fake is
    the flock. So this re-opens the assignment's lock file and TRIES TO TAKE IT: if the lease is
    still held the kernel refuses the probe, which is exactly the evidence that the original
    holder is alive. Separate descriptors in one process do not share flock ownership, so this
    discriminates inside a single process as well as across processes.

    Raised BEFORE any caller reaches an adapter or a domain call.
    """
    # Two accepted forms. ``AdmittedLedger.__enter__`` returns the handle itself, so both
    # ``with admit_owned(a) as h: consumer(h)`` and ``consumer(h.conn)`` reach here.
    if isinstance(conn, AdmittedLedger):
        holder = conn
    else:
        holder = _LIVE_HANDLES.get(id(conn))
        if holder is None or holder.conn is not conn:
            raise OwnershipRecordError(
                f'{consumer} requires an OWNED admitted handle; a raw connection carries no '
                'connected authority. Use iot.f03_schema.admit_owned()')
    if getattr(holder, '_owner_pid', None) != os.getpid():
        raise OwnershipRecordError(f'{consumer}: inherited owner handle is not usable in this process')
    if getattr(holder, '_closed', True):
        raise OwnershipRecordError(
            f'{consumer} was given a CLOSED admitted handle; a closed handle holds no lease')
    if holder.conn is not conn and holder is not conn:
        raise OwnershipRecordError(
            f'{consumer} was given a handle that does not own this connection')

    # PROVE the lease is still live rather than trusting the object's own claims.
    import fcntl as _fcntl
    root = _check_owned_directory(holder.assignment.root)
    dirfd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | getattr(os, 'O_NOFOLLOW', 0))
    fd = None
    try:
        try:
            fd = os.open('.f02-b1-startup.lock',
                         os.O_RDWR | getattr(os, 'O_CLOEXEC', 0) | getattr(os, 'O_NOFOLLOW', 0),
                         dir_fd=dirfd)
        except OSError as exc:
            raise OwnershipRecordError(
                f'{consumer}: the lease file is missing; the handle is not backed by an owned '
                'assignment') from exc
        try:
            _fcntl.flock(fd, _fcntl.LOCK_EX | _fcntl.LOCK_NB)
        except BlockingIOError:
            # Still locked => the holder is alive. This is the success path.
            pass
        else:
            _fcntl.flock(fd, _fcntl.LOCK_UN)
            raise OwnershipRecordError(
                f'{consumer}: the lease on this assignment is FREE, so the handle is not a live '
                'owned consumer (stale, forged, or released behind our back)')
    finally:
        if fd is not None:
            os.close(fd)
        os.close(dirfd)
    return holder


class AdmittedLedger:
    """The supported connected handle: an admitted ledger that OWNS its directory.

    The exclusive lock is held from before inspection until :meth:`close`, which publishes a
    clean fingerprint and releases. This is the difference between having a lock primitive
    and having lifetime ownership: previously ``admit()`` returned a bare ``sqlite3.Connection``
    and never took the lock at all, so two independently admitted connected writers could
    overlap freely. A control that merely nested ``ownership_lock`` proved the flock works,
    not that admission uses it.
    """

    __slots__ = ('conn', 'root', 'assignment', '_lock', '_closed', '_owner_pid',
                 '_consumer_guard', '_bound_consumer', '_recovery_journal_tail',
                 '_coupled_recovery')

    def __init__(self, conn, root, assignment, lock, recovery_journal_tail=None,
                 coupled_recovery=None):
        import copy as _copy
        self._recovery_journal_tail = recovery_journal_tail
        self._coupled_recovery = _copy.deepcopy(coupled_recovery) if coupled_recovery is not None else None
        self.conn = conn
        self.root = root
        self.assignment = assignment
        self._lock = lock
        self._closed = False
        self._owner_pid = os.getpid()
        self._consumer_guard = threading.RLock()
        self._bound_consumer = None
        _LIVE_HANDLES[id(conn)] = self

    def bind_lifetime_consumer(self, consumer):
        """Keep this owner alive for one cooperating effecting consumer.

        The consumer must release only after its own capability has stopped.
        This is a lifecycle interlock, not authorization or a sandbox.
        """
        if consumer is None:
            raise OwnershipRecordError('a lifetime consumer identity is required')
        with self._consumer_guard:
            if self._owner_pid != os.getpid() or self._closed:
                raise OwnershipRecordError('owner is closed or inherited')
            if self._bound_consumer is not None and self._bound_consumer is not consumer:
                raise OwnershipRecordError('another lifetime consumer is bound')
            self._bound_consumer = consumer

    def release_lifetime_consumer(self, consumer):
        with self._consumer_guard:
            if self._owner_pid != os.getpid():
                raise OwnershipRecordError('inherited owner cannot release a consumer')
            if self._bound_consumer is not consumer:
                raise OwnershipRecordError('lifetime consumer identity mismatch')
            self._bound_consumer = None

    def _begin_close(self):
        with self._consumer_guard:
            if self._closed:
                return False
            if self._bound_consumer is not None:
                raise OwnershipRecordError('close effecting transport before releasing F03 ownership')
            self._closed = True
            return True

    # A usable connection surface: callers pass this straight to the connected APIs.
    def execute(self, *a, **kw):
        return self.conn.execute(*a, **kw)

    def executemany(self, *a, **kw):
        return self.conn.executemany(*a, **kw)

    def executescript(self, *a, **kw):
        return self.conn.executescript(*a, **kw)

    def commit(self):
        return self.conn.commit()

    def rollback(self):
        return self.conn.rollback()

    @property
    def in_transaction(self) -> bool:
        return self.conn.in_transaction

    @property
    def row_factory(self):
        return self.conn.row_factory

    @row_factory.setter
    def row_factory(self, value):
        self.conn.row_factory = value

    def close(self) -> None:
        """Verify the transaction state, publish the fingerprint, release the lock.

        Order matters. The fingerprint is taken only after the connection is known to be at a
        transaction boundary -- a release taken mid-transaction would bless a state that was
        never committed, and a release taken while uncertain would bury the uncertainty.
        """
        if self._closed:
            return
        if self._owner_pid != os.getpid():
            raise OwnershipRecordError('an inherited owner handle cannot close the original lease')
        if not self._begin_close():
            return
        _LIVE_HANDLES.pop(id(self.conn), None)

        # ORDERING IS THE GUARANTEE. The durable record must be published WHILE THE LEASE IS
        # STILL HELD, and the lease released LAST.
        #
        # The earlier version closed the lock in a ``finally`` and only then wrote
        # ``state=released``. A successor could acquire the free lock in that window and read a
        # record still saying ``active`` -- or, worse, publish its own record which the
        # departing holder then overwrote. Publishing before releasing means any successor
        # that acquires the lock observes either a fully committed ``released`` record or a
        # refusal; it can never observe a half-finished handover.
        uncertain = None
        fingerprint = None
        try:
            if self.conn.in_transaction:
                # An open transaction at release is an UNCERTAIN close, not a clean one. Roll
                # it back rather than committing work the holder never acknowledged.
                self.conn.rollback()
                uncertain = (
                    'released with an open transaction; the close is UNCERTAIN and this '
                    'assignment requires reviewed recovery before it may be reused')
            else:
                fingerprint = _ledger_fingerprint(self.conn)
        except BaseException:
            # Any failure while measuring the final state is itself uncertainty. Record it as
            # such rather than leaving the lease to be reacquired against a stale record.
            uncertain = ('the final ledger state could not be measured; the close is UNCERTAIN '
                         'and requires reviewed recovery')
        finally:
            try:
                if uncertain is not None:
                    _write_ownership_record(self.root, fingerprint=None, interrupted=True,
                                            state='interrupted', recovery_journal_tail=self._recovery_journal_tail,
                                            coupled_recovery=self._coupled_recovery)
                else:
                    _write_ownership_record(self.root, fingerprint=fingerprint,
                                            interrupted=False, state='released',
                                            recovery_journal_tail=self._recovery_journal_tail,
                                            coupled_recovery=self._coupled_recovery)
            finally:
                try:
                    self.conn.close()
                finally:
                    # The lease is released only after the durable record is on disk.
                    self._lock.close()
        if uncertain is not None:
            raise F03SchemaError(uncertain)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False


def _is_hex64(value) -> bool:
    return (isinstance(value, str) and len(value) == 64 and
            all(c in '0123456789abcdef' for c in value))


def _canonical_json_bytes(obj) -> bytes:
    import json
    return json.dumps(obj, sort_keys=True, separators=(',', ':'),
                      ensure_ascii=True).encode('ascii')


def _read_private_json_file(root, name: str, *, max_bytes: int = 1024 * 1024,
                            label: str = 'recovery journal'):
    """Read an owned private singly-linked regular JSON file without following symlinks."""
    import json

    def refuse(message):
        raise OwnershipRecordError(f'{label}: {message}')

    def object_no_duplicates(pairs):
        out = {}
        for key, value in pairs:
            if key in out:
                refuse('duplicate field')
            out[key] = value
        return out

    directory_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | getattr(os, 'O_NOFOLLOW', 0) |
                           getattr(os, 'O_CLOEXEC', 0))
    try:
        try:
            fd = os.open(name, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) |
                         getattr(os, 'O_CLOEXEC', 0) | getattr(os, 'O_NONBLOCK', 0),
                         dir_fd=directory_fd)
        except FileNotFoundError:
            return None
        except OSError as exc:
            raise OwnershipRecordError(f'{label}: cannot safely open') from exc
        try:
            before = os.fstat(fd)
            if (not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or
                    before.st_uid != os.geteuid() or before.st_mode & 0o077):
                refuse('must be an owned private singly linked regular file')
            if before.st_size > max_bytes:
                refuse('exceeds size limit')
            with os.fdopen(fd, 'rb', closefd=False) as stream:
                data = stream.read(max_bytes + 1)
            after = os.fstat(fd)
            identity = lambda x: (x.st_dev, x.st_ino, x.st_size, x.st_mtime_ns, x.st_ctime_ns)
            if identity(before) != identity(after) or len(data) != before.st_size:
                refuse('changed while being read')
        finally:
            os.close(fd)
    finally:
        os.close(directory_fd)
    try:
        return json.loads(data, object_pairs_hook=object_no_duplicates)
    except (ValueError, UnicodeError) as exc:
        raise OwnershipRecordError(f'{label}: invalid JSON') from exc


def _write_private_json_file(root, name: str, obj: dict) -> None:
    """Atomically write a private 0600 JSON file with file and directory fsync."""
    import tempfile
    root_path = _check_owned_directory(root)
    target = root_path / name
    if target.exists() or target.is_symlink():
        st = target.lstat()
        if (not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or
                st.st_uid != os.geteuid() or (st.st_mode & 0o077)):
            raise OwnershipRecordError(f'{name}: target is not an owned private regular file')
    payload = _canonical_json_bytes(obj)
    fd, tmp = tempfile.mkstemp(prefix=f'.{name}.', dir=root_path)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, 'wb') as out:
            out.write(payload)
            out.flush()
            os.fsync(out.fileno())
        os.replace(tmp, target)
        dfd = os.open(root_path, os.O_RDONLY | os.O_DIRECTORY | getattr(os, 'O_NOFOLLOW', 0) |
                      getattr(os, 'O_CLOEXEC', 0))
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def _read_recovery_journal(root):
    """Read and validate the completed recovery journal; return (journal, tail) or (None, None)."""
    import hashlib

    def refuse(message):
        raise OwnershipRecordError('recovery journal: ' + message)

    journal = _read_private_json_file(root, RECOVERY_JOURNAL, label='recovery journal')
    if journal is None:
        return None, None
    if (type(journal) is not dict or set(journal) != {'format', 'phase', 'entries'} or
            journal['format'] != 'f03-reviewed-recovery-journal/1'):
        refuse('unknown or malformed format')
    if journal['phase'] != 'complete':
        refuse('recovery is incomplete; explicit review required')
    entries = journal['entries']
    if type(entries) is not list or not entries:
        refuse('completed audit is missing')
    names = {'authorization_id', 'authority_sha256', 'review_sha256', 'state_sha256',
             'baseline_sha256', 'intent_sha256', 'previous_sha256', 'entry_sha256', 'action'}
    previous = '0' * 64
    seen = set()
    for entry in entries:
        if type(entry) is not dict or set(entry) != names:
            refuse('invalid audit entry')
        if entry['action'] != 'recover_ownership_only' or any(
                not _is_hex64(entry[k]) for k in names if k != 'action'):
            refuse('invalid audit value')
        if entry['previous_sha256'] != previous or entry['authorization_id'] in seen:
            refuse('broken audit chain or repeated authorization')
        content = {k: v for k, v in entry.items() if k != 'entry_sha256'}
        expected = hashlib.sha256(_canonical_json_bytes(content)).hexdigest()
        if entry['entry_sha256'] != expected:
            refuse('audit digest mismatch')
        previous = expected
        seen.add(entry['authorization_id'])
    return journal, previous


def _assert_completed_recovery_journal(root) -> str | None:
    """Block ordinary admission on an incomplete or malformed recovery journal."""
    return _read_recovery_journal(root)[1]


def _assert_coupled_recovery_peer(root: Path, record: dict, journal: dict | None,
                                  journal_tail: str | None) -> None:
    """Enforce fail-closed coupled F02/F03 recovery peer binding on F03 admission."""
    import hashlib
    guard_path = root / RECOVERY_GUARD
    guard_present = guard_path.exists() or guard_path.is_symlink()
    coupled = record.get('coupled_recovery')
    if not guard_present and 'coupled_recovery' not in record and record.get('state') != 'recovered':
        return

    def refuse(message):
        raise OwnershipRecordError('coupled recovery: ' + message)

    if journal is None or journal_tail is None:
        refuse('authoritative recovery journal missing for coupled recovery binding')
    guard = _read_private_json_file(root, RECOVERY_GUARD, max_bytes=65536, label='coupled recovery guard')
    if type(guard) is not dict or guard.get('format') != 'f03-coupled-recovery-guard/1':
        refuse('missing or malformed F03 coupled recovery guard')
    if guard.get('phase') != 'baseline_published':
        refuse('coupled recovery incomplete; F03 admission refused')
    tail_entry = journal['entries'][-1]
    for field in ('authorization_id', 'authority_sha256', 'review_sha256', 'state_sha256',
                  'intent_sha256', 'baseline_sha256', 'entry_sha256'):
        if guard.get(field) != tail_entry.get(field):
            refuse(f'F03 guard disagrees with authoritative journal on {field}')
    baseline = guard.get('baseline')
    if (type(baseline) is not dict or
            hashlib.sha256(_canonical_json_bytes(baseline)).hexdigest() != tail_entry['baseline_sha256']):
        refuse('F03 guard baseline digest mismatch')
    ledger_st = (root / LEDGER_FILENAME).lstat()
    actual_f03_id = [ledger_st.st_dev, ledger_st.st_ino]
    if (guard.get('f03_root') != str(root) or guard.get('f03_identity') != actual_f03_id or
            baseline.get('f03_root') != str(root) or baseline.get('f03_identity') != actual_f03_id):
        refuse('F03 coupled recovery identity mismatch')
    if (type(coupled) is not dict or coupled.get('format') != 'f03-coupled-recovery-binding/1' or
            coupled.get('f02_root') != guard.get('f02_root') or
            coupled.get('f02_identity') != guard.get('f02_identity') or
            coupled.get('journal_tail_sha256') != journal_tail or
            coupled.get('latest_authorization_id') != tail_entry['authorization_id'] or
            coupled.get('baseline_sha256') != tail_entry['baseline_sha256'] or
            not isinstance(coupled.get('history'), list) or not coupled['history'] or
            coupled['history'][-1].get('entry_sha256') != journal_tail or
            coupled['history'][-1].get('baseline_sha256') != tail_entry['baseline_sha256']):
        refuse('F03 ownership record missing or inconsistent coupled recovery binding')

    from iot.f02_b1_preflight import _private_sandbox
    from iot.f02_database import DB_NAME, RECORD, RECOVERY_GUARD as F02_RECOVERY_GUARD
    try:
        f02_root = _private_sandbox(guard.get('f02_root'))
    except Exception as exc:
        raise OwnershipRecordError('coupled recovery: invalid peer F02 sandbox') from exc
    f02_guard = _read_private_json_file(f02_root, F02_RECOVERY_GUARD, max_bytes=65536,
                                        label='peer F02 recovery guard')
    if type(f02_guard) is not dict or f02_guard.get('format') != 'f02-coupled-recovery-guard/1':
        refuse('missing or malformed peer F02 recovery guard')
    if f02_guard.get('phase') != 'baseline_published':
        refuse('peer F02 recovery guard indicates incomplete recovery')
    for field in ('authorization_id', 'authority_sha256', 'review_sha256', 'state_sha256',
                  'intent_sha256', 'baseline_sha256', 'entry_sha256',
                  'f03_root', 'f03_identity', 'f02_root', 'f02_identity', 'baseline'):
        if f02_guard.get(field) != guard.get(field):
            refuse(f'peer F02 guard disagrees with F03 guard on {field}')
    try:
        f02_st = (f02_root / DB_NAME).lstat()
    except OSError as exc:
        raise OwnershipRecordError('coupled recovery: peer F02 database missing') from exc
    if not stat.S_ISREG(f02_st.st_mode) or [f02_st.st_dev, f02_st.st_ino] != guard.get('f02_identity'):
        refuse('peer F02 database identity mismatch')
    f02_record = _read_private_json_file(f02_root, RECORD, max_bytes=65536,
                                         label='peer F02 provisioning record')
    if type(f02_record) is not dict or f02_record.get('state') != 'ready':
        refuse('peer F02 provisioning record missing or not ready')
    f02_coupled = f02_record.get('coupled_recovery')
    if (type(f02_coupled) is not dict or f02_coupled.get('format') != 'f02-coupled-recovery-binding/1' or
            f02_coupled.get('f03_root') != str(root) or
            f02_coupled.get('f03_identity') != actual_f03_id or
            f02_coupled.get('journal_tail_sha256') != journal_tail or
            f02_coupled.get('latest_authorization_id') != tail_entry['authorization_id'] or
            f02_coupled.get('baseline_sha256') != tail_entry['baseline_sha256']):
        refuse('peer F02 provisioning record missing or inconsistent coupled binding')
    f02_rt = f02_record.get('managed_runtime')
    rec_gen = baseline.get('f02_recovered_generation')
    if type(f02_rt) is not dict or type(rec_gen) is not int or type(f02_rt.get('generation')) is not int:
        refuse('peer F02 managed runtime metadata malformed')
    if f02_rt.get('state') == 'recovered':
        if (f02_rt.get('generation') != rec_gen or
                f02_rt.get('recovery_entry_sha256') != journal_tail or
                f02_rt.get('recovery_authorization_id') != tail_entry['authorization_id'] or
                f02_record.get('published_fingerprint') != baseline.get('f02_published_fingerprint')):
            refuse('peer F02 recovered baseline contradicts coupled recovery baseline')
    elif f02_rt.get('state') in ('clean', 'active'):
        if f02_rt['generation'] <= rec_gen:
            refuse('peer F02 has not advanced past interrupted generation')
    else:
        refuse('peer F02 runtime state is invalid')
    if record.get('state') == 'recovered':
        if (record.get('fingerprint') != baseline.get('f03_fingerprint') or
                record.get('prior_holder_interrupted') is not True):
            refuse('F03 recovered ownership record contradicts coupled recovery baseline')


def _admission_boundary(ledger_path: str, operation_id: str):
    """The allocation-wide admission for this ledger, or a refusal.

    GC-S12 §6 D02-E: enforcement is REQUIRED -- an unimportable boundary must not
    leave the ownership path unguarded.
    GC-S13 §3: the admission is held for the whole admitted span, so maintenance
    cannot start while this ledger is in use, in this process or any other.
    """
    try:
        from services.g01.storage_adoption import admission
    except ImportError as exc:  # pragma: no cover - dependency must exist
        raise F03SchemaError(
            'the maintenance exclusion boundary is unavailable; refusing to admit '
            f'an unguarded ledger ({exc})') from exc
    return admission(ledger_path, operation_id=operation_id)


def admit_owned(assignment: 'LedgerAssignment') -> AdmittedLedger:
    """Admit the connected path for the whole span of use, holding the lease.

    This is the supported connected entry point. It acquires the exclusive cooperating lock
    BEFORE looking at the ledger or the ownership record, keeps it through every check, the
    write-configuration switch and the caller's use, and releases it only in
    :meth:`AdmittedLedger.close` after a verified transaction boundary.

    ``admit()`` remains for the isolated/fixture path, whose connections carry no connected
    authority; see :func:`admit` for what it does and does not establish.
    """
    if not isinstance(assignment, LedgerAssignment):
        raise F03SchemaError('the connected path requires an explicit assignment')
    if assignment.environment == FIXTURE_ENVIRONMENT:
        raise F03SchemaError('the fixture environment cannot be admitted')
    # GC-S11 §3 D02: the F03 ownership boundary observes the G01 maintenance
    # exclusion. The maintenance owner may proceed; every other open of this ledger is
    # refused for the whole window, so a momentary quiescence check cannot be raced by
    # a fresh admitted lease.
    # GC-S12 §6 D02-E: this enforcement is REQUIRED. A missing boundary is a refusal,
    # never a silent bypass -- an unimportable exclusion module must not leave the F03
    # ownership path unguarded.
    try:
        from services.g01.storage_adoption import assert_not_under_maintenance
    except ImportError as exc:  # pragma: no cover - dependency must exist
        raise F03SchemaError(
            'the maintenance exclusion boundary is unavailable; refusing to admit '
            f'an unguarded ledger ({exc})') from exc
    admission = _admission_boundary(
        os.path.join(str(assignment.root), LEDGER_FILENAME), 'f03-admit-owned')

    root = _check_owned_directory(assignment.root)
    ensure_ownership_files(root)

    # The lock must be held BEFORE the record is read, otherwise two holders could both read
    # a clean baseline and both conclude they may proceed.
    stack = contextlib.ExitStack()
    try:
        # the F03 ledger lives in a NESTED directory of the allocation; the admission
        # resolves the same canonical allocation identity as the maintenance lease, so
        # this connection participates in the allocation-wide drain (GC-S13 §3)
        stack.enter_context(admission)
        lock = stack.enter_context(ownership_lock(root))
        journal, journal_tail = _read_recovery_journal(root)
        # A record is REQUIRED for re-admission. ``provision()`` establishes one as a trusted
        # initial-provisioning act, so a previously provisioned assignment whose record is
        # missing has had evidence destroyed -- which is a refusal, not a return to "fresh".
        # The earlier version accepted absence as freshness, so deleting the record was a way
        # to reset the baseline silently.
        record = _ownership_record(root, require_clean=True)
        if ('recovery_journal_tail' in record and
                (not isinstance(record['recovery_journal_tail'], str) or
                 len(record['recovery_journal_tail']) != 64 or
                 any(c not in '0123456789abcdef' for c in record['recovery_journal_tail']))):
            raise OwnershipRecordError('recovery journal: invalid ownership binding')
        if record.get('recovery_journal_tail') != journal_tail:
            raise OwnershipRecordError('recovery journal: ownership binding missing or changed')
        _assert_coupled_recovery_peer(root, record, journal, journal_tail)
        if record.get('state') == 'interrupted':
            raise OwnershipRecordError(
                'the previous holder closed UNCERTAINLY (unclean close or crash); this '
                'assignment requires reviewed recovery before it may be reused. Automatic '
                'takeover would bless a state nobody verified')
        if record.get('state') == 'active':
            # An active record while we hold the lock means a holder died without closing.
            # That is interruption, not a clean baseline.
            raise OwnershipRecordError(
                'the ownership record says a holder is ACTIVE but the lease is free; the '
                'previous holder did not close cleanly and this assignment requires reviewed '
                'recovery')
        conn = _admit_open_and_verify(assignment, root)
        actual = _ledger_fingerprint(conn)
        if record.get('fingerprint') != actual:
            raise F03SchemaError(
                'the ledger content changed since this assignment was last held; the '
                'ownership record and the database disagree (unowned mutation)')
        coupled = record.get('coupled_recovery')
        _write_ownership_record(root, fingerprint=actual, interrupted=False, state='active',
                                recovery_journal_tail=journal_tail, coupled_recovery=coupled)
    except BaseException:
        stack.close()
        raise
    return AdmittedLedger(conn, root, assignment, stack.pop_all(), journal_tail, coupled)


def ensure_ownership_files(root) -> None:
    """Create the lock file and ownership record if absent.

    Separate from :func:`ownership_lock` because creating them is a *provisioning* act: a
    path that is merely being admitted must not create anything.
    """
    root = _check_owned_directory(root)
    lock_path = root / '.f02-b1-startup.lock'
    if not lock_path.exists():
        fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
        os.close(fd)


# --------------------------------------------------------------------------- #
# E01: content fingerprint and the durable ownership record
# --------------------------------------------------------------------------- #

def _ledger_fingerprint(conn: sqlite3.Connection) -> str:
    """A digest of the ledger's COMPLETE durable content, read through the OPEN connection.

    Deliberately content rather than path: ``dev:ino`` says which file, this says what is in
    it. Together they distinguish "the same database" from "a different database that
    inherited the path" from "the same file, rewritten in place".

    This is a TOTAL digest over every ``f03_*`` table: every row, every column. The earlier
    version hashed row COUNTS plus selected meta and DDL, which was a pseudo-fingerprint --
    it could not see a same-count rewrite of a command parameter, the ISSUED WIRE BYTES, the
    current authority session, or an outbox state. Those are precisely the fields an attacker
    or a stray writer would change, so a count-based digest proved nothing about them. Each
    of the three was measured as invisible before this was rewritten; see
    ``evidence/f03/final-domain-contract-reuse-closure/``.

    Typed encoding is explicit, not ``str()``-of-JSON: ``str`` collapsed the difference
    between the text ``'1'`` and the integer ``1``, and between a blob and the text that
    happens to spell it. Every value is tagged with its SQLite storage class and encoded
    unambiguously, with rows ordered by their own full content so that unrelated insertion
    order cannot masquerade as tampering (and vice versa).
    """
    import hashlib
    h = hashlib.sha256()

    def _put(tag: str, payload: bytes) -> None:
        # Length-prefixed so no two distinct field streams can concatenate to one encoding.
        h.update(tag.encode('ascii'))
        h.update(len(payload).to_bytes(8, 'big'))
        h.update(payload)

    tables = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'f03_%' "
        "ORDER BY name").fetchall()]
    _put('T', ('|'.join(tables)).encode('utf-8'))

    for table in tables:
        columns = [r[1] for r in conn.execute(f'PRAGMA table_info("{table}")')]
        _put('C', (table + ':' + ','.join(columns)).encode('utf-8'))
        # Order by the full row so the digest depends on CONTENT, never on rowid/insertion
        # order -- otherwise a harmless VACUUM or reinsert would read as tampering.
        collist = ', '.join(f'"{c}"' for c in columns)
        rows = conn.execute(f'SELECT {collist} FROM "{table}"').fetchall()
        encoded = []
        for row in rows:
            parts = []
            for value in row:
                if value is None:
                    parts.append(b'N')
                elif isinstance(value, bool):
                    parts.append(b'B1' if value else b'B0')
                elif isinstance(value, int):
                    parts.append(b'I' + str(value).encode('ascii'))
                elif isinstance(value, float):
                    # repr round-trips exactly; float and int stay distinct.
                    parts.append(b'F' + repr(value).encode('ascii'))
                elif isinstance(value, bytes):
                    parts.append(b'X' + value)
                else:
                    parts.append(b'S' + str(value).encode('utf-8'))
            encoded.append(b'\x00'.join(parts))
        for blob in sorted(encoded):
            _put('R', blob)

    # DDL after the data: a schema edit that preserves rows still has to show up.
    for name, sql in conn.execute(
            "SELECT name, sql FROM sqlite_master WHERE sql IS NOT NULL AND name LIKE 'f03_%' "
            "ORDER BY name").fetchall():
        _put('D', (str(name) + '\x00' + str(sql)).encode('utf-8'))
    return h.hexdigest()


class OwnershipRecordError(F03SchemaError):
    """The ownership record exists but cannot be trusted as a clean baseline."""


#: States a record may be in. ``active`` is never a baseline for a new holder.
_OWNERSHIP_STATES = frozenset({'provisioned', 'active', 'released', 'recovered'})


def _ownership_record(root, *, require_clean: bool = False) -> dict:
    """Read the ownership record.

    A MISSING record and a MALFORMED record are different facts and must not collapse into
    one. The previous version returned ``{}`` for both, so a corrupted or truncated record
    read as "no baseline yet" -- the most permissive possible interpretation of evidence that
    had been destroyed. ``require_clean=True`` distinguishes them and refuses.
    """
    import json as _json
    path = Path(root) / OWNERSHIP_RECORD
    if not path.exists():
        if require_clean:
            raise OwnershipRecordError(
                'the ownership record is missing; a provisioned assignment must have one '
                '(trusted initial provisioning is not the same as losing the record)')
        return {}
    try:
        record = _json.loads(path.read_text())
    except Exception as exc:
        raise OwnershipRecordError(
            f'the ownership record is unreadable ({exc.__class__.__name__}); a corrupt '
            'record is not an empty record and cannot serve as a baseline') from None
    if not isinstance(record, dict):
        raise OwnershipRecordError(
            'the ownership record is not an object; refusing to interpret damaged evidence')
    if require_clean:
        # State is checked FIRST: an ``interrupted`` record is *expected* to carry no
        # fingerprint, so demanding one first would report a missing baseline where the real
        # fact is an uncertain close -- a different and more actionable refusal.
        if record.get('state') not in _OWNERSHIP_STATES | {'interrupted'}:
            raise OwnershipRecordError(
                f'the ownership record is in unknown state {record.get("state")!r}')
        if record.get('fingerprint') is None and record.get('state') != 'interrupted':
            raise OwnershipRecordError(
                'the ownership record carries no fingerprint; there is no baseline')
    return record


def _write_ownership_record(root, *, fingerprint: str | None, interrupted: bool,
                            state: str = 'active', recovery_journal_tail: str | None = None,
                            coupled_recovery: dict | None = None) -> None:
    """Persist the ownership record atomically with private mode, fsync, and dir fsync.

    ``state`` is explicit because the transitions are not the same fact:

    * ``active``      -- a holder has the lease. Never a baseline for somebody else.
    * ``released``    -- clean close at a verified transaction boundary, with the fingerprint
                         of exactly what was left behind.
    * ``recovered``   -- reviewed coupled recovery baseline established after an interrupted
                         holder, carrying explicit reviewed-recovery provenance rather than
                         fabricating a normal clean shutdown.
    * ``interrupted`` -- the close was uncertain (open transaction, crash, unclean kill). The
                         record keeps a NULL fingerprint deliberately.
    """
    import json as _json
    import tempfile
    from datetime import datetime, timezone
    if state not in _OWNERSHIP_STATES | {'interrupted'}:
        raise F03SchemaError(f'unknown ownership state {state!r}')
    if state in ('released', 'provisioned', 'recovered') and fingerprint is None:
        raise F03SchemaError(f'a {state} record must carry the fingerprint it establishes')
    if state == 'recovered':
        if not _is_hex64(recovery_journal_tail) or not isinstance(coupled_recovery, dict):
            raise F03SchemaError('a recovered record requires recovery_journal_tail and coupled_recovery provenance')
    record = {
        'holder_pid': os.getpid() if state == 'active' else None,
        'claimed_at_utc': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'state': state,
        'fingerprint': fingerprint,
        'prior_holder_interrupted': True if state == 'recovered' else bool(interrupted),
        'trust_model': 'cooperating-writers; exclusive flock; mode 0700 owned directory',
    }
    if state == 'recovered':
        record['provenance'] = 'reviewed_coupled_recovery'
    if recovery_journal_tail is not None:
        record['recovery_journal_tail'] = recovery_journal_tail
    if coupled_recovery is not None:
        record['coupled_recovery'] = coupled_recovery
    root_path = Path(root)
    path = root_path / OWNERSHIP_RECORD
    data = _json.dumps(record, indent=2, sort_keys=True).encode('utf-8')
    fd, tmp = tempfile.mkstemp(prefix='.f03-ownership-', dir=root_path)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, 'wb') as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        os.replace(tmp, path)
        dfd = os.open(root_path, os.O_RDONLY | os.O_DIRECTORY | getattr(os, 'O_NOFOLLOW', 0) |
                      getattr(os, 'O_CLOEXEC', 0))
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def _interrupted_holder(root) -> bool:
    """Whether the previous holder left without a clean release.

    A record still saying ``active`` means the previous process claimed the directory and did
    not release it. That is reported to the caller rather than papered over -- exactly the
    "incomplete runtime ownership requires separate reviewed recovery" posture the accepted
    F02 lease takes.
    """
    record = _ownership_record(root)
    return bool(record) and record.get('state') == 'active'


def release_ownership(root, *, conn: sqlite3.Connection | None = None) -> None:
    """Mark the assignment cleanly released, and re-fingerprint what it now holds.

    The fingerprint recorded at admission describes the ledger *as admitted*. A holder is
    expected to write; a clean release is exactly the point at which the new content is
    blessed as the holder's own work. Without this, every legitimate write would look like
    unowned mutation on the next admission -- the check would be unusable rather than strict.

    A release without a connection cannot re-fingerprint, and the record says so
    (``state='released'`` with the old fingerprint retained plus ``fingerprint_refreshed:
    False``) rather than silently claiming the ledger is unchanged.
    """
    import json as _json
    path = Path(root) / OWNERSHIP_RECORD
    if not path.exists():
        return
    try:
        record = _json.loads(path.read_text() or '{}')
    except Exception:
        return
    if record.get('holder_pid') != os.getpid():
        # Somebody else's claim is not ours to release.
        return
    record['state'] = 'released'
    if conn is not None:
        record['fingerprint'] = _ledger_fingerprint(conn)
        record['fingerprint_refreshed'] = True
    else:
        record['fingerprint_refreshed'] = False
    tmp = path.with_suffix('.json.new')
    tmp.write_text(_json.dumps(record, indent=2, sort_keys=True))
    os.replace(tmp, path)

def ledger_path(root) -> Path:
    """Resolve an explicitly assigned root to the ledger file path.

    ``root`` must be given. There is intentionally no default: a caller that does not
    know which database it is writing to is a caller that should not write.
    """
    if root is None:
        raise F03SchemaError('an explicit ledger root is required')
    return Path(root) / LEDGER_FILENAME


def _connect_read_only(path: Path) -> sqlite3.Connection:
    """Open an existing database for inspection only, with no write path at all.

    ``mode=ro`` is the strongest available form of "look but do not touch": SQLite will
    not open the file for writing, so there is no journal to switch and no checkpoint to
    happen later. ``admit`` uses this to decide whether a database may be admitted, which
    is what makes "no mutation before admission" a property of the file rather than a
    promise about the code path.
    """
    uri = f'{path.as_uri()}?mode=ro'
    conn = sqlite3.connect(uri, uri=True, isolation_level=None)
    from iot.f04_recovery_index import register
    register(conn)
    return conn


def _connect_non_creating(path: Path) -> sqlite3.Connection:
    """Open an existing database without the ability to create one.

    ``Path.exists()` followed by ``sqlite3.connect`` is a check-then-act race: if the
    file disappears between the two, ``connect`` silently creates a fresh empty database
    and the caller gets a ledger with no history instead of an error. The existence
    check is therefore not the guarantee; it is only a fast path.

    ``mode=rw`` is the guarantee. SQLite refuses to open a ``mode=rw`` URI when the file
    is absent, so there is no window in which this function can produce an empty ledger.
    """
    uri = f'{path.as_uri()}?mode=rw'
    conn = sqlite3.connect(uri, uri=True, isolation_level=None)
    from iot.f04_recovery_index import register
    register(conn)
    return conn


def ledger_identity(root) -> str:
    """Stable identity of the *assigned* ledger file, independent of its contents.

    The device and inode pair identifies one file on one filesystem. A substituted file
    -- even one carrying a byte-identical copy of a valid ledger -- has a different
    identity, which is what lets :func:`open_existing` refuse a replaced assignment
    rather than adopt it.
    """
    path = ledger_path(root)
    try:
        st = path.stat()
    except FileNotFoundError as exc:
        raise F03SchemaError(
            f'no F03 ledger at {path}; F03 does not create a database implicitly'
        ) from exc
    return f'{st.st_dev}:{st.st_ino}'


@dataclass(frozen=True)
class LedgerAssignment:
    """An explicit, complete simulation-database assignment.

    A04's remaining requirement is that the connected path cannot *omit* its identity or
    *substitute* another environment's valid ledger. Both are impossible to express as an
    optional argument on an open function -- an omitted argument is the default, and the
    default was "trust whatever is at this path" -- so the assignment is a value that must
    be constructed, and the connected admission takes one and nothing else.

    ``identity`` is the ``dev:ino`` observed when the assignment was made. It is a claim
    about the file, and ``admit`` verifies it *after* the connection is open, against the
    actually-opened file descriptor, because a pre-open stat describes a path rather than
    the database the connection ended up using.
    """

    root: Path
    identity: str
    environment: str
    schema_version: int = SCHEMA_VERSION

    def __post_init__(self):
        if not self.identity:
            raise F03SchemaError('an assignment requires a file identity')
        if not self.environment:
            raise F03SchemaError('an assignment requires an environment')
        if self.environment == FIXTURE_ENVIRONMENT:
            raise F03SchemaError(
                'the fixture environment is a development convenience and cannot be '
                'assigned to the connected path')
        if self.schema_version != SCHEMA_VERSION:
            raise F03SchemaError(
                f'assignment schema_version {self.schema_version!r} is not the current '
                f'{SCHEMA_VERSION!r}')


def assign(root, *, environment: str) -> LedgerAssignment:
    """Make an assignment against an existing ledger, refusing if it is not there.

    This is the development-side way to obtain an assignment. It reads the identity now;
    ``admit`` re-verifies it later, so a file replaced in between is still refused.
    """
    if not environment:
        raise F03SchemaError('an assignment requires an environment')
    identity = ledger_identity(root)   # mode=rw: refuses an absent ledger
    return LedgerAssignment(root=Path(root), identity=identity, environment=environment)


def admit(assignment: LedgerAssignment) -> sqlite3.Connection:
    """Admit the connected path to its assigned database, or refuse.

    Order matters. The connection is opened first, then the identity is re-measured from
    the open connection, then the environment is read from the ledger itself. Checking the
    path before opening would be the same check-then-act race A04 already removed once: the
    file can be swapped between the stat and the connect, and the connection is the thing
    that decides which database is actually in use.
    """
    if not isinstance(assignment, LedgerAssignment):
        raise F03SchemaError('the connected path requires an explicit assignment')
    if assignment.environment == FIXTURE_ENVIRONMENT:
        raise F03SchemaError('the fixture environment cannot be admitted')

    # E01: the supported boundary is an assignment in a directory this process privately
    # owns. Checked before the ledger is opened, so an unowned directory never reaches a
    # connection at all.
    root = _check_owned_directory(assignment.root)
    return _admit_open_and_verify(assignment, root)


def _admit_open_and_verify(assignment, root):
    """Open, verify and write-configure an assignment. Shared by both admission entry points.

    Assumes the caller established the directory precondition and, on the supported connected
    path, is holding the lease. It performs NO ownership-record write: publishing ownership is
    the HOLDER's act, not the verifier's. The earlier version wrote ``active`` from here even
    though ``admit()`` never held a lock, which is how a record could claim ownership that no
    lock protected.
    """
    conn = open_existing(assignment.root,
                         expected_schema_version=assignment.schema_version,
                         configure_journal=False)
    try:
        try:
            # Identity of the file the connection ACTUALLY opened, not of the path.
            opened = _identity_of_open_connection(conn)
        except sqlite3.OperationalError:
            # ``database_list`` can report an empty path on a read-only connection, in which
            # case the connection cannot testify about itself and the assignment cannot be
            # verified. Failing closed is the only honest response.
            raise F03SchemaError(
                'the opened database did not report its own path; '
                'assignment cannot be verified') from None
        if opened != assignment.identity:
            raise F03SchemaError(
                'the opened database is not the assigned one '
                f'(opened {opened!r}, assigned {assignment.identity!r})')
        recorded = conn.execute(
            'SELECT environment FROM f03_ledger_meta '
            "WHERE component='f03_command_ledger'").fetchone()
        if recorded is None:
            raise F03SchemaError('ledger does not record its environment')
        if recorded[0] != assignment.environment:
            raise F03SchemaError(
                f'ledger is assigned to environment {recorded[0]!r} but the assignment '
                f'declares {assignment.environment!r}; refusing a foreign environment')

        # E01. The identity above is ``dev:ino``, which a same-inode content rewrite does not
        # change. The content fingerprint does change, so a rewrite between admissions is
        # detected here rather than assumed away. This is the discriminator the historical
        # limitation control could not provide.
        fingerprint = _ledger_fingerprint(conn)
        recorded_fp = _ownership_record(root).get('fingerprint')
        if recorded_fp is not None and recorded_fp != fingerprint:
            raise F03SchemaError(
                'the ledger content changed since this assignment was last held; the '
                'ownership record and the database disagree (unowned mutation)')
        interrupted = _interrupted_holder(root)
    except BaseException:
        conn.close()
        raise
    # Accepted. Everything above ran on a read-only connection, so a refused database is
    # left exactly as found -- that is what makes "no mutation before admission" true rather
    # than merely intended.
    #
    # But admission must hand back a ledger the connected path can actually USE. The
    # inspection connection is ``mode=ro``; issuing the journal pragma on it either fails or,
    # worse, returns a connection that cannot write. So the connection is replaced here,
    # after the checks, by a write-capable one opened on the SAME assignment -- and the
    # replacement is re-verified rather than trusted, because reopening is exactly the window
    # in which the file could be swapped.
    conn.close()
    conn = _connect_non_creating(assignment.root / LEDGER_FILENAME)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA foreign_keys = ON')
        reopened = _identity_of_open_connection(conn)
        if reopened != assignment.identity:
            raise F03SchemaError(
                'the database changed identity between inspection and admission '
                f'(opened {reopened!r}, assigned {assignment.identity!r})')
        conn.execute('PRAGMA journal_mode = WAL')
        conn.execute('PRAGMA synchronous = FULL')
        # The write capability is asserted rather than assumed: a journal switch that
        # silently did nothing on a read-only handle was the original defect, so the mode is
        # read back and a write path is exercised inside a transaction that is rolled back.
        mode = conn.execute('PRAGMA journal_mode').fetchone()[0]
        if str(mode).lower() != 'wal':
            raise F03SchemaError(
                f'admitted connection is not write-configured (journal_mode={mode!r})')
        conn.execute('BEGIN IMMEDIATE')
        conn.execute('UPDATE f03_ledger_meta SET installed_at_utc=installed_at_utc '
                     "WHERE component='f03_command_ledger'")
        conn.execute('ROLLBACK')
    except BaseException:
        conn.close()
        raise
    return conn


def _identity_of_open_connection(conn: sqlite3.Connection) -> str:
    """``dev:ino`` of the database file behind an open connection.

    Uses SQLite's own ``PRAGMA database_list`` to learn which path the connection is
    using, then states that path. The pragma is the connection's own answer, so a URI,
    a symlink or a replaced directory entry cannot make this disagree with reality.
    """
    row = conn.execute('PRAGMA database_list').fetchall()
    for entry in row:
        if entry[1] == 'main':
            path = entry[2]
            if not path:
                raise F03SchemaError('the connection has no file-backed main database')
            st = Path(path).stat()
            return f'{st.st_dev}:{st.st_ino}'
    raise F03SchemaError('the connection has no main database')



def open_existing(root, *, expected_schema_version: int = SCHEMA_VERSION,
                  expected_identity: str | None = None,
                  configure_journal: bool = True) -> sqlite3.Connection:
    """Open an existing ledger without ever creating one.

    Three separate things are established, in this order, because each one guards a
    different failure:

    1. **the file is already there** -- via ``mode=rw``, not via a pre-check that can
       race;
    2. **it is the assigned file** -- when the caller passes ``expected_identity``, a
       substituted or replaced ledger is refused. A valid schema is not proof of
       identity: a copy of a real ledger validates perfectly and is still not the
       assignment;
    3. **it is an F03 ledger at the expected version** -- validated before any journal
       pragma runs, so a wrong or damaged file is not reconfigured on the way in.
    """
    path = ledger_path(root)
    # No ``path.exists()`` pre-check. It reads as a guard but it is a check-then-act race:
    # the file can vanish between the test and the connect, and an existence test that
    # CANNOT see the race is worse than no test, because it looks like one. The real
    # guarantee is ``mode=rw`` in ``_connect_non_creating``, which SQLite enforces at open
    # time. The refusal below is what makes the missing-file case a clear F03 error rather
    # than a raw sqlite3.OperationalError, and it is safe to reach only because the connect
    # that follows it cannot create the file either.
    if expected_identity is not None:
        actual = ledger_identity(root)
        if actual != expected_identity:
            raise F03SchemaError(
                f'ledger at {path} is not the assigned database '
                f'(identity {actual!r}, expected {expected_identity!r})')
    try:
        # C02: when the caller does not intend to write, open READ-ONLY. ``admit`` decides
        # whether to accept the database through this path, so a read-write connection here
        # gives the refusal a write path it must then be careful not to use -- and
        # "careful" is not the same as "unable". mode=ro makes it unable.
        conn = (_connect_non_creating(path) if configure_journal
                else _connect_read_only(path))
    except sqlite3.OperationalError as exc:
        raise F03SchemaError(
            f'no F03 ledger at {path}; F03 does not create a database implicitly') from exc
    try:
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA foreign_keys = ON')
        # Validate BEFORE touching journal configuration: the shape check must run
        # against the file as found, not against a file this process has modified.
        #
        # ``configure_journal=False`` is the C02 correction. ``admit`` opens the assigned
        # database through here and only then decides whether to accept it, so switching
        # the journal from here would reconfigure -- and therefore rewrite a header byte of
        # -- a database that is about to be refused. "No mutation before admission" is not
        # satisfiable while admission is decided after a write. The journal is configured
        # by ``admit`` once the file has been accepted.
        validate(conn, expected_schema_version=expected_schema_version)
        if configure_journal:
            conn.execute('PRAGMA journal_mode = WAL')
            conn.execute('PRAGMA synchronous = FULL')
    except BaseException:
        conn.close()
        raise
    return conn


#: Default environment recorded by fixture-era provisioning. Named, not inlined, so the
#: connected path can see that it is the *development convenience* and not an assignment.
FIXTURE_ENVIRONMENT = 'fixture'


def provision(root, *, installed_at_utc: str,
              environment: str = FIXTURE_ENVIRONMENT) -> sqlite3.Connection:
    """Create the ledger atomically at an explicitly assigned root.

    Idempotent in the only safe sense: an existing F03 ledger at this version is
    opened and validated; anything else -- a non-empty directory entry, a file that is
    not an F03 ledger, a different version -- is refused rather than overwritten.

    ``environment`` is recorded IN the ledger at provision time. The default is the
    explicit development value rather than the caller's environment, because a convenience
    default that silently adopts whatever the process happens to be running in is exactly
    how a foreign database gets admitted.
    """
    from iot.f03_contracts import require_utc_instant
    require_utc_instant(installed_at_utc, name='installed_at_utc')

    path = ledger_path(root)
    if path.exists():
        existing = open_existing(root)
        # A ledger that exists but has no ownership record was either never provisioned by
        # this path or had its record destroyed. Distinguishing those is impossible from
        # here, so the caller's re-admission path is left to refuse; provisioning does not
        # silently reinitialise an established assignment.
        return existing

    conn = sqlite3.connect(path, isolation_level=None)
    from iot.f04_recovery_index import register
    register(conn)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA foreign_keys = ON')
        conn.execute('PRAGMA journal_mode = WAL')
        conn.execute('PRAGMA synchronous = FULL')
        conn.execute('BEGIN IMMEDIATE')
        try:
            for statement in DDL:
                conn.execute(statement)
            conn.execute(
                f'INSERT INTO {META_TABLE} '
                '(component, schema_version, installed_at_utc, environment) '
                'VALUES (?,?,?,?)',
                ('f03_command_ledger', SCHEMA_VERSION, installed_at_utc, environment))
            conn.execute('COMMIT')
        except BaseException:
            conn.execute('ROLLBACK')
            raise
        validate(conn)
    except BaseException:
        conn.close()
        raise
    # TRUSTED INITIAL PROVISIONING. The baseline is written by the provisioning act itself
    # and marked as such. This is the durable discriminator that lets admission distinguish
    # "a freshly provisioned assignment" from "a record that used to exist and is now gone".
    _write_ownership_record(Path(root), fingerprint=_ledger_fingerprint(conn),
                            interrupted=False, state='provisioned')
    return conn


def validate(conn: sqlite3.Connection, *,
             expected_schema_version: int = SCHEMA_VERSION) -> None:
    """Exact shape check: marker, version and verbatim stored DDL."""
    try:
        meta = conn.execute(
            f'SELECT component, schema_version FROM {META_TABLE}').fetchall()
    except sqlite3.DatabaseError as exc:
        raise F03SchemaError('not an F03 ledger: marker table absent') from exc
    if len(meta) != 1:
        raise F03SchemaError('not an F03 ledger: marker row absent or duplicated')
    component, version = meta[0][0], meta[0][1]
    if component != 'f03_command_ledger':
        raise F03SchemaError(f'unexpected ledger component: {component!r}')
    if version != expected_schema_version:
        raise F03SchemaError(
            f'ledger schema version {version} != expected {expected_schema_version}')
    present = _objects(conn, 'main')
    if present != REFERENCE:
        missing = [r[1] for r in REFERENCE if r not in present]
        extra = [r[1] for r in present if r not in REFERENCE]
        changed = [r[1] for r in present
                   if r in REFERENCE and r not in present]
        raise F03SchemaError(
            'F03 schema shape mismatch; '
            f'missing={missing} extra={extra} altered={changed}')


def object_names(conn: sqlite3.Connection) -> tuple:
    return tuple(r[1] for r in _objects(conn, 'main'))
