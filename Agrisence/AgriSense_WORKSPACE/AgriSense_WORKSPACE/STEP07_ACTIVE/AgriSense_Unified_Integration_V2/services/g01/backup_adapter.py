"""G01-managed backup adapter (GC_G01_STORAGE_ADAPTER_APPROVAL_01).

The imported P5 backup primitive admits only a source that lives directly under the
OS temp root with an approved prefix, and identifies a small set of source families.
The G01 authority is neither, and neither the P5 guard nor the P5 schema labelling
may be relaxed for it. This adapter therefore implements **only** the G01 side of
the same invariants, using SQLite Online Backup:

* a consistent snapshot that includes committed WAL content;
* a manifest carrying byte counts, SHA-256 and a *canonical, type-preserving*
  logical digest of the state it came from;
* verified isolated restore into a fresh private allocation;
* refusal of wrong identity, corrupt artifacts, incompatible schema versions,
  foreign-key damage and — critically — of a database that is not actually a
  supported G01 authority;
* restored authority is never activated.

GC-S10 §3 corrections (each reproduced by Central against the S09 adapter):

``D01`` a database with unrelated tables was accepted as ``family="g01-authority"``.
    Family is now an **exact** claim: the ``user_version`` must equal this build's
    :data:`services.g01.identity.SCHEMA_VERSION` and the user-table set plus each
    table's normalized DDL must equal the schema the authority itself creates.
``D02`` a database with a foreign-key violation was backed up with
    ``foreign_keys_clean=False`` and no refusal. A non-empty
    ``PRAGMA foreign_key_check`` is now a refusal, on the source *and* the artifact.
``D03`` that same artifact restored successfully with ``schema_version=0``. Restore
    now requires the exact supported version and a clean foreign-key check.
``D04`` ``allocate_authority_path()`` admitted an existing, unapproved configured
    database outside a private allocation. See :mod:`services.g01.identity`
    allocation provenance and :mod:`services.g01.api_scope`.

The logical state is read from the **same pinned snapshot boundary** the backup
was taken from (the read transaction on the source connection), never from a later
unrelated observation, and it is ordered, typed and canonical rather than a bare
``SELECT *``.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import time
from pathlib import Path

MANIFEST_SCHEMA = "g01-authority-backup-manifest-v2"
ARTIFACT_NAME = "authority.sqlite3"
MANIFEST_NAME = "manifest.json"


class BackupRefused(RuntimeError):
    """A backup or restore subject was refused."""


class RestoredAuthorityActivationRefused(BackupRefused):
    """A restore never activates authority."""


# --------------------------------------------------------------------------- #
# Canonical, deterministic, type-preserving logical state
# --------------------------------------------------------------------------- #
def _encode(value):
    """A type-preserving, JSON-safe encoding of one SQLite value.

    ``1``, ``1.0``, ``"1"`` and ``b"1"`` are all different states and must stay
    different; JSON alone cannot express that, so every value carries its type.
    """
    if value is None:
        return ["null"]
    if isinstance(value, bool):
        return ["int", int(value)]
    if isinstance(value, int):
        return ["int", value]
    if isinstance(value, float):
        return ["real", value.hex()]
    if isinstance(value, str):
        return ["text", value]
    if isinstance(value, (bytes, bytearray, memoryview)):
        return ["blob", bytes(value).hex()]
    return ["other", type(value).__name__, str(value)]


def _user_tables(connection) -> list[str]:
    return [row[0] for row in connection.execute(
        "SELECT name FROM sqlite_master WHERE type='table' "
        "AND name NOT LIKE 'sqlite_%' ORDER BY name")]


def _table_ddl(connection) -> dict[str, str]:
    ddl = {}
    for name in _user_tables(connection):
        row = connection.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone()
        ddl[name] = " ".join((row[0] or "").split())
    return ddl


#: The representation identity is part of every digest, so a change of algorithm can
#: never be mistaken for a change of data and an older journal can be recognised
#: instead of silently mis-verified.
CANONICAL_REPRESENTATION = "g01-canonical-v2"


def _schema_identity(connection, table: str) -> dict:
    """The table's declared constraints, which ``columns`` and rows cannot express.

    GC-S12 §5: a table with a CHECK constraint and the same table without it produced
    identical digests. DDL text carries CHECK/UNIQUE/FOREIGN KEY declarations, and the
    index set carries SQL-level uniqueness that lives outside the CREATE TABLE text.
    """
    row = connection.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
    indexes = []
    for name, index_sql in connection.execute(
            "SELECT name, sql FROM sqlite_master WHERE type='index' AND tbl_name=? "
            "ORDER BY name", (table,)):
        indexes.append({"name": name,
                        "sql": " ".join((index_sql or "").split()),
                        "unique": not (index_sql or "").lower().startswith(
                            "create index")})
    return {"ddl": " ".join((row[0] or "").split()), "indexes": indexes}


def canonical_state(connection) -> dict:
    """Ordered logical identity/values of every user table, with type tags."""
    tables = []
    for name in _user_tables(connection):
        columns = [row[1] for row in connection.execute(f'PRAGMA table_info("{name}")')]
        rows = [[_encode(value) for value in row]
                for row in connection.execute(f'SELECT * FROM "{name}"')]
        rows.sort(key=lambda row: json.dumps(row, sort_keys=True, separators=(",", ":")))
        tables.append({"name": name, "columns": columns, "rows": rows,
                       "schema": _schema_identity(connection, name)})
    return {"representation": CANONICAL_REPRESENTATION,
            "user_version": connection.execute("PRAGMA user_version").fetchone()[0],
            "tables": tables}


# --------------------------------------------------------------------------- #
# Historical logical representations (verification only — GC-S13 §4)
#
# Three representations exist in the evidence, and they are not interchangeable:
#
#   g01-canonical-v0  S10: ``json.dumps(default=str)`` over ``{"version", "tables"}``
#                     keyed by table name. Collapses BLOB/TEXT and other types.
#   g01-canonical-v1  S11: type-tagged values, ``{"user_version", "tables"[...]}``,
#                     no schema element.
#   g01-canonical-v2  S12+: adds the per-table schema identity and the declaration.
#
# A verifier must use the representation the artifact was WRITTEN with. These functions
# exist only for that, are never used to make a new claim, and the caller records which
# representation matched so the weaker proof is visible instead of being relabelled.
# --------------------------------------------------------------------------- #
class UnknownRepresentation(ValueError):
    """An artifact declares a representation this build cannot verify."""


HISTORICAL_REPRESENTATIONS = ("g01-canonical-v0", "g01-canonical-v1")


def canonical_state_v1(connection) -> dict:
    """The S11 state shape exactly: type-tagged values, no schema identity."""
    tables = []
    for name in _user_tables(connection):
        columns = [row[1] for row in connection.execute(f'PRAGMA table_info("{name}")')]
        rows = [[_encode(value) for value in row]
                for row in connection.execute(f'SELECT * FROM "{name}"')]
        rows.sort(key=lambda row: json.dumps(row, sort_keys=True, separators=(",", ":")))
        tables.append({"name": name, "columns": columns, "rows": rows})
    return {"user_version": connection.execute("PRAGMA user_version").fetchone()[0],
            "tables": tables}


def canonical_digest_v1(connection) -> str:
    payload = json.dumps(canonical_state_v1(connection), sort_keys=True,
                         separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


def legacy_digest_v0(path) -> str:
    """The S10 digest of a database file, byte-for-byte as S10 computed it."""
    import sqlite3
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as connection:
        connection.row_factory = sqlite3.Row
        names = [row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        payload = {}
        for name in names:
            rows = [list(row) for row in connection.execute(f'SELECT * FROM "{name}"')]
            rows.sort(key=lambda row: json.dumps(row, default=str))
            payload[name] = rows
        version = connection.execute("PRAGMA user_version").fetchone()[0]
    return hashlib.sha256(
        json.dumps({"version": version, "tables": payload},
                   sort_keys=True, default=str).encode()).hexdigest()


def digest_for(connection, representation: str) -> str:
    """Compute an artifact's digest in a DECLARED representation."""
    if representation == CANONICAL_REPRESENTATION:
        return canonical_digest(connection)
    if representation == "g01-canonical-v1":
        return canonical_digest_v1(connection)
    raise UnknownRepresentation(f"unknown logical representation {representation!r}")


def digest_for_path(path, representation: str) -> str:
    """The same, for a database path (v0 is defined over a file)."""
    if representation == "g01-canonical-v0":
        return legacy_digest_v0(path)
    import sqlite3
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as connection:
        return digest_for(connection, representation)


def canonical_digest(connection) -> str:
    payload = json.dumps(canonical_state(connection), sort_keys=True,
                         separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


def _sha256_file(path) -> str:
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _logical_digest(path: Path) -> str:
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as connection:
        return canonical_digest(connection)


def _normalize_artifact(path: Path) -> None:
    """Make a snapshot a single self-contained file.

    ``Connection.backup`` copies the source's journal mode, so a WAL source yields
    a WAL artifact that grows ``-wal``/``-shm`` sidecars as soon as anyone reads it.
    A backup member must be one verifiable file, so the artifact is checkpointed and
    returned to rollback-journal mode before it is hashed into the manifest.
    """
    connection = sqlite3.connect(str(path))
    try:
        connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        connection.execute("PRAGMA journal_mode=DELETE")
    finally:
        connection.close()
    for suffix in ("-wal", "-shm"):
        sidecar = Path(str(path) + suffix)
        if sidecar.exists():
            sidecar.unlink()


# --------------------------------------------------------------------------- #
# Family and version identity
# --------------------------------------------------------------------------- #
_EXPECTED_SCHEMA: dict | None = None


def expected_authority_schema() -> dict:
    """The schema the authority itself creates — the single source of truth.

    Building it once in a disposable private directory avoids a hand-maintained
    duplicate list of tables that could drift from ``identity.py``.
    """
    global _EXPECTED_SCHEMA
    if _EXPECTED_SCHEMA is None:
        from services.g01.identity import G01Authority, SCHEMA_VERSION

        root = Path(tempfile.mkdtemp(prefix="g01-schema-reference-"))
        os.chmod(root, 0o700)
        try:
            authority = G01Authority(str(root / "authority.sqlite3"))
            with sqlite3.connect(str(root / "authority.sqlite3")) as connection:
                _EXPECTED_SCHEMA = {
                    "version": SCHEMA_VERSION,
                    "tables": _table_ddl(connection),
                    "authority_label": authority.__class__.__name__,
                }
        finally:
            shutil.rmtree(root, ignore_errors=True)
    return _EXPECTED_SCHEMA


def assert_supported_family(connection, *, label: str = "subject") -> dict:
    """Refuse anything that is not exactly a supported G01 authority database."""
    expected = expected_authority_schema()
    version = connection.execute("PRAGMA user_version").fetchone()[0]
    if version != expected["version"]:
        raise BackupRefused(
            f"{label} is not a supported G01 authority database: schema version "
            f"{version} is not the supported version {expected['version']}")
    actual = _table_ddl(connection)
    if set(actual) != set(expected["tables"]):
        missing = sorted(set(expected["tables"]) - set(actual))
        extra = sorted(set(actual) - set(expected["tables"]))
        raise BackupRefused(
            f"{label} is not a supported G01 authority database: missing tables "
            f"{missing}, unexpected tables {extra}")
    drift = sorted(name for name in actual if actual[name] != expected["tables"][name])
    if drift:
        raise BackupRefused(
            f"{label} is not a supported G01 authority database: table definition "
            f"drift in {drift}")
    return {"family": "g01-authority", "schema_version": version,
            "tables": sorted(actual)}


def assert_foreign_keys_clean(connection, *, label: str = "subject") -> list:
    violations = connection.execute("PRAGMA foreign_key_check").fetchall()
    if violations:
        raise BackupRefused(
            f"{label} has {len(violations)} foreign-key violation(s); a damaged "
            f"authority is neither backed up nor restored")
    return []


# --------------------------------------------------------------------------- #
# Ownership / allocation provenance
# --------------------------------------------------------------------------- #
def _private_dir(prefix: str) -> Path:
    root = Path(tempfile.mkdtemp(prefix=prefix)).resolve()
    os.chmod(root, 0o700)
    return root


def _assert_owned_source(path: Path) -> Path:
    path = Path(path)
    if path.is_symlink():
        raise BackupRefused("a symlinked backup source is refused")
    if not path.is_file():
        raise BackupRefused(f"backup source is not a file: {path}")
    if Path(os.path.abspath(path)) != path:
        raise BackupRefused("backup source path is not canonical")
    stat = path.lstat()
    if stat.st_uid != os.geteuid():
        raise BackupRefused("backup source is owned by a different user")
    if stat.st_mode & 0o077:
        raise BackupRefused("backup source is not private (mode must be 0600)")
    from services.g01.identity import IdentityError, assert_allocation_provenance

    try:
        assert_allocation_provenance(path)
    except IdentityError as exc:
        raise BackupRefused(str(exc)) from exc
    return path


# --------------------------------------------------------------------------- #
# Backup
# --------------------------------------------------------------------------- #
def backup_authority(source: str | Path, *, root: str | Path | None = None) -> dict:
    """WAL-consistent snapshot of the G01 authority with a verified manifest."""
    source = _assert_owned_source(Path(source))
    backup_root = Path(root) if root is not None else _private_dir(
        "g01-authority-backup-")
    backup_root.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(backup_root, 0o700)
    artifact = backup_root / ARTIFACT_NAME

    # One pinned read boundary: the family check, the foreign-key check and the
    # logical source digest all come from the same read transaction the snapshot
    # is taken from.
    src = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
    src.isolation_level = None
    try:
        src.execute("BEGIN")
        try:
            family = assert_supported_family(src, label="backup source")
            assert_foreign_keys_clean(src, label="backup source")
            source_digest = canonical_digest(src)
            out = sqlite3.connect(artifact)
            try:
                src.backup(out)
            finally:
                out.close()
        finally:
            src.execute("ROLLBACK")
    finally:
        src.close()
    _normalize_artifact(artifact)

    with sqlite3.connect(f"file:{artifact}?mode=ro", uri=True) as connection:
        integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            raise BackupRefused(f"snapshot failed integrity: {integrity}")
        assert_foreign_keys_clean(connection, label="artifact")
        assert_supported_family(connection, label="artifact")
        artifact_digest = canonical_digest(connection)
        version = connection.execute("PRAGMA user_version").fetchone()[0]

    if source_digest != artifact_digest:
        raise BackupRefused("snapshot logical state differs from its pinned source")

    manifest = {
        "schema": MANIFEST_SCHEMA,
        "family": family["family"],
        "domain": "g01-authority",
        "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "members": [ARTIFACT_NAME, MANIFEST_NAME],
        "source": {"path": str(source), "sha256": _sha256_file(source),
                   "logical_digest": source_digest,
                   "schema_version": family["schema_version"]},
        "artifact": {"name": ARTIFACT_NAME, "bytes": artifact.stat().st_size,
                     "sha256": _sha256_file(artifact),
                     "logical_digest": artifact_digest,
                     "user_version": version,
                     "integrity": integrity,
                     "foreign_keys_clean": True},
    }
    manifest_path = backup_root / MANIFEST_NAME
    manifest_path.write_text(json.dumps(manifest, indent=1, sort_keys=True))
    return {"backup_root": str(backup_root), "artifact": str(artifact),
            "manifest": manifest,
            "manifest_sha256": _sha256_file(manifest_path),
            "artifact_sha256": manifest["artifact"]["sha256"],
            "artifact_bytes": manifest["artifact"]["bytes"],
            "integrity": integrity, "foreign_keys_clean": True,
            "schema_version": version, "status": "HOST_TESTED"}


# --------------------------------------------------------------------------- #
# Governed restore
# --------------------------------------------------------------------------- #
def _assert_exact_membership(backup_root: Path, manifest: dict) -> None:
    declared = list(manifest.get("members") or [])
    if sorted(declared) != sorted([ARTIFACT_NAME, MANIFEST_NAME]):
        raise BackupRefused("the manifest declares an unexpected member set")
    if manifest["artifact"]["name"] != ARTIFACT_NAME:
        raise BackupRefused("the manifest names an artifact that is not the authority")
    for entry in sorted(backup_root.iterdir()):
        if entry.is_symlink():
            raise BackupRefused(f"a symlinked backup member is refused: {entry.name}")
        if entry.name not in declared:
            raise BackupRefused(f"unexpected path in the backup root: {entry.name}")
        if not entry.is_file():
            raise BackupRefused(f"a backup member is not a regular file: {entry.name}")


def restore_authority_isolated(backup_root: str | Path, *,
                              expected_manifest_sha256: str | None = None,
                              max_schema_version: int | None = None) -> dict:
    """Verify and restore a snapshot into a fresh private allocation.

    The governed boundary requires the caller to present the trusted expected
    manifest identity. A restore that validates itself against bytes it just read
    proves nothing, so ``expected_manifest_sha256`` is mandatory here.
    """
    from services.g01.identity import SCHEMA_VERSION

    if not expected_manifest_sha256:
        raise BackupRefused(
            "a governed restore requires the trusted expected manifest identity; "
            "self-validation against the artifact's own bytes is not identity")
    backup_root = Path(backup_root)
    if backup_root.is_symlink():
        raise BackupRefused("a symlinked backup root is refused")
    if not backup_root.is_dir():
        raise BackupRefused("the backup root is not a directory")
    manifest_path = backup_root / MANIFEST_NAME
    if not manifest_path.is_file():
        raise BackupRefused("no manifest in the backup root")
    manifest_sha = _sha256_file(manifest_path)
    if manifest_sha != expected_manifest_sha256:
        raise BackupRefused("backup identity does not match the expected manifest")
    manifest = json.loads(manifest_path.read_text())
    if manifest.get("schema") != MANIFEST_SCHEMA:
        raise BackupRefused("unsupported backup manifest schema")
    if manifest.get("family") != "g01-authority":
        raise BackupRefused("the manifest does not declare the G01 authority family")
    _assert_exact_membership(backup_root, manifest)
    artifact = backup_root / manifest["artifact"]["name"]
    if _sha256_file(artifact) != manifest["artifact"]["sha256"]:
        raise BackupRefused("artifact bytes do not match the manifest")
    if artifact.stat().st_size != manifest["artifact"]["bytes"]:
        raise BackupRefused("artifact byte count does not match the manifest")

    limit = SCHEMA_VERSION if max_schema_version is None else max_schema_version
    target_root = _private_dir("g01-authority-restore-")
    restored = target_root / ARTIFACT_NAME
    shutil.copyfile(artifact, restored)
    os.chmod(restored, 0o600)
    try:
        with sqlite3.connect(f"file:{restored}?mode=ro", uri=True) as connection:
            integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
            if integrity != "ok":
                raise BackupRefused(f"restored artifact failed integrity: {integrity}")
            assert_foreign_keys_clean(connection, label="restored artifact")
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            if version > limit:
                raise BackupRefused(
                    f"restored schema version {version} is newer than supported {limit}")
            if max_schema_version is not None and version != max_schema_version:
                raise BackupRefused(
                    f"restored schema version {version} is not the expected {limit}")
            assert_supported_family(connection, label="restored artifact")
            digest = canonical_digest(connection)
        if digest != manifest["artifact"]["logical_digest"]:
            raise BackupRefused("restored logical state does not match the manifest")
    except Exception:
        shutil.rmtree(target_root, ignore_errors=True)
        raise
    return {"restored_db_path": str(restored), "restored_root": str(target_root),
            "manifest_sha256": manifest_sha,
            "artifact_sha256": manifest["artifact"]["sha256"],
            "integrity_ok": True, "foreign_keys_clean": True,
            "schema_version": version, "logical_digest": digest,
            "family": "g01-authority",
            "authority_activated": False,
            "activation_state": "NOT_ACTIVATED",
            "status": "HOST_TESTED"}


def activate_restored_authority(*_args, **_kwargs):
    """Always refuse. A restore is evidence, never an authority promotion."""
    raise RestoredAuthorityActivationRefused(
        "G01_AUTHORITY_ACTIVATION_NOT_AUTHORIZED: a restored authority is never "
        "activated by the restore path")
