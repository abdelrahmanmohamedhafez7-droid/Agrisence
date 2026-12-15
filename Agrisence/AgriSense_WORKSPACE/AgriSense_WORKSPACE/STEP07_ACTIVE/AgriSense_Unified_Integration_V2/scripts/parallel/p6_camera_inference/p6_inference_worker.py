"""P6 CP03 (Directive 04) — independent real inference worker (isolated candidate).

SCOPE AND HONEST LIMITS (read this first)
-----------------------------------------
This is the **lane-local isolated CP03 candidate** for the P6/G03 camera lane.
It is NOT deployed production code, NOT an integrated G03 acceptance, and NOT
an authorization to actuate anything. Every prediction it publishes comes
verbatim from the already-approved model wrapper
(`agrisense.images.read_upload` + `agrisense.adapters.predict`); nothing is
fabricated, re-encoded, reconciled or silently substituted.

The worker consumes the CP02 `p6-cp03-handoff/1.0` seam record but NEVER trusts
it: the authoritative receipt and bytes are re-read through CP02
`P6UploadIngestionService.read_scoped_bytes()` (authority-derived scope), the
handoff is compared field-by-field against the authoritative receipt, the
re-read bytes are re-validated with the approved decoder
(`p6_jpeg_validator`, strict native probe), and the model version is pinned to
the active `model_registry.json` entry. Any divergence fails closed and no job
is registered.

DURABLE JOB STATES
------------------
    PENDING                 job registered from a validated handoff; not claimed
    CLAIMED_OR_RUNNING      claimed by one worker under a lease + fencing token
    RETRY_PENDING           attempt ended non-terminally; re-claimable
    SUCCEEDED               terminal: real classified prediction published
    INCONCLUSIVE            terminal: model abstained (no label / no confidence)
    UNAVAILABLE_OR_DEGRADED model/runtime unavailable; re-claimable, no result
    TERMINAL_FAILURE        terminal: fail-closed outcome with recorded cause

Lease, fencing and stale-worker prevention
------------------------------------------
Every claim increments the job's monotonic `fencing_token` and `attempt`,
records a lease (`lease_id`, `worker_id`, `lease_expires_at_utc`) and an attempt
row. A worker may only publish while its fencing token is current, the job is
`CLAIMED_OR_RUNNING` and the lease has not expired; otherwise the completion is
refused (`FENCED_OUT` / `LEASE_EXPIRED_FENCED_OUT` / `ALREADY_TERMINAL`) and
nothing is written. `recover_expired()` moves an expired
`CLAIMED_OR_RUNNING` job back to `RETRY_PENDING`.

EXACTLY-ONCE TERMINAL PUBLICATION != EXACTLY-ONCE COMPUTATION
-------------------------------------------------------------
The results table is keyed by `job_id` (PRIMARY KEY) and the job row is
flipped to its terminal state in the same SQLite `BEGIN IMMEDIATE` transaction.
Therefore at most ONE terminal result is ever published per job. This does NOT
claim exactly-once computation: after a lease expiry two different attempts may
each execute real inference (e.g. a stale worker finishing after its lease was
taken over); only the first terminal publication is accepted and the stale
attempt's publication is refused. Two independent processes may both compute;
exactly one terminal result is durably published and readable.

IMMUTABLE RESULT PROVENANCE
---------------------------
A published result payload carries job/capture/receipt ids, scope, crop, JPEG
digest+length+media_type+object key, the exact model/artifact digests and
registry pin (registry file SHA-256, registry key, version), class-map /
preprocessing / policy digests, the runtime identity (interpreter, platform,
package versions, decoder identity + native ABI binding, CPU-masked policy
snapshot), the attempt number, fencing token, worker id, lease id, UTC claim and
completion instants, the verbatim prediction (or null for failures) and a
`result_digest` (SHA-256 over the RFC 8785 canonicalisation of the payload
without the digest field). The result row is never updated; a readback
re-computes the digest and reports `RESULT_DIGEST_MISMATCH` when the stored
payload was tampered with.

FIXTURE ISOLATION
-----------------
`ApprovedModelPredictor` is the only predictor that may claim
`execution_class = "ACTUAL_APPROVED_MODEL_EXECUTION"`; it runs the approved
wrapper under a CPU-masked environment policy. Test doubles (fixture
predictors) MUST declare `execution_class = "SYNTHETIC_FIXTURE_CONTROL"`; that
label is copied into the persisted result provenance so a fixture run can never
be mistaken for real-model success.
"""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import math
import os
import platform
import re
import sqlite3
import stat
import sys
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

import rfc8785

from scripts.parallel.p6_camera_inference import p6_capture_admission as ADM
from scripts.parallel.p6_camera_inference import p6_jpeg_validator as JPEG
from scripts.parallel.p6_camera_inference import p6_protected_storage as STORE
from scripts.parallel.p6_camera_inference import p6_upload_service as SVC
from agrisense import adapters as APPROVED_ADAPTERS
from agrisense import images as APPROVED_IMAGES
from agrisense import registry as APPROVED_REGISTRY

# --------------------------------------------------------------------------- #
# Version / identity constants
# --------------------------------------------------------------------------- #
HANDOFF_VERSION = "p6-cp03-handoff/1.0"
WORKER_PROTOCOL_VERSION = "p6-cp03-worker/1.0"
RESULT_CONTRACT_VERSION = "p6-cp03-result/1.0"
JOB_ID_PREFIX = "infjob-"

EXECUTION_CLASS_REAL = "ACTUAL_APPROVED_MODEL_EXECUTION"
EXECUTION_CLASS_FIXTURE = "SYNTHETIC_FIXTURE_CONTROL"

# P6-R13 (Directive 05): execution provenance is decided by the TRUSTED worker
# path, never by an attribute declared on an injected object.
EXECUTION_MODE_APPROVED = "approved"          # trusted config: approved wrapper only
EXECUTION_MODE_SYNTHETIC = "synthetic"        # explicit test boundary only
EXECUTION_PATH_APPROVED = "APPROVED_MODEL_EXECUTION"
EXECUTION_PATH_SYNTHETIC = "SYNTHETIC_FIXTURE_INJECTION"

# Durable job states (Directive 04).
STATE_PENDING = "PENDING"
STATE_CLAIMED = "CLAIMED_OR_RUNNING"
STATE_RETRY = "RETRY_PENDING"
STATE_SUCCEEDED = "SUCCEEDED"
STATE_INCONCLUSIVE = "INCONCLUSIVE"
STATE_UNAVAILABLE = "UNAVAILABLE_OR_DEGRADED"
STATE_TERMINAL_FAILURE = "TERMINAL_FAILURE"

ALL_STATES: Tuple[str, ...] = (
    STATE_PENDING, STATE_CLAIMED, STATE_RETRY, STATE_SUCCEEDED,
    STATE_INCONCLUSIVE, STATE_UNAVAILABLE, STATE_TERMINAL_FAILURE,
)
TERMINAL_STATES: Tuple[str, ...] = (
    STATE_SUCCEEDED, STATE_INCONCLUSIVE, STATE_TERMINAL_FAILURE,
)
#: States from which a new claim may be taken.
CLAIMABLE_STATES: Tuple[str, ...] = (
    STATE_PENDING, STATE_RETRY, STATE_UNAVAILABLE,
)

#: CPU-masked execution policy (Directive 04 §real-model execution).
CPU_POLICY_ENV: Dict[str, str] = {
    "CUDA_VISIBLE_DEVICES": "-1",
    "YOLO_AUTOINSTALL": "False",
    "OMP_NUM_THREADS": "1",
    "OPENBLAS_NUM_THREADS": "1",
    "AGRISENSE_TORCH_THREADS": "1",
}

_READ_REF = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_SAFE_COMPONENT = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")

#: Handoff keys that would mean inference already happened. A handoff carrying
#: any of these is refused: the worker never accepts a pre-computed result.
_HANDOFF_FORBIDDEN_KEYS = (
    "predicted_class", "raw_predicted_class", "confidence", "prediction",
    "predictions", "result", "results", "rule_label", "label", "class",
    "probabilities", "result_digest", "terminal_result",
)

STORE_DIR_MODE = 0o700
DB_FILE_MODE = 0o600
DB_NAME = "inference_jobs.sqlite3"
SIDECAR_SUFFIXES = ("-journal", "-wal", "-shm")

_O_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
_O_CLOEXEC = getattr(os, "O_CLOEXEC", 0)


# --------------------------------------------------------------------------- #
# Errors
# --------------------------------------------------------------------------- #
class WorkerStoreError(Exception):
    """Durable inference-job store error (fail closed)."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


class RuntimePolicyViolation(RuntimeError):
    """CPU-masked execution policy is not satisfied; the worker refuses."""


# --------------------------------------------------------------------------- #
# Canonical JSON + digest helpers
# --------------------------------------------------------------------------- #
def canonical_bytes(obj) -> bytes:
    """RFC 8785 canonical JSON (deterministic, shared by every digest)."""
    return rfc8785.dumps(obj)


def compute_result_digest(payload: Mapping[str, object]) -> str:
    """SHA-256 over the canonical payload EXCLUDING the `result_digest` key."""
    body = {k: v for k, v in payload.items() if k != "result_digest"}
    return hashlib.sha256(canonical_bytes(body)).hexdigest()


def seal_result_payload(payload: Dict[str, object]) -> Dict[str, object]:
    """Return a copy of `payload` with `result_digest` computed and attached."""
    sealed = {k: v for k, v in payload.items() if k != "result_digest"}
    sealed["result_digest"] = compute_result_digest(sealed)
    return sealed


def _utc_iso(moment: datetime) -> str:
    if moment.tzinfo is None:
        raise ValueError("UTC instant must be timezone-aware")
    return moment.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def parse_utc(value: str) -> datetime:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise ValueError("UTC instant must be an explicit-offset RFC3339 'Z' string")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("UTC instant must be timezone-aware")
    return parsed


# --------------------------------------------------------------------------- #
# Deterministic inference-job identity
# --------------------------------------------------------------------------- #
def job_identity_payload(receipt: STORE.CommittedReceipt, expected_model_version: str) -> Dict[str, object]:
    """Deterministic identity material for an inference job.

    Derived ONLY from the authoritative receipt + model pin + protocol pins, so
    any independent worker computes the same job id for the same durable
    receipt (no wall clock, no worker id, no lease, no random value).
    """
    return {
        "worker_protocol_version": WORKER_PROTOCOL_VERSION,
        "handoff_version": HANDOFF_VERSION,
        "receipt_id": receipt.receipt_id,
        "capture_id": receipt.capture_id,
        "scope": list(receipt.scope),
        "bytes_sha256": receipt.bytes_sha256,
        "byte_length": receipt.byte_length,
        "expected_model_version": expected_model_version,
        "receipt_identity_policy": STORE.RECEIPT_IDENTITY_POLICY_VERSION,
    }


def deterministic_job_id(receipt: STORE.CommittedReceipt, expected_model_version: str) -> Tuple[str, str]:
    """Return (job_id, identity_sha256); both deterministic from the receipt."""
    identity_sha256 = hashlib.sha256(
        canonical_bytes(job_identity_payload(receipt, expected_model_version))
    ).hexdigest()
    return f"{JOB_ID_PREFIX}{identity_sha256}", identity_sha256


# --------------------------------------------------------------------------- #
# CPU-masked runtime policy + runtime identity
# --------------------------------------------------------------------------- #
def cpu_policy_check(env: Optional[Mapping[str, str]] = None) -> Tuple[bool, List[str]]:
    """Check the CPU-masked execution environment policy. Fail closed."""
    source = os.environ if env is None else env
    violations: List[str] = []
    for key, expected in CPU_POLICY_ENV.items():
        actual = source.get(key)
        if actual is None:
            violations.append(f"{key} is unset (expected {expected!r})")
            continue
        if key == "YOLO_AUTOINSTALL":
            ok = actual.strip().lower() == expected.lower()
        else:
            ok = actual.strip() == expected
        if not ok:
            violations.append(f"{key}={actual!r} (expected {expected!r})")
    return (not violations), violations


def cpu_policy_snapshot(env: Optional[Mapping[str, str]] = None) -> Dict[str, object]:
    source = os.environ if env is None else env
    return {key: source.get(key) for key in sorted(CPU_POLICY_ENV)}


def _dist_version(name: str) -> Optional[str]:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None
    except Exception:  # pragma: no cover - metadata backend failure
        return None


def runtime_identity() -> Dict[str, object]:
    """Observed runtime identity bound into every result payload.

    Imports nothing heavy: torch state is recorded only when torch is already
    loaded in this process (fixture-control runs never import it).
    """
    decoder_identity = JPEG.decoder_identity()
    try:
        binding = JPEG.native_abi_binding()
        abi = {
            "abi_ok": binding.get("abi_ok"),
            "library_sha256": binding.get("library_sha256"),
            "library_path": binding.get("library_path"),
            "jpeg_api_version": binding.get("jpeg_api_version"),
            "jpeg_lib_version": binding.get("jpeg_lib_version"),
            "libjpeg_turbo_version": binding.get("libjpeg_turbo_version"),
            "bundled_with_approved_pillow": binding.get("bundled_with_approved_pillow"),
            "platform": binding.get("platform"),
            "abi_error": binding.get("abi_error", ""),
        }
    except Exception as exc:  # pragma: no cover - environment-level failure
        abi = {"abi_ok": False, "abi_error": f"{type(exc).__name__}: {exc}"}

    torch_state: Dict[str, object] = {
        "torch_loaded": False,
        "torch_cuda_available": None,
        "torch_num_threads": None,
    }
    if "torch" in sys.modules:
        try:
            import torch  # noqa: F401

            torch_state = {
                "torch_loaded": True,
                "torch_cuda_available": bool(torch.cuda.is_available()),
                "torch_num_threads": int(torch.get_num_threads()),
            }
        except Exception as exc:  # pragma: no cover
            torch_state = {
                "torch_loaded": True,
                "torch_cuda_available": None,
                "torch_num_threads": None,
                "torch_error": f"{type(exc).__name__}: {exc}",
            }

    return {
        "python_version": sys.version.split()[0],
        "python_implementation": platform.python_implementation(),
        "platform": sys.platform,
        "system": platform.system(),
        "machine": platform.machine(),
        "release": platform.release(),
        "executable_realpath": os.path.realpath(sys.executable),
        "packages": {
            "torch": _dist_version("torch"),
            "torchvision": _dist_version("torchvision"),
            "ultralytics": _dist_version("ultralytics"),
            "numpy": _dist_version("numpy"),
            "Pillow": _dist_version("Pillow"),
        },
        "decoder": decoder_identity,
        "decoder_abi": abi,
        "cpu_policy": cpu_policy_snapshot(),
        "cpu_policy_ok": cpu_policy_check()[0],
        "torch": torch_state,
    }


# --------------------------------------------------------------------------- #
# Predictor contract
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class PredictorOutput:
    """Verbatim prediction output of a predictor (never edited by the worker)."""

    prediction: Dict[str, object]
    decode: Optional[Dict[str, object]] = None


class ApprovedModelPredictor:
    """The ONLY real-model predictor: the approved wrapper, CPU-masked.

    Uses `agrisense.images.read_upload` (approved decoder pipeline) and
    `agrisense.adapters.predict` (approved registry/loader/weights_only path).
    The returned prediction dict is copied verbatim into the result payload.
    """

    name = "ApprovedModelPredictor"
    execution_class = EXECUTION_CLASS_REAL
    requires_approved_runtime = True

    def predict(self, *, crop: str, raw_bytes: bytes) -> PredictorOutput:
        ok, violations = cpu_policy_check()
        if not ok:
            raise RuntimePolicyViolation("; ".join(violations))
        image, info = APPROVED_IMAGES.read_upload(raw_bytes)
        result = APPROVED_ADAPTERS.predict(crop, image)
        decode = {
            "format": info.get("format"),
            "original_width": info.get("original_width"),
            "original_height": info.get("original_height"),
            "oriented_width": info.get("oriented_width"),
            "oriented_height": info.get("oriented_height"),
        }
        return PredictorOutput(prediction=dict(result), decode=decode)


# --------------------------------------------------------------------------- #
# Durable job store
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class JobRecord:
    job_id: str
    job_identity_sha256: str
    scope: Tuple[str, str, str, str]
    capture_id: str
    receipt_id: str
    bytes_sha256: str
    byte_length: int
    media_type: str
    protected_object_key: str
    expected_model_version: str
    handoff_version: str
    receipt_identity_policy: str
    state: str
    terminal: bool
    fencing_token: int
    attempt: int
    lease_id: Optional[str]
    worker_id: Optional[str]
    lease_expires_at_utc: Optional[str]
    reason_code: str
    detail: str
    created_at_utc: str
    updated_at_utc: str

    @property
    def crop(self) -> str:
        return self.scope[3]


@dataclass(frozen=True)
class ClaimResult:
    ok: bool
    code: str
    detail: str = ""
    job: Optional[JobRecord] = None
    lease_id: Optional[str] = None
    fencing_token: int = 0
    attempt: int = 0


@dataclass(frozen=True)
class CompleteResult:
    ok: bool
    code: str
    detail: str = ""
    job: Optional[JobRecord] = None
    published: bool = False
    payload: Optional[Dict[str, object]] = None
    result_digest: str = ""


@dataclass(frozen=True)
class ResultRecord:
    job_id: str
    state: str
    result_contract_version: str
    result_digest: str
    payload_json: str
    published_at_utc: str
    published_attempt: int
    fencing_token: int
    worker_id: str


@dataclass(frozen=True)
class ResultReadback:
    found: bool
    job_id: str
    state: Optional[str] = None
    payload: Optional[Dict[str, object]] = None
    digest_ok: bool = False
    stored_digest: str = ""
    computed_digest: str = ""
    error: str = ""
    # P6-R10 (Directive 05): a readback is only "authorized" when an owner
    # inference grant allowed the read; `reason_code` is the machine code.
    authorized: bool = False
    reason_code: str = ""


_SCHEMA = """
CREATE TABLE IF NOT EXISTS inference_jobs (
    job_id TEXT PRIMARY KEY,
    job_identity_sha256 TEXT NOT NULL,
    tenant_id TEXT NOT NULL,
    farm_id TEXT NOT NULL,
    plot_id TEXT NOT NULL,
    crop TEXT NOT NULL,
    capture_id TEXT NOT NULL,
    receipt_id TEXT NOT NULL,
    bytes_sha256 TEXT NOT NULL,
    byte_length INTEGER NOT NULL,
    media_type TEXT NOT NULL,
    protected_object_key TEXT NOT NULL,
    expected_model_version TEXT NOT NULL,
    handoff_version TEXT NOT NULL,
    receipt_identity_policy TEXT NOT NULL,
    state TEXT NOT NULL,
    terminal INTEGER NOT NULL DEFAULT 0,
    fencing_token INTEGER NOT NULL DEFAULT 0,
    attempt INTEGER NOT NULL DEFAULT 0,
    lease_id TEXT,
    worker_id TEXT,
    lease_expires_at_utc TEXT,
    reason_code TEXT NOT NULL DEFAULT '',
    detail TEXT NOT NULL DEFAULT '',
    created_at_utc TEXT NOT NULL,
    updated_at_utc TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS inference_job_attempts (
    job_id TEXT NOT NULL,
    attempt INTEGER NOT NULL,
    fencing_token INTEGER NOT NULL,
    worker_id TEXT NOT NULL,
    lease_id TEXT NOT NULL,
    started_at_utc TEXT NOT NULL,
    lease_expires_at_utc TEXT NOT NULL,
    finished_at_utc TEXT,
    outcome TEXT NOT NULL DEFAULT '',
    reason_code TEXT NOT NULL DEFAULT '',
    detail TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (job_id, attempt)
);
CREATE TABLE IF NOT EXISTS inference_results (
    job_id TEXT PRIMARY KEY,
    state TEXT NOT NULL,
    result_contract_version TEXT NOT NULL,
    result_digest TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    published_at_utc TEXT NOT NULL,
    published_attempt INTEGER NOT NULL,
    fencing_token INTEGER NOT NULL,
    worker_id TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS inference_job_events (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT NOT NULL,
    at_utc TEXT NOT NULL,
    event TEXT NOT NULL,
    from_state TEXT NOT NULL,
    to_state TEXT NOT NULL,
    fencing_token INTEGER NOT NULL DEFAULT 0,
    attempt INTEGER NOT NULL DEFAULT 0,
    worker_id TEXT NOT NULL DEFAULT '',
    detail TEXT NOT NULL DEFAULT ''
);
"""


def _current_euid() -> int:
    return os.geteuid()


def _private_dir(path: Path) -> None:
    """Accept an already-private real directory (0700, owned) or create it."""
    if os.path.lexists(path):
        try:
            st = os.lstat(path)
        except OSError as exc:
            raise WorkerStoreError("BAD_WORKER_ROOT", f"cannot stat: {exc}") from exc
        if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
            raise WorkerStoreError("BAD_WORKER_ROOT", "worker root must be a real directory")
        if st.st_uid != _current_euid():
            raise WorkerStoreError("BAD_WORKER_ROOT_OWNER", "worker root not owned by this user")
        if stat.S_IMODE(st.st_mode) != STORE_DIR_MODE:
            raise WorkerStoreError(
                "BAD_WORKER_ROOT_PERMISSIONS",
                f"worker root mode {oct(stat.S_IMODE(st.st_mode))} != {oct(STORE_DIR_MODE)}",
            )
        return
    missing: List[Path] = []
    probe = path
    while not os.path.lexists(probe):
        missing.append(probe)
        parent = probe.parent
        if parent == probe:
            break
        probe = parent
    for component in reversed(missing):
        try:
            os.mkdir(component, STORE_DIR_MODE)
        except FileExistsError:
            pass
        except OSError as exc:
            raise WorkerStoreError("BAD_WORKER_ROOT", f"cannot create worker root: {exc}") from exc
    st = os.lstat(path)
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
        raise WorkerStoreError("BAD_WORKER_ROOT", "worker root must be a real directory")
    if stat.S_IMODE(st.st_mode) != STORE_DIR_MODE:
        raise WorkerStoreError(
            "BAD_WORKER_ROOT_PERMISSIONS",
            f"worker root mode {oct(stat.S_IMODE(st.st_mode))} != {oct(STORE_DIR_MODE)}",
        )


class InferenceJobStore:
    """Durable SQLite state machine for CP03 inference jobs (fenced, atomic)."""

    def __init__(self, root: Path):
        root = Path(root)
        if not root.is_absolute():
            root = root.resolve()
        _private_dir(root)
        self.root = root
        self.path = root / DB_NAME
        self._lock = threading.Lock()
        self._validate_or_create_db()
        self._assert_sidecars_safe()
        self._conn = sqlite3.connect(
            str(self.path), timeout=30.0, isolation_level=None, check_same_thread=False
        )
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA synchronous=FULL")
        self._conn.execute("PRAGMA journal_mode=DELETE")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._conn.executescript(_SCHEMA)

    # -- storage validation ---------------------------------------------- #
    def _validate_existing_db(self) -> None:
        st = os.lstat(self.path)
        if stat.S_ISLNK(st.st_mode):
            raise WorkerStoreError("SYMLINK_WORKER_DB", "worker database path is a symlink")
        if not stat.S_ISREG(st.st_mode):
            raise WorkerStoreError("UNSAFE_WORKER_DB_TYPE", "worker database is not a regular file")
        if st.st_uid != _current_euid():
            raise WorkerStoreError("UNSAFE_WORKER_DB_OWNER", "worker database not owned by this user")
        if stat.S_IMODE(st.st_mode) != DB_FILE_MODE:
            raise WorkerStoreError(
                "UNSAFE_WORKER_DB_PERMISSIONS",
                f"worker database mode {oct(stat.S_IMODE(st.st_mode))} != {oct(DB_FILE_MODE)}",
            )

    def _validate_or_create_db(self) -> None:
        try:
            os.lstat(self.path)
        except FileNotFoundError:
            try:
                fd = os.open(
                    self.path,
                    os.O_RDWR | os.O_CREAT | os.O_EXCL | _O_NOFOLLOW | _O_CLOEXEC,
                    DB_FILE_MODE,
                )
            except FileExistsError:
                self._validate_existing_db()
                return
            except OSError as exc:
                raise WorkerStoreError("BAD_WORKER_DB", f"cannot create worker database: {exc}") from exc
            try:
                fst = os.fstat(fd)
                if not stat.S_ISREG(fst.st_mode):
                    raise WorkerStoreError("UNSAFE_WORKER_DB_TYPE", "worker database is not a regular file")
                if stat.S_IMODE(fst.st_mode) != DB_FILE_MODE:
                    raise WorkerStoreError(
                        "UNSAFE_WORKER_DB_PERMISSIONS",
                        f"worker database mode {oct(stat.S_IMODE(fst.st_mode))} != {oct(DB_FILE_MODE)}",
                    )
            finally:
                os.close(fd)
            return
        self._validate_existing_db()

    def _assert_sidecars_safe(self) -> None:
        for suffix in SIDECAR_SUFFIXES:
            sidecar = Path(str(self.path) + suffix)
            try:
                st = os.lstat(sidecar)
            except FileNotFoundError:
                continue
            except OSError as exc:
                raise WorkerStoreError("BAD_WORKER_SIDECAR", f"cannot stat sidecar: {exc}") from exc
            if stat.S_ISLNK(st.st_mode):
                raise WorkerStoreError("SYMLINK_WORKER_SIDECAR", f"sidecar {suffix!r} is a symlink")
            if not stat.S_ISREG(st.st_mode):
                raise WorkerStoreError("UNSAFE_WORKER_SIDECAR_TYPE", f"sidecar {suffix!r} is not a regular file")
            if st.st_uid != _current_euid():
                raise WorkerStoreError("UNSAFE_WORKER_SIDECAR_OWNER", f"sidecar {suffix!r} not owned by this user")
            if stat.S_IMODE(st.st_mode) != DB_FILE_MODE:
                raise WorkerStoreError(
                    "UNSAFE_WORKER_SIDECAR_PERMISSIONS",
                    f"sidecar {suffix!r} mode {oct(stat.S_IMODE(st.st_mode))} != {oct(DB_FILE_MODE)}",
                )

    def close(self) -> None:
        try:
            self._conn.close()
        except sqlite3.Error:
            pass

    # -- row mapping ------------------------------------------------------ #
    @staticmethod
    def _row_to_job(row: sqlite3.Row) -> JobRecord:
        return JobRecord(
            job_id=row["job_id"],
            job_identity_sha256=row["job_identity_sha256"],
            scope=(row["tenant_id"], row["farm_id"], row["plot_id"], row["crop"]),
            capture_id=row["capture_id"],
            receipt_id=row["receipt_id"],
            bytes_sha256=row["bytes_sha256"],
            byte_length=row["byte_length"],
            media_type=row["media_type"],
            protected_object_key=row["protected_object_key"],
            expected_model_version=row["expected_model_version"],
            handoff_version=row["handoff_version"],
            receipt_identity_policy=row["receipt_identity_policy"],
            state=row["state"],
            terminal=bool(row["terminal"]),
            fencing_token=row["fencing_token"],
            attempt=row["attempt"],
            lease_id=row["lease_id"],
            worker_id=row["worker_id"],
            lease_expires_at_utc=row["lease_expires_at_utc"],
            reason_code=row["reason_code"],
            detail=row["detail"],
            created_at_utc=row["created_at_utc"],
            updated_at_utc=row["updated_at_utc"],
        )

    @staticmethod
    def _row_to_result(row: sqlite3.Row) -> ResultRecord:
        return ResultRecord(
            job_id=row["job_id"],
            state=row["state"],
            result_contract_version=row["result_contract_version"],
            result_digest=row["result_digest"],
            payload_json=row["payload_json"],
            published_at_utc=row["published_at_utc"],
            published_attempt=row["published_attempt"],
            fencing_token=row["fencing_token"],
            worker_id=row["worker_id"],
        )

    def _event(self, job_id: str, at_utc: str, event: str, from_state: str, to_state: str,
               fencing_token: int = 0, attempt: int = 0, worker_id: str = "", detail: str = "") -> None:
        self._conn.execute(
            "INSERT INTO inference_job_events (job_id, at_utc, event, from_state, to_state, "
            "fencing_token, attempt, worker_id, detail) VALUES (?,?,?,?,?,?,?,?,?)",
            (job_id, at_utc, event, from_state, to_state, fencing_token, attempt, worker_id, detail),
        )

    # -- queries ---------------------------------------------------------- #
    def get_job(self, job_id: str) -> Optional[JobRecord]:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM inference_jobs WHERE job_id=?", (job_id,)
            ).fetchone()
        return self._row_to_job(row) if row is not None else None

    def get_result(self, job_id: str) -> Optional[ResultRecord]:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM inference_results WHERE job_id=?", (job_id,)
            ).fetchone()
        return self._row_to_result(row) if row is not None else None

    def read_result(self, job_id: str) -> ResultReadback:
        """Authoritative readback: immutable payload + recomputed digest check."""
        record = self.get_result(job_id)
        if record is None:
            return ResultReadback(found=False, job_id=job_id, error="RESULT_NOT_PUBLISHED")
        try:
            payload = json.loads(record.payload_json)
        except ValueError as exc:
            return ResultReadback(
                found=True, job_id=job_id, state=record.state,
                stored_digest=record.result_digest, error=f"RESULT_PAYLOAD_UNREADABLE: {exc}",
            )
        if not isinstance(payload, dict):
            return ResultReadback(
                found=True, job_id=job_id, state=record.state,
                stored_digest=record.result_digest, error="RESULT_PAYLOAD_NOT_OBJECT",
            )
        try:
            computed = compute_result_digest(payload)
        except Exception as exc:  # pragma: no cover - canonicalisation failure
            return ResultReadback(
                found=True, job_id=job_id, state=record.state, payload=payload,
                stored_digest=record.result_digest, error=f"RESULT_CANONICALISATION_FAILED: {exc}",
            )
        payload_digest = payload.get("result_digest")
        digest_ok = (
            computed == record.result_digest
            and payload_digest == record.result_digest
            and computed == payload_digest
        )
        return ResultReadback(
            found=True,
            job_id=job_id,
            state=record.state,
            payload=payload,
            digest_ok=digest_ok,
            stored_digest=record.result_digest,
            computed_digest=computed,
            error="" if digest_ok else "RESULT_DIGEST_MISMATCH",
        )

    def list_attempts(self, job_id: str) -> List[Dict[str, object]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM inference_job_attempts WHERE job_id=? ORDER BY attempt",
                (job_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def list_events(self, job_id: str) -> List[Dict[str, object]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM inference_job_events WHERE job_id=? ORDER BY seq", (job_id,)
            ).fetchall()
        return [dict(row) for row in rows]

    def result_count(self) -> int:
        with self._lock:
            row = self._conn.execute("SELECT COUNT(*) AS c FROM inference_results").fetchone()
        return int(row["c"])

    def job_count(self) -> int:
        with self._lock:
            row = self._conn.execute("SELECT COUNT(*) AS c FROM inference_jobs").fetchone()
        return int(row["c"])

    # -- registration ----------------------------------------------------- #
    def register_job(
        self,
        *,
        job_id: str,
        job_identity_sha256: str,
        receipt: STORE.CommittedReceipt,
        expected_model_version: str,
        handoff_version: str,
        receipt_identity_policy: str,
        now_iso: str,
    ) -> Tuple[JobRecord, bool]:
        """Insert a PENDING job or return the identical existing one.

        A job id is deterministic; if a row exists under that id but with a
        different identity (receipt/capture/scope/bytes/model pin), the
        registration is refused (`JOB_IDENTITY_CONFLICT`) — never overwritten.
        """
        scope = tuple(receipt.scope)
        for component in scope:
            if not _SAFE_COMPONENT.fullmatch(str(component)):
                raise WorkerStoreError("UNSAFE_PATH_COMPONENT", f"unsafe scope component: {component!r}")
        incoming = {
            "job_identity_sha256": job_identity_sha256,
            "scope": list(scope),
            "capture_id": receipt.capture_id,
            "receipt_id": receipt.receipt_id,
            "bytes_sha256": receipt.bytes_sha256,
            "byte_length": receipt.byte_length,
            "media_type": receipt.media_type,
            "protected_object_key": receipt.storage_object_key,
            "expected_model_version": expected_model_version,
            "handoff_version": handoff_version,
            "receipt_identity_policy": receipt_identity_policy,
        }
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                row = self._conn.execute(
                    "SELECT * FROM inference_jobs WHERE job_id=?", (job_id,)
                ).fetchone()
                if row is not None:
                    existing = self._row_to_job(row)
                    stored = {
                        "job_identity_sha256": existing.job_identity_sha256,
                        "scope": list(existing.scope),
                        "capture_id": existing.capture_id,
                        "receipt_id": existing.receipt_id,
                        "bytes_sha256": existing.bytes_sha256,
                        "byte_length": existing.byte_length,
                        "media_type": existing.media_type,
                        "protected_object_key": existing.protected_object_key,
                        "expected_model_version": existing.expected_model_version,
                        "handoff_version": existing.handoff_version,
                        "receipt_identity_policy": existing.receipt_identity_policy,
                    }
                    for field_name, value in incoming.items():
                        if stored[field_name] != value:
                            self._conn.execute("ROLLBACK")
                            raise WorkerStoreError(
                                "JOB_IDENTITY_CONFLICT",
                                f"existing job differs at field {field_name!r}",
                            )
                    self._conn.execute("COMMIT")
                    return existing, False
                self._conn.execute(
                    "INSERT INTO inference_jobs (job_id, job_identity_sha256, tenant_id, farm_id, "
                    "plot_id, crop, capture_id, receipt_id, bytes_sha256, byte_length, media_type, "
                    "protected_object_key, expected_model_version, handoff_version, "
                    "receipt_identity_policy, state, terminal, fencing_token, attempt, "
                    "created_at_utc, updated_at_utc) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        job_id, job_identity_sha256, scope[0], scope[1], scope[2], scope[3],
                        receipt.capture_id, receipt.receipt_id, receipt.bytes_sha256,
                        receipt.byte_length, receipt.media_type, receipt.storage_object_key,
                        expected_model_version, handoff_version, receipt_identity_policy,
                        STATE_PENDING, 0, 0, 0, now_iso, now_iso,
                    ),
                )
                self._event(job_id, now_iso, "JOB_REGISTERED", "", STATE_PENDING)
                row = self._conn.execute(
                    "SELECT * FROM inference_jobs WHERE job_id=?", (job_id,)
                ).fetchone()
                self._conn.execute("COMMIT")
                return self._row_to_job(row), True
            except WorkerStoreError:
                raise
            except Exception as exc:
                try:
                    self._conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                if isinstance(exc, sqlite3.Error):
                    raise WorkerStoreError("JOB_REGISTER_FAILURE", f"{type(exc).__name__}: {exc}") from exc
                raise

    # -- claim / lease / fencing ----------------------------------------- #
    def claim(
        self,
        job_id: str,
        *,
        worker_id: str,
        lease_ttl_seconds: float,
        now_iso: str,
    ) -> ClaimResult:
        """Claim a claimable job (or take over an expired lease) under a new fence."""
        if not isinstance(worker_id, str) or not worker_id.strip():
            return ClaimResult(False, "INVALID_WORKER_ID", "worker_id required")
        if not (isinstance(lease_ttl_seconds, (int, float)) and lease_ttl_seconds > 0):
            return ClaimResult(False, "INVALID_LEASE_TTL", "lease_ttl_seconds must be > 0")
        now = parse_utc(now_iso)
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                row = self._conn.execute(
                    "SELECT * FROM inference_jobs WHERE job_id=?", (job_id,)
                ).fetchone()
                if row is None:
                    self._conn.execute("ROLLBACK")
                    return ClaimResult(False, "JOB_NOT_FOUND", f"no job {job_id!r}")
                job = self._row_to_job(row)
                if job.terminal or job.state in TERMINAL_STATES:
                    self._conn.execute("ROLLBACK")
                    return ClaimResult(False, "ALREADY_TERMINAL", f"job is terminal in state {job.state!r}", job=job)
                if job.state == STATE_CLAIMED:
                    if job.lease_expires_at_utc is None:
                        self._conn.execute("ROLLBACK")
                        return ClaimResult(False, "LEASE_STATE_INVALID", "claimed job lacks lease expiry", job=job)
                    expires = parse_utc(job.lease_expires_at_utc)
                    if now < expires:
                        self._conn.execute("ROLLBACK")
                        return ClaimResult(False, "LEASE_HELD", f"lease held until {job.lease_expires_at_utc}", job=job)
                    self._event(job_id, now_iso, "LEASE_EXPIRED_TAKEOVER", job.state, STATE_CLAIMED,
                                fencing_token=job.fencing_token, attempt=job.attempt, worker_id=worker_id)
                    self._conn.execute(
                        "UPDATE inference_job_attempts SET finished_at_utc=?, outcome=?, reason_code=? "
                        "WHERE job_id=? AND attempt=? AND finished_at_utc IS NULL",
                        (now_iso, "LEASE_EXPIRED", "LEASE_EXPIRED", job_id, job.attempt),
                    )
                elif job.state not in CLAIMABLE_STATES:
                    self._conn.execute("ROLLBACK")
                    return ClaimResult(False, "ILLEGAL_TRANSITION", f"state {job.state!r} not claimable", job=job)

                new_attempt = job.attempt + 1
                new_token = job.fencing_token + 1
                lease_id = f"ilease-{uuid.uuid4().hex}"
                lease_expires = _utc_iso(
                    datetime.fromtimestamp(now.timestamp() + float(lease_ttl_seconds), tz=timezone.utc)
                )
                self._conn.execute(
                    "UPDATE inference_jobs SET state=?, terminal=0, fencing_token=?, attempt=?, "
                    "lease_id=?, worker_id=?, lease_expires_at_utc=?, reason_code='', detail='', "
                    "updated_at_utc=? WHERE job_id=?",
                    (STATE_CLAIMED, new_token, new_attempt, lease_id, worker_id, lease_expires,
                     now_iso, job_id),
                )
                self._conn.execute(
                    "INSERT INTO inference_job_attempts (job_id, attempt, fencing_token, worker_id, "
                    "lease_id, started_at_utc, lease_expires_at_utc) VALUES (?,?,?,?,?,?,?)",
                    (job_id, new_attempt, new_token, worker_id, lease_id, now_iso, lease_expires),
                )
                self._event(job_id, now_iso, "JOB_CLAIMED", job.state, STATE_CLAIMED,
                            fencing_token=new_token, attempt=new_attempt, worker_id=worker_id)
                row = self._conn.execute(
                    "SELECT * FROM inference_jobs WHERE job_id=?", (job_id,)
                ).fetchone()
                self._conn.execute("COMMIT")
                return ClaimResult(
                    True, "OK", "", job=self._row_to_job(row), lease_id=lease_id,
                    fencing_token=new_token, attempt=new_attempt,
                )
            except WorkerStoreError:
                raise
            except Exception as exc:
                try:
                    self._conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                if isinstance(exc, sqlite3.Error):
                    raise WorkerStoreError("JOB_CLAIM_FAILURE", f"{type(exc).__name__}: {exc}") from exc
                raise

    def recover_expired(self, now_iso: str) -> List[str]:
        """Move expired CLAIMED_OR_RUNNING jobs to RETRY_PENDING."""
        now = parse_utc(now_iso)
        recovered: List[str] = []
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                rows = self._conn.execute(
                    "SELECT * FROM inference_jobs WHERE state=? AND terminal=0", (STATE_CLAIMED,)
                ).fetchall()
                for row in rows:
                    job = self._row_to_job(row)
                    if job.lease_expires_at_utc is None:
                        continue
                    if now < parse_utc(job.lease_expires_at_utc):
                        continue
                    self._conn.execute(
                        "UPDATE inference_jobs SET state=?, lease_id=NULL, worker_id=NULL, "
                        "lease_expires_at_utc=NULL, reason_code=?, detail=?, updated_at_utc=? "
                        "WHERE job_id=? AND state=? AND fencing_token=?",
                        (STATE_RETRY, "LEASE_EXPIRED", f"lease expired at {job.lease_expires_at_utc}",
                         now_iso, job.job_id, STATE_CLAIMED, job.fencing_token),
                    )
                    self._conn.execute(
                        "UPDATE inference_job_attempts SET finished_at_utc=?, outcome=?, reason_code=? "
                        "WHERE job_id=? AND attempt=? AND finished_at_utc IS NULL",
                        (now_iso, "LEASE_EXPIRED", "LEASE_EXPIRED", job.job_id, job.attempt),
                    )
                    self._event(job.job_id, now_iso, "LEASE_EXPIRED_RECOVERED", STATE_CLAIMED,
                                STATE_RETRY, fencing_token=job.fencing_token, attempt=job.attempt)
                    recovered.append(job.job_id)
                self._conn.execute("COMMIT")
            except Exception as exc:
                try:
                    self._conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                if isinstance(exc, sqlite3.Error):
                    raise WorkerStoreError("JOB_RECOVERY_FAILURE", f"{type(exc).__name__}: {exc}") from exc
                raise
        return recovered

    # -- completion / terminal publication -------------------------------- #
    def _verify_payload_for_completion(
        self,
        payload: Mapping[str, object],
        *,
        job: JobRecord,
        fencing_token: int,
        outcome: str,
    ) -> Tuple[Optional[Dict[str, object]], str, str]:
        if not isinstance(payload, Mapping):
            return None, "", "payload must be an object"
        if payload.get("job_id") != job.job_id:
            return None, "", "payload job_id differs from job"
        attempt_block = payload.get("attempt")
        if not isinstance(attempt_block, Mapping):
            return None, "", "payload attempt block missing"
        if attempt_block.get("number") != job.attempt:
            return None, "", "payload attempt number differs from claimed attempt"
        if attempt_block.get("fencing_token") != fencing_token:
            return None, "", "payload fencing token differs from claim"
        if payload.get("state") != outcome:
            return None, "", "payload state differs from completion outcome"
        if payload.get("capture_id") != job.capture_id or payload.get("receipt_id") != job.receipt_id:
            return None, "", "payload capture/receipt differs from job"
        claimed_digest = payload.get("result_digest")
        if not isinstance(claimed_digest, str):
            return None, "", "payload result_digest missing"
        try:
            computed = compute_result_digest(payload)
        except Exception as exc:
            return None, "", f"payload not canonicalisable: {exc}"
        if computed != claimed_digest:
            return None, "", "payload result_digest does not match its content"
        return dict(payload), computed, ""

    def complete(
        self,
        job_id: str,
        *,
        fencing_token: int,
        outcome: str,
        payload: Mapping[str, object],
        now_iso: str,
        detail: str = "",
        clock=None,
        precommit_revalidate=None,
        stamp_commit_instant: bool = False,
    ) -> CompleteResult:
        """Fenced completion: publish a terminal result or record a retry state.

        Terminal publication is exactly-once: the results row is keyed by
        `job_id` and inserted in the same transaction that flips the job to its
        terminal state. Refused (nothing written) when the job is terminal, the
        state is not CLAIMED_OR_RUNNING, the fencing token is stale, or the
        lease has expired at the commit instant.

        P6-R12 (Directive 05) — commit-boundary revalidation:
        * when a trusted `clock` is supplied, the commit instant is sampled
          INSIDE the `BEGIN IMMEDIATE` transaction (never earlier, e.g. before
          a publication hook); the lease expiry and all timestamps use it;
        * `precommit_revalidate(job) -> (ok, code, detail)` runs inside the
          transaction before any write; a refusal rolls back (no publication).
        """
        if outcome not in TERMINAL_STATES and outcome not in (STATE_RETRY, STATE_UNAVAILABLE):
            return CompleteResult(False, "ILLEGAL_OUTCOME", f"outcome {outcome!r} not allowed")
        if clock is None:
            now = parse_utc(now_iso)
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                if clock is not None:
                    try:
                        now_iso = _utc_iso(clock.now())
                    except Exception as exc:
                        self._conn.execute("ROLLBACK")
                        return CompleteResult(
                            False, "INVALID_TRUSTED_TIME", f"{type(exc).__name__}: {exc}"
                        )
                    now = parse_utc(now_iso)
                row = self._conn.execute(
                    "SELECT * FROM inference_jobs WHERE job_id=?", (job_id,)
                ).fetchone()
                if row is None:
                    self._conn.execute("ROLLBACK")
                    return CompleteResult(False, "JOB_NOT_FOUND", f"no job {job_id!r}")
                job = self._row_to_job(row)
                if job.terminal or job.state in TERMINAL_STATES:
                    self._conn.execute("ROLLBACK")
                    return CompleteResult(False, "ALREADY_TERMINAL", f"job already terminal ({job.state})", job=job)
                if job.state != STATE_CLAIMED:
                    self._conn.execute("ROLLBACK")
                    return CompleteResult(False, "ILLEGAL_TRANSITION", f"state {job.state!r} cannot complete", job=job)
                if fencing_token != job.fencing_token:
                    self._event(job_id, now_iso, "FENCED_OUT_PUBLICATION_REFUSED", job.state, job.state,
                                fencing_token=fencing_token, attempt=job.attempt, detail="stale fencing token")
                    self._conn.execute("COMMIT")
                    return CompleteResult(False, "FENCED_OUT", "fencing token is not current", job=job)
                if job.lease_expires_at_utc is not None and now >= parse_utc(job.lease_expires_at_utc):
                    self._event(job_id, now_iso, "LEASE_EXPIRED_PUBLICATION_REFUSED", job.state, job.state,
                                fencing_token=fencing_token, attempt=job.attempt, detail="lease expired")
                    self._conn.execute("COMMIT")
                    return CompleteResult(False, "LEASE_EXPIRED_FENCED_OUT", "lease expired before publication", job=job)
                if precommit_revalidate is not None:
                    try:
                        ok, code, det = precommit_revalidate(job, now_iso)
                    except Exception as exc:
                        ok, code, det = False, "PRECOMMIT_REVALIDATION_ERROR", f"{type(exc).__name__}: {exc}"
                    if not ok:
                        self._conn.execute("ROLLBACK")
                        return CompleteResult(
                            False, code or "PRECOMMIT_REVALIDATION_REFUSED", det, job=job
                        )
                payload_to_verify = payload
                if stamp_commit_instant and clock is not None:
                    # R12: the payload's completion instant is the COMMIT instant
                    # sampled inside this transaction, never an earlier sample.
                    try:
                        stamped = json.loads(json.dumps(dict(payload), sort_keys=True, ensure_ascii=False))
                    except Exception as exc:
                        self._conn.execute("ROLLBACK")
                        return CompleteResult(
                            False, "RESULT_DIGEST_MISMATCH",
                            f"payload not serialisable for commit-instant stamping: {exc}", job=job,
                        )
                    att = stamped.get("attempt") if isinstance(stamped, dict) else None
                    if isinstance(att, dict):
                        att["completed_at_utc"] = now_iso
                        stamped = seal_result_payload(stamped)
                        payload_to_verify = stamped

                checked, digest, err = self._verify_payload_for_completion(
                    payload_to_verify, job=job, fencing_token=fencing_token, outcome=outcome
                )
                if checked is None:
                    self._conn.execute("ROLLBACK")
                    return CompleteResult(False, "RESULT_DIGEST_MISMATCH", err, job=job)

                reason_code = str(checked.get("failure", {}).get("reason_code", "")) if isinstance(checked.get("failure"), Mapping) else ""
                if outcome in TERMINAL_STATES:
                    existing = self._conn.execute(
                        "SELECT * FROM inference_results WHERE job_id=?", (job_id,)
                    ).fetchone()
                    if existing is not None:
                        self._conn.execute("COMMIT")
                        rec = self._row_to_result(existing)
                        return CompleteResult(False, "ALREADY_PUBLISHED", "terminal result already published",
                                              job=job, payload=self._safe_payload(rec.payload_json),
                                              result_digest=rec.result_digest)
                    payload_json = json.dumps(checked, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
                    try:
                        self._conn.execute(
                            "INSERT INTO inference_results (job_id, state, result_contract_version, "
                            "result_digest, payload_json, published_at_utc, published_attempt, "
                            "fencing_token, worker_id) VALUES (?,?,?,?,?,?,?,?,?)",
                            (
                                job_id, outcome,
                                str(checked.get("result_contract_version", RESULT_CONTRACT_VERSION)),
                                digest, payload_json, now_iso, job.attempt, fencing_token,
                                str(checked.get("attempt", {}).get("worker_id", "")),
                            ),
                        )
                    except sqlite3.IntegrityError:
                        existing = self._conn.execute(
                            "SELECT * FROM inference_results WHERE job_id=?", (job_id,)
                        ).fetchone()
                        self._conn.execute("COMMIT")
                        rec = self._row_to_result(existing) if existing is not None else None
                        return CompleteResult(False, "ALREADY_PUBLISHED", "terminal result already published",
                                              job=job, payload=self._safe_payload(rec.payload_json) if rec else None,
                                              result_digest=rec.result_digest if rec else "")
                    self._conn.execute(
                        "UPDATE inference_jobs SET state=?, terminal=1, lease_id=NULL, worker_id=?, "
                        "lease_expires_at_utc=NULL, reason_code=?, detail=?, updated_at_utc=? WHERE job_id=?",
                        (outcome, job.worker_id or "", reason_code, detail, now_iso, job_id),
                    )
                    self._event(job_id, now_iso, "TERMINAL_RESULT_PUBLISHED", STATE_CLAIMED, outcome,
                                fencing_token=fencing_token, attempt=job.attempt,
                                worker_id=job.worker_id or "", detail=reason_code)
                    self._finish_attempt(job_id, job.attempt, now_iso, outcome, reason_code, detail)
                    row = self._conn.execute(
                        "SELECT * FROM inference_jobs WHERE job_id=?", (job_id,)
                    ).fetchone()
                    self._conn.execute("COMMIT")
                    return CompleteResult(True, "OK", "", job=self._row_to_job(row), published=True,
                                          payload=checked, result_digest=digest)

                # Non-terminal retryable outcome: no result row is ever written.
                self._conn.execute(
                    "UPDATE inference_jobs SET state=?, terminal=0, lease_id=NULL, worker_id=NULL, "
                    "lease_expires_at_utc=NULL, reason_code=?, detail=?, updated_at_utc=? WHERE job_id=?",
                    (outcome, reason_code, detail, now_iso, job_id),
                )
                self._event(job_id, now_iso, "ATTEMPT_ENDED_RETRYABLE", STATE_CLAIMED, outcome,
                            fencing_token=fencing_token, attempt=job.attempt,
                            worker_id=job.worker_id or "", detail=reason_code)
                self._finish_attempt(job_id, job.attempt, now_iso, outcome, reason_code, detail)
                row = self._conn.execute(
                    "SELECT * FROM inference_jobs WHERE job_id=?", (job_id,)
                ).fetchone()
                self._conn.execute("COMMIT")
                return CompleteResult(True, "OK", "", job=self._row_to_job(row), published=False,
                                      payload=checked, result_digest="")
            except WorkerStoreError:
                try:
                    self._conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise
            except Exception as exc:
                try:
                    self._conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                if isinstance(exc, sqlite3.Error):
                    raise WorkerStoreError("JOB_COMPLETE_FAILURE", f"{type(exc).__name__}: {exc}") from exc
                raise

    def _finish_attempt(self, job_id: str, attempt: int, now_iso: str,
                        outcome: str, reason_code: str, detail: str) -> None:
        self._conn.execute(
            "UPDATE inference_job_attempts SET finished_at_utc=?, outcome=?, reason_code=?, detail=? "
            "WHERE job_id=? AND attempt=? AND finished_at_utc IS NULL",
            (now_iso, outcome, reason_code, detail, job_id, attempt),
        )

    def publish_terminal_failure(
        self,
        job_id: str,
        *,
        payload: Mapping[str, object],
        now_iso: str,
    ) -> CompleteResult:
        """Publish a reserved TERMINAL_FAILURE (e.g. attempts exhausted) without a lease.

        Allowed only while the job is non-terminal in a claimable (retryable)
        state — never while another worker holds a live lease. Exactly-once by
        the results PRIMARY KEY.
        """
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                row = self._conn.execute(
                    "SELECT * FROM inference_jobs WHERE job_id=?", (job_id,)
                ).fetchone()
                if row is None:
                    self._conn.execute("ROLLBACK")
                    return CompleteResult(False, "JOB_NOT_FOUND", f"no job {job_id!r}")
                job = self._row_to_job(row)
                if job.terminal or job.state in TERMINAL_STATES:
                    self._conn.execute("ROLLBACK")
                    return CompleteResult(False, "ALREADY_TERMINAL", f"job already terminal ({job.state})", job=job)
                if job.state not in CLAIMABLE_STATES:
                    self._conn.execute("ROLLBACK")
                    return CompleteResult(False, "ILLEGAL_TRANSITION",
                                          f"state {job.state!r} is not a retryable state", job=job)
                if payload.get("state") != STATE_TERMINAL_FAILURE:
                    self._conn.execute("ROLLBACK")
                    return CompleteResult(False, "RESULT_DIGEST_MISMATCH", "payload state must be TERMINAL_FAILURE", job=job)
                if payload.get("job_id") != job_id:
                    self._conn.execute("ROLLBACK")
                    return CompleteResult(False, "RESULT_DIGEST_MISMATCH", "payload job_id differs", job=job)
                claimed_digest = payload.get("result_digest")
                try:
                    digest = compute_result_digest(payload)
                except Exception as exc:
                    self._conn.execute("ROLLBACK")
                    return CompleteResult(False, "RESULT_DIGEST_MISMATCH", f"payload not canonicalisable: {exc}", job=job)
                if not isinstance(claimed_digest, str) or claimed_digest != digest:
                    self._conn.execute("ROLLBACK")
                    return CompleteResult(False, "RESULT_DIGEST_MISMATCH", "payload digest mismatch", job=job)
                existing = self._conn.execute(
                    "SELECT * FROM inference_results WHERE job_id=?", (job_id,)
                ).fetchone()
                if existing is not None:
                    self._conn.execute("COMMIT")
                    rec = self._row_to_result(existing)
                    return CompleteResult(False, "ALREADY_PUBLISHED", "terminal result already published",
                                          job=job, payload=self._safe_payload(rec.payload_json),
                                          result_digest=rec.result_digest)
                payload_dict = dict(payload)
                payload_json = json.dumps(payload_dict, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
                try:
                    self._conn.execute(
                        "INSERT INTO inference_results (job_id, state, result_contract_version, "
                        "result_digest, payload_json, published_at_utc, published_attempt, "
                        "fencing_token, worker_id) VALUES (?,?,?,?,?,?,?,?,?)",
                        (
                            job_id, STATE_TERMINAL_FAILURE,
                            str(payload_dict.get("result_contract_version", RESULT_CONTRACT_VERSION)),
                            digest, payload_json, now_iso, job.attempt, job.fencing_token,
                            str(payload_dict.get("attempt", {}).get("worker_id", "")),
                        ),
                    )
                except sqlite3.IntegrityError:
                    existing = self._conn.execute(
                        "SELECT * FROM inference_results WHERE job_id=?", (job_id,)
                    ).fetchone()
                    self._conn.execute("COMMIT")
                    rec = self._row_to_result(existing) if existing is not None else None
                    return CompleteResult(False, "ALREADY_PUBLISHED", "terminal result already published",
                                          job=job, payload=self._safe_payload(rec.payload_json) if rec else None,
                                          result_digest=rec.result_digest if rec else "")
                failure = payload_dict.get("failure") or {}
                reason_code = str(failure.get("reason_code", "")) if isinstance(failure, Mapping) else ""
                self._conn.execute(
                    "UPDATE inference_jobs SET state=?, terminal=1, lease_id=NULL, worker_id=NULL, "
                    "lease_expires_at_utc=NULL, reason_code=?, detail=?, updated_at_utc=? WHERE job_id=?",
                    (STATE_TERMINAL_FAILURE, reason_code,
                     str(failure.get("detail", "")) if isinstance(failure, Mapping) else "",
                     now_iso, job_id),
                )
                self._event(job_id, now_iso, "TERMINAL_RESULT_PUBLISHED", job.state, STATE_TERMINAL_FAILURE,
                            fencing_token=job.fencing_token, attempt=job.attempt, detail=reason_code)
                row = self._conn.execute(
                    "SELECT * FROM inference_jobs WHERE job_id=?", (job_id,)
                ).fetchone()
                self._conn.execute("COMMIT")
                return CompleteResult(True, "OK", "", job=self._row_to_job(row), published=True,
                                      payload=payload_dict, result_digest=digest)
            except WorkerStoreError:
                try:
                    self._conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise
            except Exception as exc:
                try:
                    self._conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                if isinstance(exc, sqlite3.Error):
                    raise WorkerStoreError("JOB_COMPLETE_FAILURE", f"{type(exc).__name__}: {exc}") from exc
                raise

    @staticmethod
    def _safe_payload(payload_json: str) -> Optional[Dict[str, object]]:
        try:
            parsed = json.loads(payload_json)
        except ValueError:
            return None
        return parsed if isinstance(parsed, dict) else None


# --------------------------------------------------------------------------- #
# Worker results
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class HandoffAcceptance:
    accepted: bool
    reason_code: str
    detail: str = ""
    job: Optional[JobRecord] = None
    created: bool = False
    revalidation: Dict[str, object] = field(default_factory=dict)
    grant_id: str = ""
    grant_authority_id: str = ""


@dataclass(frozen=True)
class WorkerRun:
    outcome: str
    reason_code: str
    detail: str = ""
    job_id: Optional[str] = None
    state: Optional[str] = None
    attempt: Optional[int] = None
    published: bool = False
    result: Optional[Dict[str, object]] = None
    result_digest: str = ""
    predictor: str = ""
    execution_class: str = ""
    accepted_handoff: bool = False


# --------------------------------------------------------------------------- #
# The worker
# --------------------------------------------------------------------------- #
class P6InferenceWorker:
    """CP03 independent inference worker: handoff -> claim -> model -> terminal result."""

    PROTOCOL_VERSION = WORKER_PROTOCOL_VERSION

    def __init__(
        self,
        *,
        byte_store: STORE.ProtectedByteStore,
        receipt_store: STORE.ReceiptStore,
        job_store: InferenceJobStore,
        clock,
        authority: Optional[ADM.OwnerCaptureAuthorityFixture] = None,
        inference_authority: Optional[ADM.OwnerInferenceGrantAuthorityFixture] = None,
        predictor=None,
        service: Optional[SVC.P6UploadIngestionService] = None,
        worker_id: str = "worker-1",
        lease_ttl_seconds: float = 300.0,
        max_attempts: int = 3,
        enforce_cpu_policy: bool = True,
        execution_mode: Optional[str] = None,
        permit_synthetic_fixture: bool = False,
        after_claim_hook=None,
        before_publish_hook=None,
        before_commit_hook=None,
        after_publish_hook=None,
    ):
        if not isinstance(job_store, InferenceJobStore):
            raise TypeError("job_store must be an InferenceJobStore")
        if inference_authority is not None and not isinstance(
            inference_authority, ADM.OwnerInferenceGrantAuthorityFixture
        ):
            raise TypeError(
                "inference_authority must be an OwnerInferenceGrantAuthorityFixture"
            )
        # P6-R13: the execution path is selected by TRUSTED configuration.
        requested_mode = execution_mode
        if requested_mode is None:
            if predictor is None or type(predictor) is ApprovedModelPredictor:
                requested_mode = EXECUTION_MODE_APPROVED
            else:
                requested_mode = EXECUTION_MODE_SYNTHETIC
        if requested_mode == EXECUTION_MODE_APPROVED:
            if predictor is None:
                predictor = ApprovedModelPredictor()
            if type(predictor) is not ApprovedModelPredictor:
                raise ValueError(
                    "approved execution mode requires the approved model predictor; "
                    "synthetic predictor injection is only allowed in the explicit test "
                    "boundary (permit_synthetic_fixture=True + execution_mode='synthetic')"
                )
            if getattr(predictor, "execution_class", None) != EXECUTION_CLASS_REAL:
                raise ValueError("approved predictor contract mismatch")
            if getattr(predictor, "requires_approved_runtime", None) is not True:
                raise ValueError("approved predictor must require the approved runtime")
        elif requested_mode == EXECUTION_MODE_SYNTHETIC:
            if not permit_synthetic_fixture:
                raise ValueError(
                    "synthetic fixture predictor injection requires the explicit test "
                    "boundary (permit_synthetic_fixture=True)"
                )
            if predictor is None:
                raise ValueError("synthetic execution mode requires an injected fixture predictor")
            if type(predictor) is ApprovedModelPredictor:
                raise ValueError("synthetic execution mode cannot host the approved predictor")
        else:
            raise ValueError(f"unknown execution_mode {requested_mode!r}")
        self.byte_store = byte_store
        self.receipt_store = receipt_store
        self.job_store = job_store
        self.clock = clock
        self.authority = authority
        self.inference_authority = inference_authority
        self.predictor = predictor
        self.execution_mode = requested_mode
        self.permit_synthetic_fixture = bool(permit_synthetic_fixture)
        self.service = service if service is not None else SVC.P6UploadIngestionService(
            byte_store=byte_store, receipt_store=receipt_store, clock=clock,
            authority=authority, inference_authority=inference_authority,
        )
        self.worker_id = worker_id
        self.lease_ttl_seconds = float(lease_ttl_seconds)
        self.max_attempts = int(max_attempts)
        self.enforce_cpu_policy = bool(enforce_cpu_policy)
        # Test-only failpoints (crash-consistency demonstrations). None in use.
        self._after_claim_hook = after_claim_hook
        self._before_publish_hook = before_publish_hook
        # `before_commit_hook` runs AFTER the payload is built and BEFORE the
        # commit transaction samples its trusted clock (deterministic "time
        # advanced while waiting for the commit lock" failpoint, R12).
        self._before_commit_hook = before_commit_hook
        self._after_publish_hook = after_publish_hook

    # -- helpers ---------------------------------------------------------- #
    def _now_iso(self) -> str:
        return _utc_iso(self.clock.now())

    def _new_uuid(self) -> str:
        return uuid.uuid4().hex

    def recover_expired(self) -> List[str]:
        return self.job_store.recover_expired(self._now_iso())

    def _resolve_grant_authority(self, supplied):
        """Resolve the inference-grant authority for ONE worker operation.

        P6-R15 (Directive 06): the worker's CONFIGURED
        `self.inference_authority` is the only authority. A call-site argument
        may repeat the configured object (identity-equal) or be None; any
        other value is refused: a caller cannot substitute, widen or mint
        authority for an operation the configured owner authority does not
        authorize. A non-authority value keeps the defensive
        `NO_TRUSTED_INFERENCE_AUTHORITY` code.

        Returns `(authority_or_None, refusal_code_or_None)`.
        """
        configured = self.inference_authority
        if supplied is None:
            return configured, None
        if not isinstance(supplied, ADM.OwnerInferenceGrantAuthorityFixture):
            return None, "NO_TRUSTED_INFERENCE_AUTHORITY"
        if supplied is not configured:
            return None, "INFERENCE_AUTHORITY_OVERRIDE_REFUSED"
        return configured, None

    def read_terminal_result(
        self,
        job_id: str,
        *,
        grant_authority=None,
        grant_id: Optional[str] = None,
        operation: str = ADM.GRANT_OPERATION_READ_RESULT,
    ) -> ResultReadback:
        """Owner-authorized read of a persisted terminal inference result (R10).

        The caller's `job_id` is a reference, NEVER a credential. The read is
        authorized ONLY by an owner inference grant for the `read_result`
        operation (P6-R15: the operation is fixed to `read_result`; any other
        operation value is refused `READ_OPERATION_INVALID` so an `infer`
        grant can never disclose a persisted result): the scope,
        capture/receipt/object identity, crop/model version and the
        deterministic inference job id are derived from the owner's grant
        record and the trusted stores, never from a caller-supplied result
        object or handoff. The exact `read_result` grant_id must be supplied
        explicitly; a job id never triggers ambient grant discovery. The
        configured owner authority cannot be overridden at the call site
        (`INFERENCE_AUTHORITY_OVERRIDE_REFUSED`). Digest-
        verified persisted identity — including the DETERMINISTIC job identity
        re-derived from the receipt and model pin (R15) — is revalidated
        before any payload is returned; every refusal returns `found=False`
        with a machine `reason_code`.

        `InferenceJobStore.read_result()` remains the internal ADMIN
        inspection path (never reachable from a wire/handoff surface).
        """
        if not isinstance(job_id, str) or not _READ_REF.fullmatch(job_id):
            return ResultReadback(
                found=False, job_id=str(job_id),
                error="READ_NOT_AUTHORIZED: INVALID_READ_REF: job_id must be a bounded identifier",
                reason_code="INVALID_READ_REF",
            )
        if operation != ADM.GRANT_OPERATION_READ_RESULT:
            return ResultReadback(
                found=False, job_id=job_id,
                error=("READ_NOT_AUTHORIZED: READ_OPERATION_INVALID: the result read seam "
                       "is authorized only by the owner read_result operation"),
                reason_code="READ_OPERATION_INVALID",
            )
        eff_grant_authority, grant_refusal = self._resolve_grant_authority(grant_authority)
        if grant_refusal == "INFERENCE_AUTHORITY_OVERRIDE_REFUSED":
            return ResultReadback(
                found=False, job_id=job_id,
                error=("READ_NOT_AUTHORIZED: INFERENCE_AUTHORITY_OVERRIDE_REFUSED: a "
                       "caller-supplied inference authority cannot override the worker's "
                       "configured owner authority"),
                reason_code="INFERENCE_AUTHORITY_OVERRIDE_REFUSED",
            )
        if eff_grant_authority is None or not isinstance(
            eff_grant_authority, ADM.OwnerInferenceGrantAuthorityFixture
        ):
            return ResultReadback(
                found=False, job_id=job_id,
                error=("READ_NOT_AUTHORIZED: NO_TRUSTED_INFERENCE_AUTHORITY: "
                       "owner inference grant authority fixture required"),
                reason_code="NO_TRUSTED_INFERENCE_AUTHORITY",
            )
        # R15: a job id is not permission to discover whichever matching grant
        # happens to be present in the ambient authority. The owner/caller must
        # present the exact read_result grant reference explicitly.
        if not isinstance(grant_id, str) or not grant_id:
            return ResultReadback(
                found=False, job_id=job_id,
                error=("READ_NOT_AUTHORIZED: INFERENCE_GRANT_MISSING: "
                       "an explicit owner read_result grant_id is required"),
                reason_code="INFERENCE_GRANT_MISSING",
            )
        effective_grant_id = grant_id
        job = self.job_store.get_job(job_id)
        if job is None:
            return ResultReadback(found=False, job_id=job_id, error="JOB_NOT_FOUND",
                                  reason_code="JOB_NOT_FOUND")
        receipt = self.receipt_store.lookup_by_receipt_id(job.receipt_id)
        if receipt is None:
            return ResultReadback(
                found=False, job_id=job_id,
                error="RESULT_IDENTITY_MISMATCH: RECEIPT_NOT_FOUND",
                reason_code="RESULT_IDENTITY_MISMATCH",
            )
        if (
            tuple(receipt.scope) != tuple(job.scope)
            or receipt.capture_id != job.capture_id
            or receipt.bytes_sha256 != job.bytes_sha256
            or int(receipt.byte_length) != int(job.byte_length)
            or receipt.storage_object_key != job.protected_object_key
            or receipt.status != "durable"
        ):
            return ResultReadback(
                found=False, job_id=job_id,
                error="RESULT_IDENTITY_MISMATCH: receipt differs from persisted job identity",
                reason_code="RESULT_IDENTITY_MISMATCH",
            )
        # P6-R15: the persisted job row must carry the DETERMINISTIC job
        # identity derived from the receipt + its pinned model version.
        expected_job_id, expected_identity_sha256 = deterministic_job_id(
            receipt, job.expected_model_version
        )
        if (
            job.job_id != expected_job_id
            or job.job_identity_sha256 != expected_identity_sha256
        ):
            return ResultReadback(
                found=False, job_id=job_id,
                error=("RESULT_IDENTITY_MISMATCH: persisted job identity is not the "
                       "deterministic identity for its receipt and model pin"),
                reason_code="RESULT_IDENTITY_MISMATCH",
            )
        ok, code, detail, authorized_scope = ADM.check_read_authorization_inference(
            eff_grant_authority,
            grant_id=effective_grant_id,
            inference_job_id=job_id,
            receipt=receipt,
            clock=self.clock,
            authorized_operation=operation,
            model_version=job.expected_model_version,
        )
        if not ok or authorized_scope is None:
            return ResultReadback(
                found=False, job_id=job_id,
                error=f"READ_NOT_AUTHORIZED: {code}: {detail}",
                reason_code=code,
            )
        if authorized_scope.as_tuple() != tuple(job.scope):
            return ResultReadback(
                found=False, job_id=job_id,
                error=("READ_NOT_AUTHORIZED: INFERENCE_GRANT_SCOPE_MISMATCH: "
                       "owner scope differs from persisted job scope"),
                reason_code="INFERENCE_GRANT_SCOPE_MISMATCH",
            )
        if not job.terminal or job.state not in TERMINAL_STATES:
            return ResultReadback(
                found=False, job_id=job_id, state=job.state,
                error="RESULT_NOT_PUBLISHED", reason_code="RESULT_NOT_PUBLISHED",
            )
        record = self.job_store.get_result(job_id)
        readback = self.job_store.read_result(job_id)
        if not readback.found:
            return ResultReadback(
                found=False, job_id=job_id, state=job.state,
                error=readback.error or "RESULT_NOT_PUBLISHED",
                reason_code="RESULT_NOT_PUBLISHED",
            )
        if isinstance(readback.payload, dict) and record is not None:
            identity_error = self._validated_payload_identity(job, record, readback.payload)
            if identity_error is not None:
                return ResultReadback(
                    found=False, job_id=job_id, state=readback.state,
                    error=f"RESULT_IDENTITY_MISMATCH: {identity_error}",
                    stored_digest=readback.stored_digest,
                    computed_digest=readback.computed_digest,
                    reason_code="RESULT_IDENTITY_MISMATCH",
                )
        return ResultReadback(
            found=True, job_id=job_id, state=readback.state, payload=readback.payload,
            digest_ok=readback.digest_ok, stored_digest=readback.stored_digest,
            computed_digest=readback.computed_digest, error=readback.error,
            authorized=True,
            reason_code="OK" if readback.digest_ok else (readback.error or "RESULT_DIGEST_MISMATCH"),
        )

    @staticmethod
    def _validated_payload_identity(
        job: JobRecord, record: ResultRecord, payload: Mapping[str, object]
    ) -> Optional[str]:
        """Persisted payload identity must equal the persisted job/result rows."""
        if payload.get("job_id") != job.job_id:
            return "payload job_id differs from persisted job"
        if payload.get("capture_id") != job.capture_id:
            return "payload capture_id differs from persisted job"
        if payload.get("receipt_id") != job.receipt_id:
            return "payload receipt_id differs from persisted job"
        if payload.get("crop") != job.crop:
            return "payload crop differs from persisted job"
        if payload.get("expected_model_version") != job.expected_model_version:
            return "payload expected_model_version differs from persisted job"
        scope = payload.get("scope")
        if not isinstance(scope, Mapping) or (
            scope.get("tenant_id"), scope.get("farm_id"),
            scope.get("plot_id"), scope.get("crop"),
        ) != tuple(job.scope):
            return "payload scope differs from persisted job"
        jpeg = payload.get("jpeg")
        if not isinstance(jpeg, Mapping) or (
            jpeg.get("bytes_sha256") != job.bytes_sha256
            or jpeg.get("byte_length") != job.byte_length
            or jpeg.get("media_type") != job.media_type
            or jpeg.get("protected_object_key") != job.protected_object_key
        ):
            return "payload jpeg identity differs from persisted job"
        if payload.get("state") != record.state:
            return "payload state differs from published result state"
        if job.state != record.state:
            return "persisted job state differs from published result state"
        attempt = payload.get("attempt")
        if not isinstance(attempt, Mapping):
            return "payload attempt block missing"
        if attempt.get("fencing_token") != record.fencing_token:
            return "payload fencing token differs from published result"
        if str(attempt.get("worker_id", "")) != record.worker_id:
            return "payload worker id differs from published result"
        return None

    # -- execution provenance boundary (P6-R13) -------------------------- #
    @staticmethod
    def _loader_digests() -> Dict[str, str]:
        digests: Dict[str, str] = {}
        for label, module in (
            ("adapters", APPROVED_ADAPTERS),
            ("images", APPROVED_IMAGES),
            ("registry", APPROVED_REGISTRY),
        ):
            path = getattr(module, "__file__", None)
            if path and os.path.isfile(path):
                digests[label] = hashlib.sha256(Path(path).read_bytes()).hexdigest()
        return digests

    def _execution_contract(self) -> Tuple[str, str, Dict[str, object]]:
        """Derive (execution_class, predictor_name, provenance) from the TRUSTED path.

        R13: `getattr(predictor, "execution_class")` can never establish real
        execution. The worker's configured execution mode (constructor, owner
        controlled) decides the class:
          * approved mode  -> exact ApprovedModelPredictor -> ACTUAL class,
            provenance bound to the approved wrapper loader digests;
          * synthetic mode -> explicit test boundary only -> fixture class, the
            object's declared class is recorded verbatim and a mismatch is
            flagged (`declared_matches_trusted=False`), never promoted to real.
        """
        declared = getattr(self.predictor, "execution_class", None)
        declared_name = getattr(self.predictor, "name", None)
        predictor_class = type(self.predictor).__name__
        if self.execution_mode == EXECUTION_MODE_APPROVED:
            if type(self.predictor) is not ApprovedModelPredictor:
                raise ValueError(
                    "approved execution mode requires the approved model predictor"
                )
            if declared != EXECUTION_CLASS_REAL:
                raise ValueError("approved predictor contract mismatch")
            provenance = {
                "trusted_execution_path": EXECUTION_PATH_APPROVED,
                "declared_execution_class": declared,
                "declared_matches_trusted": True,
                "predictor_class": predictor_class,
                "approved_runtime_required": True,
                "cpu_policy_required": True,
                "synthetic_fixture_opt_in": False,
                "execution_mode": self.execution_mode,
                "loader_digests": self._loader_digests(),
            }
            return EXECUTION_CLASS_REAL, "ApprovedModelPredictor", provenance
        if type(self.predictor) is ApprovedModelPredictor:
            raise ValueError("synthetic execution mode cannot host the approved predictor")
        name = declared_name if isinstance(declared_name, str) and declared_name else predictor_class
        provenance = {
            "trusted_execution_path": EXECUTION_PATH_SYNTHETIC,
            "declared_execution_class": declared,
            "declared_matches_trusted": declared == EXECUTION_CLASS_FIXTURE,
            "predictor_class": predictor_class,
            "approved_runtime_required": False,
            "cpu_policy_required": False,
            "synthetic_fixture_opt_in": True,
            "execution_mode": self.execution_mode,
            "loader_digests": None,
        }
        return EXECUTION_CLASS_FIXTURE, name, provenance

    # -- model provenance (deterministic) --------------------------------- #
    def _model_provenance(self, crop: str, expected_model_version: str) -> Dict[str, object]:
        data = APPROVED_REGISTRY.read_registry()
        if crop not in APPROVED_REGISTRY.CROPS:
            raise APPROVED_REGISTRY.RegistryError(f"unsupported crop {crop!r}")
        registry_key = data["active"][crop]
        entry = data["models"][crop][registry_key]
        if entry.get("version") != expected_model_version:
            raise APPROVED_REGISTRY.RegistryError(
                f"registry active version {entry.get('version')!r} != expected {expected_model_version!r}"
            )
        registry_sha = hashlib.sha256(APPROVED_REGISTRY.REGISTRY_PATH.read_bytes()).hexdigest()

        def _file_meta(rel_path: Optional[str]) -> Optional[Dict[str, object]]:
            if not rel_path:
                return None
            resolved = APPROVED_REGISTRY.artifact_path(rel_path)
            if not resolved.is_file():
                raise APPROVED_REGISTRY.RegistryError(f"missing artifact: {rel_path}")
            digest = hashlib.sha256(resolved.read_bytes()).hexdigest()
            return {"path": rel_path, "sha256": digest, "bytes": resolved.stat().st_size}

        weights = _file_meta(entry.get("weights"))
        if weights is None or weights["sha256"] != entry.get("weights_sha256"):
            raise APPROVED_REGISTRY.RegistryError("weights artifact digest differs from registry pin")
        detector = _file_meta(entry.get("detector"))
        if entry.get("detector") is not None:
            if detector is None or detector["sha256"] != entry.get("detector_sha256"):
                raise APPROVED_REGISTRY.RegistryError("detector artifact digest differs from registry pin")
        class_names = _file_meta(entry.get("class_names"))
        implementation = _file_meta(entry.get("implementation"))
        package_dir = Path(entry.get("weights", "")).parent
        frozen_policy = None
        if (APPROVED_REGISTRY.ROOT / package_dir / "frozen_policy.json").is_file():
            resolved_policy = APPROVED_REGISTRY.artifact_path(str(package_dir / "frozen_policy.json"))
            frozen_policy = {
                "path": str(package_dir / "frozen_policy.json"),
                "sha256": hashlib.sha256(resolved_policy.read_bytes()).hexdigest(),
                "bytes": resolved_policy.stat().st_size,
            }
        portable_preprocessing = None
        if (APPROVED_REGISTRY.ROOT / package_dir / "portable_preprocessing.py").is_file():
            resolved_pre = APPROVED_REGISTRY.artifact_path(str(package_dir / "portable_preprocessing.py"))
            portable_preprocessing = {
                "path": str(package_dir / "portable_preprocessing.py"),
                "sha256": hashlib.sha256(resolved_pre.read_bytes()).hexdigest(),
                "bytes": resolved_pre.stat().st_size,
            }
        classes = list(entry["classes"])
        preprocessing = entry.get("preprocessing")
        return {
            "registry_pin": {
                "registry_path": "model_registry.json",
                "registry_sha256": registry_sha,
                "crop": crop,
                "registry_key": registry_key,
                "version": entry["version"],
                "weights_sha256": entry["weights_sha256"],
                "detector_sha256": entry.get("detector_sha256"),
            },
            "artifact_type": entry.get("adapter_type", ""),
            "architecture": entry.get("architecture", ""),
            "release_status": entry.get("release_status", ""),
            "confidence_unit": entry.get("confidence_unit", ""),
            "artifacts": {
                "weights": weights,
                "detector": detector,
                "class_names": class_names,
                "implementation": implementation,
                "frozen_policy": frozen_policy,
                "portable_preprocessing": portable_preprocessing,
            },
            "class_map": {
                "classes": classes,
                "class_count": len(classes),
                "class_map_sha256": hashlib.sha256(canonical_bytes(classes)).hexdigest(),
            },
            "preprocessing": {
                "spec": preprocessing,
                "spec_sha256": hashlib.sha256(canonical_bytes(preprocessing)).hexdigest(),
            },
            "policy": {
                "release_status": entry.get("release_status", ""),
                "frozen_policy_sha256": frozen_policy["sha256"] if frozen_policy else None,
            },
        }

    # -- prediction contract validation (no fabricated results) ----------- #
    @staticmethod
    def _validate_prediction(crop: str, expected_version: str, classes: Sequence[str],
                             prediction: object) -> Optional[str]:
        if not isinstance(prediction, dict):
            return "prediction is not an object"
        status = prediction.get("status")
        if prediction.get("crop_type") != crop:
            return f"crop_type {prediction.get('crop_type')!r} != {crop!r}"
        if prediction.get("model_version") != expected_version:
            return f"model_version {prediction.get('model_version')!r} != {expected_version!r}"
        conf = prediction.get("confidence")
        if isinstance(conf, bool) or not isinstance(conf, (int, float)) or not math.isfinite(float(conf)):
            return "confidence is not a finite number"
        if not 0.0 <= float(conf) <= 1.0:
            return "confidence outside [0,1]"
        label = prediction.get("predicted_class")
        if status == "classified":
            if label not in classes:
                return f"predicted_class {label!r} not in registry classes"
            if float(conf) <= 0.0:
                return "classified prediction must carry positive confidence"
            return None
        if status == "inconclusive":
            if label is not None:
                return "inconclusive prediction must not carry a label"
            if float(conf) != 0.0:
                return "inconclusive prediction must carry zero confidence"
            return None
        return f"unexpected prediction status {status!r}"

    # -- handoff acceptance ----------------------------------------------- #
    @staticmethod
    def _reject(reason_code: str, detail: str = "") -> HandoffAcceptance:
        return HandoffAcceptance(False, reason_code, detail)

    def accept_handoff(
        self,
        handoff,
        *,
        admission=None,
        authority=None,
        inference_authority=None,
        grant_id: Optional[str] = None,
    ) -> HandoffAcceptance:
        """Validate `p6-cp03-handoff/1.0` against the AUTHORITATIVE receipt.

        The handoff is a hint only. P6-R11 (Directive 05): the worker's byte
        retrieval is authorized by the SEPARATE owner inference grant
        (`read_bytes_for_inference`, inference-grant authority) — never by the
        upload/capture lease that authorized the original upload. The upload
        `admission`/`authority` arguments remain accepted legacy context and
        are type-checked defensively only; they cannot authorize, expire or
        block inference. The receipt and bytes come from the trusted stores,
        the handoff is compared field by field with the authoritative receipt,
        and the exact bytes fed to the model are re-validated with the
        approved decoder.
        """
        eff_authority = authority if authority is not None else self.authority
        eff_grant_authority, grant_refusal = self._resolve_grant_authority(inference_authority)
        if grant_refusal == "INFERENCE_AUTHORITY_OVERRIDE_REFUSED":
            return self._reject(
                "INFERENCE_AUTHORITY_OVERRIDE_REFUSED",
                "a caller-supplied inference authority cannot override the worker's configured owner authority",
            )
        if not isinstance(handoff, dict):
            return self._reject("HANDOFF_INVALID", "handoff must be an object")
        if handoff.get("handoff_version") != HANDOFF_VERSION:
            return self._reject("HANDOFF_INVALID", f"handoff_version must be {HANDOFF_VERSION!r}")
        if handoff.get("classification") != "PROPOSED_NOT_EXECUTED":
            return self._reject("HANDOFF_INVALID", "classification must be PROPOSED_NOT_EXECUTED")
        for key in _HANDOFF_FORBIDDEN_KEYS:
            if key in handoff:
                return self._reject("HANDOFF_CARRIES_INFERENCE_RESULT",
                                    f"handoff must not carry inference result key {key!r}")
        if handoff.get("inference_state") != "NOT_STARTED":
            return self._reject("HANDOFF_CARRIES_INFERENCE_STATE",
                                "handoff inference_state must be NOT_STARTED")
        if handoff.get("receipt_status") != "durable":
            return self._reject("HANDOFF_INVALID", "handoff receipt_status must be durable")
        if handoff.get("receipt_identity_policy") != STORE.RECEIPT_IDENTITY_POLICY_VERSION:
            return self._reject("HANDOFF_INVALID", "handoff receipt_identity_policy not recognised")
        if list(handoff.get("receipt_identity_fields") or []) != list(STORE.RECEIPT_IDENTITY_FIELDS):
            return self._reject("HANDOFF_INVALID", "handoff receipt_identity_fields differ from policy")
        requires = handoff.get("requires_worker_revalidation")
        if not isinstance(requires, list) or not requires:
            return self._reject("HANDOFF_INVALID", "requires_worker_revalidation must be a non-empty list")
        receipt_id = handoff.get("receipt_id")
        capture_id = handoff.get("capture_id")
        if not isinstance(receipt_id, str) or not _READ_REF.fullmatch(receipt_id):
            return self._reject("HANDOFF_INVALID", "handoff receipt_id is not a bounded identifier")
        if not isinstance(capture_id, str) or not _READ_REF.fullmatch(capture_id):
            return self._reject("HANDOFF_INVALID", "handoff capture_id is not a bounded identifier")
        # Legacy upload-layer context: defensive type checks only. The upload
        # admission / capture authority NEVER authorizes or blocks inference
        # (P6-R11 separation); the inference grant below is the sole authority.
        if admission is not None and not isinstance(admission, ADM.TrustedCaptureAdmission):
            return self._reject("NO_TRUSTED_ADMISSION_CONTEXT",
                                "legacy admission context must be a TrustedCaptureAdmission")
        if eff_authority is not None and not isinstance(eff_authority, ADM.OwnerCaptureAuthorityFixture):
            return self._reject("NO_TRUSTED_AUTHORITY", "legacy authority must be the owner capture fixture")
        if eff_grant_authority is None or not isinstance(
            eff_grant_authority, ADM.OwnerInferenceGrantAuthorityFixture
        ):
            return self._reject("NO_TRUSTED_INFERENCE_AUTHORITY",
                                "owner inference grant authority fixture required")

        # 1. Authoritative receipt row from the trusted store (never the handoff).
        receipt = self.receipt_store.lookup_by_receipt_id(receipt_id)
        if receipt is None:
            return self._reject("RECEIPT_NOT_FOUND", "authoritative receipt lookup failed")
        if receipt.status != "durable":
            return self._reject("RECEIPT_NOT_DURABLE", f"receipt status {receipt.status!r}")

        # 2. Identity comparison under the ONE receipt identity policy
        # (P6-R14: STORE.RECEIPT_IDENTITY_FIELDS / identity_mismatch_fields).
        # ONLY the policy fields participate. Legacy upload-layer context the
        # handoff happens to carry (lease_id, authority_id) and the receipt
        # status are NOT receipt identity: they can neither authorize nor
        # refuse inference (P6-R11 separation), and a worker configured with
        # only the owner inference authority must accept a valid handoff.
        given_scope = handoff.get("scope")
        if isinstance(given_scope, Mapping):
            given_scope_identity = (
                given_scope.get("tenant_id"), given_scope.get("farm_id"),
                given_scope.get("plot_id"), given_scope.get("crop"),
            )
        else:
            given_scope_identity = given_scope
        handoff_identity = {
            "scope": given_scope_identity,
            "capture_id": handoff.get("capture_id"),
            "job_id": handoff.get("job_id"),
            "node_id": handoff.get("node_id"),
            "boot_id": handoff.get("boot_id"),
            "binding_revision": handoff.get("binding_revision"),
            "protocol_version": handoff.get("protocol_version"),
            "image_contract_version": handoff.get("image_contract_version"),
            "media_type": handoff.get("media_type"),
            "byte_length": handoff.get("byte_length"),
            "bytes_sha256": handoff.get("bytes_sha256"),
            "storage_object_key": handoff.get("protected_object_key"),
        }
        mismatches = STORE.identity_mismatch_fields(
            handoff_identity, STORE.receipt_identity_of(receipt)
        )
        if mismatches:
            return self._reject(
                "HANDOFF_RECEIPT_MISMATCH",
                "handoff differs from the authoritative receipt identity at fields: "
                + ", ".join(mismatches),
            )

        # 3. Model pin must equal the active registry entry for the crop.
        crop = receipt.scope[3]
        try:
            registry_key, entry = APPROVED_REGISTRY.select_model(crop)
        except Exception as exc:
            return self._reject("MODEL_VERSION_NOT_APPROVED", f"{type(exc).__name__}: {exc}")
        expected_version = entry.get("version")
        if handoff.get("expected_model_version") != expected_version:
            return self._reject("HANDOFF_MODEL_VERSION_MISMATCH",
                                "handoff expected_model_version differs from the active registry model")
        if ADM.REGISTRY_ACTIVE_VERSIONS.get(crop) != expected_version:
            return self._reject("MODEL_VERSION_NOT_REGISTRY_ACTIVE",
                                "recipient lane pin differs from the active registry model")

        # 4. Deterministic job identity (independent of handoff/clock/worker).
        job_id, identity_sha256 = deterministic_job_id(receipt, expected_version)

        # 5. Resolve one grant reference from the worker's already-configured
        # owner authority (or use an explicitly supplied id), then pass that
        # exact id into the service seam. The service never discovers a grant
        # from an ambient job id; unconfigured direct service calls may still
        # use an explicit owner authority plus explicit grant id (R15-E).
        resolved_grant_id = grant_id
        if resolved_grant_id is None:
            resolved_grant = eff_grant_authority.find_grant_for_job(
                job_id, operation=ADM.GRANT_OPERATION_INFER,
            )
            resolved_grant_id = resolved_grant.grant_id if resolved_grant is not None else ""
        if not resolved_grant_id:
            return self._reject(
                "INFERENCE_GRANT_MISSING", "no explicit owner inference grant id is available",
            )

        # Worker byte retrieval through the SEPARATE inference-grant seam
        # (P6-R11): the owner grant authorizes this inference operation; the
        # upload lease/capture authorization is not consulted. Any refusal
        # returns the specific machine code and NO job is registered.
        try:
            data = self.service.read_bytes_for_inference(
                grant_authority=eff_grant_authority,
                grant_id=resolved_grant_id,
                receipt_id=receipt_id,
                inference_job_id=job_id,
                authorized_operation=ADM.GRANT_OPERATION_INFER,
                model_version=expected_version,
            )
        except STORE.StorageError as exc:
            return self._reject(exc.code, exc.detail)
        except Exception as exc:  # fail closed on anything unexpected
            return self._reject("AUTHORITATIVE_READ_FAILED", f"{type(exc).__name__}: {exc}")
        if len(data) != receipt.byte_length:
            return self._reject("BYTES_LENGTH_MISMATCH",
                                f"reread bytes length {len(data)} != receipt {receipt.byte_length}")
        if hashlib.sha256(data).hexdigest() != receipt.bytes_sha256:
            return self._reject("BYTES_DIGEST_MISMATCH", "reread bytes digest differs from receipt")

        # 6. Re-validate the exact bytes with the approved decoder.
        jpeg = JPEG.inspect_jpeg_bytes(
            data, expected_length=receipt.byte_length, expected_sha256=receipt.bytes_sha256
        )
        if not jpeg.accepted:
            return self._reject("BYTES_REJECTED_BY_APPROVED_DECODER",
                                f"{jpeg.reason_code}: {jpeg.detail}")

        # 7. Durable registration of the deterministic job identity.
        try:
            job, created = self.job_store.register_job(
                job_id=job_id,
                job_identity_sha256=identity_sha256,
                receipt=receipt,
                expected_model_version=expected_version,
                handoff_version=HANDOFF_VERSION,
                receipt_identity_policy=STORE.RECEIPT_IDENTITY_POLICY_VERSION,
                now_iso=self._now_iso(),
            )
        except WorkerStoreError as exc:
            return self._reject(exc.code, exc.detail)
        revalidation = {
            "authoritative_reread": True,
            "inference_grant": {
                "authority_id": getattr(eff_grant_authority, "authority_id", ""),
                "grant_id": resolved_grant_id,
                "authorized_operation": ADM.GRANT_OPERATION_INFER,
                "proposal_version": ADM.INFERENCE_GRANT_PROPOSAL_VERSION,
                "upload_authority_consulted": False,
            },
            "receipt_verified": True,
            "handoff_fields_verified": list(STORE.RECEIPT_IDENTITY_FIELDS),
            "bytes_sha256": receipt.bytes_sha256,
            "byte_length": receipt.byte_length,
            "jpeg_revalidated": True,
            "decoder": jpeg.decoder,
            "strict_probe": {
                "available": jpeg.strict_probe.get("available"),
                "status": jpeg.strict_probe.get("status"),
                "warnings": jpeg.strict_probe.get("warnings"),
                "library_sha256": (jpeg.strict_probe.get("abi") or {}).get("library_sha256"),
                "abi_ok": (jpeg.strict_probe.get("abi") or {}).get("abi_ok"),
            },
            "registry_key": registry_key,
            "expected_model_version": expected_version,
            "job_identity_sha256": identity_sha256,
        }
        return HandoffAcceptance(
            True, "OK", "", job=job, created=created, revalidation=revalidation,
            grant_id=resolved_grant_id,
            grant_authority_id=str(getattr(eff_grant_authority, "authority_id", "")),
        )

    # -- payload construction --------------------------------------------- #
    def _build_payload(
        self,
        job: JobRecord,
        *,
        state: str,
        attempt: int,
        fencing_token: int,
        worker_id: str,
        lease_id: Optional[str],
        started_at_utc: str,
        completed_at_utc: str,
        model: Optional[Dict[str, object]],
        runtime: Optional[Dict[str, object]],
        prediction: Optional[Dict[str, object]],
        decode: Optional[Dict[str, object]],
        failure: Optional[Dict[str, object]],
        execution_class: Optional[str] = None,
        predictor_name: Optional[str] = None,
        execution_provenance: Optional[Dict[str, object]] = None,
        grant_binding: Optional[Dict[str, object]] = None,
    ) -> Dict[str, object]:
        # P6-R13: the execution class/name come from the TRUSTED execution
        # contract (configured mode), never from an attribute declared on the
        # injected predictor object.
        if execution_class is None or predictor_name is None:
            execution_class, predictor_name, derived = self._execution_contract()
            if execution_provenance is None:
                execution_provenance = derived
        return seal_result_payload({
            "result_contract_version": RESULT_CONTRACT_VERSION,
            "execution_class": execution_class,
            "predictor": predictor_name,
            "execution": execution_provenance or {},
            "inference_grant": grant_binding or {},
            "state": state,
            "job_id": job.job_id,
            "capture_id": job.capture_id,
            "receipt_id": job.receipt_id,
            "scope": {
                "tenant_id": job.scope[0], "farm_id": job.scope[1],
                "plot_id": job.scope[2], "crop": job.scope[3],
            },
            "crop": job.crop,
            "expected_model_version": job.expected_model_version,
            "jpeg": {
                "bytes_sha256": job.bytes_sha256,
                "byte_length": job.byte_length,
                "media_type": job.media_type,
                "protected_object_key": job.protected_object_key,
            },
            "model": model,
            "runtime": runtime,
            "attempt": {
                "number": attempt,
                "fencing_token": fencing_token,
                "worker_id": worker_id,
                "lease_id": lease_id,
                "started_at_utc": started_at_utc,
                "completed_at_utc": completed_at_utc,
            },
            "prediction": prediction,
            "decode": decode,
            "failure": failure,
        })

    # -- process ---------------------------------------------------------- #
    def process(
        self,
        handoff,
        *,
        admission=None,
        worker_id: Optional[str] = None,
        lease_ttl_seconds: Optional[float] = None,
        authority=None,
        inference_authority=None,
        grant_id: Optional[str] = None,
    ) -> WorkerRun:
        """Run the full worker path for one handoff (idempotent by job identity).

        P6-R13: the execution class/provenance comes from the TRUSTED execution
        contract (configured mode), never from the injected predictor object.
        P6-R11: `admission`/`authority` (upload layer) are legacy optional
        context; the inference grant authority authorizes the worker.
        """
        wid = worker_id or self.worker_id
        ttl = self.lease_ttl_seconds if lease_ttl_seconds is None else float(lease_ttl_seconds)
        eff_authority = authority if authority is not None else self.authority
        eff_grant_authority, grant_refusal = self._resolve_grant_authority(inference_authority)
        try:
            execution_class, predictor_name, execution_provenance = self._execution_contract()
        except ValueError as exc:
            return WorkerRun(
                outcome="REFUSED", reason_code="EXECUTION_MODE_VIOLATION", detail=str(exc),
            )
        if grant_refusal == "INFERENCE_AUTHORITY_OVERRIDE_REFUSED":
            return WorkerRun(
                outcome="REJECTED", reason_code="INFERENCE_AUTHORITY_OVERRIDE_REFUSED",
                detail=("a caller-supplied inference authority cannot override the worker's "
                        "configured owner authority"),
                predictor=predictor_name, execution_class=execution_class,
            )

        acceptance = self.accept_handoff(
            handoff, admission=admission, authority=eff_authority,
            inference_authority=eff_grant_authority, grant_id=grant_id,
        )
        if not acceptance.accepted or acceptance.job is None:
            return WorkerRun(
                outcome="REJECTED", reason_code=acceptance.reason_code, detail=acceptance.detail,
                predictor=predictor_name, execution_class=execution_class,
            )
        job = acceptance.job
        grant_binding = {
            "proposal_version": ADM.INFERENCE_GRANT_PROPOSAL_VERSION,
            "authority_id": acceptance.grant_authority_id,
            "grant_id": acceptance.grant_id,
            "authorized_operation": ADM.GRANT_OPERATION_INFER,
            "upload_authority_consulted": False,
            "commit_boundary_revalidation": "required_before_publication",
        }
        return self._execute_job(
            job, worker_id=wid, lease_ttl_seconds=ttl, authority=eff_authority,
            inference_authority=eff_grant_authority,
            grant_id=acceptance.grant_id or (grant_id or ""),
            grant_binding=grant_binding, predictor_name=predictor_name,
            execution_class=execution_class, execution_provenance=execution_provenance,
        )

    def process_persisted_job(
        self,
        job_id: str,
        *,
        worker_id: Optional[str] = None,
        lease_ttl_seconds: Optional[float] = None,
        inference_authority=None,
    ) -> WorkerRun:
        """Consume a PERSISTED registered job without any untrusted handoff (CP04).

        The independent consumer process re-reads the durable job row from the
        trusted job store by id (never re-supplies a handoff), re-authorizes via
        the owner inference grant (inference job identity = persisted job id,
        receipt re-read from the trusted store), then claims and executes.
        P6-R11/R12/R13 all apply unchanged.
        """
        wid = worker_id or self.worker_id
        ttl = self.lease_ttl_seconds if lease_ttl_seconds is None else float(lease_ttl_seconds)
        eff_grant_authority, grant_refusal = self._resolve_grant_authority(inference_authority)
        try:
            execution_class, predictor_name, execution_provenance = self._execution_contract()
        except ValueError as exc:
            return WorkerRun(
                outcome="REFUSED", reason_code="EXECUTION_MODE_VIOLATION", detail=str(exc),
            )
        if grant_refusal == "INFERENCE_AUTHORITY_OVERRIDE_REFUSED":
            return WorkerRun(
                outcome="REJECTED", reason_code="INFERENCE_AUTHORITY_OVERRIDE_REFUSED",
                detail=("a caller-supplied inference authority cannot override the worker's "
                        "configured owner authority"),
                predictor=predictor_name, execution_class=execution_class,
            )
        if not isinstance(job_id, str) or not _READ_REF.fullmatch(job_id):
            return WorkerRun(
                outcome="REJECTED", reason_code="INVALID_JOB_ID",
                detail="job_id must be a bounded identifier",
                predictor=predictor_name, execution_class=execution_class,
            )
        job = self.job_store.get_job(job_id)
        if job is None:
            return WorkerRun(
                outcome="REJECTED", reason_code="JOB_NOT_FOUND",
                detail=f"no persisted inference job {job_id!r}",
                predictor=predictor_name, execution_class=execution_class,
            )
        if eff_grant_authority is None or not isinstance(
            eff_grant_authority, ADM.OwnerInferenceGrantAuthorityFixture
        ):
            return WorkerRun(
                outcome="REJECTED", reason_code="NO_TRUSTED_INFERENCE_AUTHORITY",
                detail="owner inference grant authority fixture required",
                job_id=job.job_id, state=job.state, attempt=job.attempt,
                predictor=predictor_name, execution_class=execution_class,
            )
        # Revalidate the persisted job against the trusted receipt + its crop's
        # active model pin (the persisted row is the trusted anchor; no wire).
        receipt = self.receipt_store.lookup_by_receipt_id(job.receipt_id)
        if receipt is None or receipt.status != "durable":
            return WorkerRun(
                outcome="REJECTED", reason_code="RECEIPT_NOT_FOUND",
                detail="persisted job receipt not durable/absent",
                job_id=job.job_id, state=job.state, attempt=job.attempt,
                predictor=predictor_name, execution_class=execution_class,
            )
        if (
            tuple(receipt.scope) != tuple(job.scope)
            or receipt.capture_id != job.capture_id
            or receipt.bytes_sha256 != job.bytes_sha256
            or int(receipt.byte_length) != int(job.byte_length)
            or receipt.storage_object_key != job.protected_object_key
        ):
            return WorkerRun(
                outcome="REJECTED", reason_code="PERSISTED_JOB_IDENTITY_MISMATCH",
                detail="persisted job row differs from the authoritative receipt",
                job_id=job.job_id, state=job.state, attempt=job.attempt,
                predictor=predictor_name, execution_class=execution_class,
            )
        try:
            _registry_key, entry = APPROVED_REGISTRY.select_model(job.crop)
        except Exception as exc:
            return WorkerRun(
                outcome="REJECTED", reason_code="MODEL_VERSION_NOT_APPROVED",
                detail=f"{type(exc).__name__}: {exc}",
                job_id=job.job_id, state=job.state, attempt=job.attempt,
                predictor=predictor_name, execution_class=execution_class,
            )
        if entry.get("version") != job.expected_model_version:
            return WorkerRun(
                outcome="REJECTED", reason_code="MODEL_VERSION_NOT_REGISTRY_ACTIVE",
                detail="persisted job model pin differs from the active registry model",
                job_id=job.job_id, state=job.state, attempt=job.attempt,
                predictor=predictor_name, execution_class=execution_class,
            )
        # P6-R15: the persisted row must carry the DETERMINISTIC job identity
        # re-derived from the TRUSTED receipt and model pin. A row whose id or
        # job_identity_sha256 was tampered with is refused, never consumed.
        expected_job_id, expected_identity_sha256 = deterministic_job_id(
            receipt, job.expected_model_version
        )
        if (
            job.job_id != expected_job_id
            or job.job_identity_sha256 != expected_identity_sha256
        ):
            return WorkerRun(
                outcome="REJECTED", reason_code="PERSISTED_JOB_IDENTITY_MISMATCH",
                detail=("persisted job identity is not the deterministic identity for its "
                        "receipt and model pin"),
                job_id=job.job_id, state=job.state, attempt=job.attempt,
                predictor=predictor_name, execution_class=execution_class,
            )
        grant = eff_grant_authority.find_grant_for_job(
            job.job_id, operation=ADM.GRANT_OPERATION_INFER
        )
        if grant is None:
            return WorkerRun(
                outcome="REJECTED", reason_code="INFERENCE_GRANT_MISSING",
                detail="no inference grant id supplied",
                job_id=job.job_id, state=job.state, attempt=job.attempt,
                predictor=predictor_name, execution_class=execution_class,
            )
        ok, code, detail, scope = ADM.check_read_authorization_inference(
            eff_grant_authority,
            grant_id=grant.grant_id,
            inference_job_id=job.job_id,
            receipt=receipt,
            clock=self.clock,
            authorized_operation=ADM.GRANT_OPERATION_INFER,
            model_version=job.expected_model_version,
        )
        if not ok or scope is None:
            return WorkerRun(
                outcome="REJECTED", reason_code=code, detail=detail,
                job_id=job.job_id, state=job.state, attempt=job.attempt,
                predictor=predictor_name, execution_class=execution_class,
            )
        if scope.as_tuple() != tuple(job.scope):
            return WorkerRun(
                outcome="REJECTED", reason_code="INFERENCE_GRANT_SCOPE_MISMATCH",
                detail="owner scope differs from persisted job scope",
                job_id=job.job_id, state=job.state, attempt=job.attempt,
                predictor=predictor_name, execution_class=execution_class,
            )
        resolved_grant_id = grant.grant_id
        grant_binding = {
            "proposal_version": ADM.INFERENCE_GRANT_PROPOSAL_VERSION,
            "authority_id": str(getattr(eff_grant_authority, "authority_id", "")),
            "grant_id": resolved_grant_id,
            "authorized_operation": ADM.GRANT_OPERATION_INFER,
            "upload_authority_consulted": False,
            "commit_boundary_revalidation": "required_before_publication",
            "consumed_from_persisted_job": True,
        }
        return self._execute_job(
            job, worker_id=wid, lease_ttl_seconds=ttl, authority=self.authority,
            inference_authority=eff_grant_authority, grant_id=resolved_grant_id,
            grant_binding=grant_binding, predictor_name=predictor_name,
            execution_class=execution_class, execution_provenance=execution_provenance,
        )

    def _execute_job(
        self,
        job: JobRecord,
        *,
        worker_id: str,
        lease_ttl_seconds: float,
        authority=None,
        inference_authority=None,
        grant_id: str = "",
        grant_binding: Optional[Dict[str, object]] = None,
        predictor_name: str,
        execution_class: str,
        execution_provenance: Dict[str, object],
        accepted: bool = True,
    ) -> WorkerRun:
        """Claim + execute + finish a REGISTERED job (shared by process paths)."""
        wid = worker_id
        ttl = lease_ttl_seconds
        eff_grant_authority, grant_refusal = self._resolve_grant_authority(inference_authority)
        if grant_refusal == "INFERENCE_AUTHORITY_OVERRIDE_REFUSED":
            return WorkerRun(
                outcome="REJECTED", reason_code="INFERENCE_AUTHORITY_OVERRIDE_REFUSED",
                detail=("a caller-supplied inference authority cannot override the worker's "
                        "configured owner authority"),
                job_id=job.job_id, state=job.state,
                predictor=predictor_name, execution_class=execution_class, accepted=accepted,
            )
        if grant_binding is None:
            grant_binding = {}
        if self.enforce_cpu_policy:
            ok, violations = cpu_policy_check()
            if not ok:
                return WorkerRun(
                    outcome="REFUSED", reason_code="RUNTIME_POLICY_VIOLATION",
                    detail="; ".join(violations), job_id=job.job_id, state=job.state,
                    predictor=predictor_name, execution_class=execution_class,
                    accepted_handoff=True,
                )

        if job.terminal or job.state in TERMINAL_STATES:
            existing = self.job_store.get_result(job.job_id)
            return WorkerRun(
                outcome="ALREADY_TERMINAL", reason_code="ALREADY_TERMINAL", detail=f"job state {job.state}",
                job_id=job.job_id, state=job.state, attempt=job.attempt, published=False,
                result=json.loads(existing.payload_json) if existing else None,
                result_digest=existing.result_digest if existing else "",
                predictor=predictor_name, execution_class=execution_class, accepted_handoff=accepted,
            )
        if job.state in CLAIMABLE_STATES and job.attempt >= self.max_attempts:
            return self._publish_attempts_exhausted(
                job, worker_id=wid, predictor_name=predictor_name,
                execution_class=execution_class, execution_provenance=execution_provenance,
                grant_binding=grant_binding,
            )

        claim_now = self._now_iso()
        claim = self.job_store.claim(job.job_id, worker_id=wid, lease_ttl_seconds=ttl, now_iso=claim_now)
        if not claim.ok or claim.job is None:
            return WorkerRun(
                outcome=claim.code, reason_code=claim.code, detail=claim.detail,
                job_id=job.job_id, state=claim.job.state if claim.job else job.state,
                attempt=claim.job.attempt if claim.job else job.attempt,
                predictor=predictor_name, execution_class=execution_class, accepted_handoff=accepted,
            )
        job = claim.job
        attempt_no = claim.attempt
        token = claim.fencing_token
        lease_id = claim.lease_id
        started_at = claim_now
        if self._after_claim_hook is not None:
            self._after_claim_hook()

        # Fresh authoritative byte read under the claim, through the SEPARATE
        # inference-grant seam (P6-R11; the upload lease is not consulted).
        try:
            data = self.service.read_bytes_for_inference(
                grant_authority=eff_grant_authority,
                grant_id=grant_id or "",
                receipt_id=job.receipt_id,
                inference_job_id=job.job_id,
                authorized_operation=ADM.GRANT_OPERATION_INFER,
                model_version=job.expected_model_version,
            )
        except STORE.StorageError as exc:
            return self._finish(
                job, outcome=STATE_TERMINAL_FAILURE, reason_code="AUTHORITATIVE_READ_REFUSED",
                detail=f"{exc.code}: {exc.detail}", attempt_no=attempt_no, token=token, worker_id=wid,
                lease_id=lease_id, started_at=started_at, model=None, runtime=None,
                prediction=None, decode=None, predictor_name=predictor_name, execution_class=execution_class,
                execution_provenance=execution_provenance, grant_authority=eff_grant_authority,
                grant_id=grant_id or "", grant_binding=grant_binding,
            )
        model: Optional[Dict[str, object]] = None
        runtime: Optional[Dict[str, object]] = None
        prediction: Optional[Dict[str, object]] = None
        decode: Optional[Dict[str, object]] = None
        failure: Optional[Dict[str, object]] = None
        outcome: str
        reason_code: str
        detail = ""
        classes: List[str] = []

        if len(data) != job.byte_length or hashlib.sha256(data).hexdigest() != job.bytes_sha256:
            outcome, reason_code = STATE_TERMINAL_FAILURE, "BYTES_DIGEST_MISMATCH"
        else:
            try:
                model = self._model_provenance(job.crop, job.expected_model_version)
                classes = list((model.get("class_map") or {}).get("classes") or [])
            except Exception as exc:
                outcome, reason_code = STATE_TERMINAL_FAILURE, "MODEL_ARTIFACT_INVALID"
                detail = f"{type(exc).__name__}: {exc}"
            if model is not None:
                try:
                    out = self.predictor.predict(crop=job.crop, raw_bytes=data)
                    prediction = out.prediction
                    decode = out.decode
                except RuntimePolicyViolation as exc:
                    outcome, reason_code = STATE_UNAVAILABLE, "RUNTIME_POLICY_VIOLATION"
                    detail = str(exc)
                except APPROVED_ADAPTERS.ModelUnavailable as exc:
                    outcome, reason_code = STATE_UNAVAILABLE, "MODEL_UNAVAILABLE"
                    detail = str(exc)
                except (ModuleNotFoundError, ImportError) as exc:
                    outcome, reason_code = STATE_UNAVAILABLE, "MODEL_RUNTIME_DEPENDENCY_MISSING"
                    detail = f"{type(exc).__name__}: {exc}"
                except APPROVED_REGISTRY.RegistryError as exc:
                    outcome, reason_code = STATE_TERMINAL_FAILURE, "MODEL_ARTIFACT_INVALID"
                    detail = str(exc)
                except APPROVED_ADAPTERS.PredictionContractError as exc:
                    outcome, reason_code = STATE_TERMINAL_FAILURE, "PREDICTION_CONTRACT_VIOLATION"
                    detail = str(exc)
                except APPROVED_IMAGES.InvalidImage as exc:
                    outcome, reason_code = STATE_TERMINAL_FAILURE, "IMAGE_REJECTED_BY_BACKEND"
                    detail = str(exc)
                except Exception as exc:
                    outcome, reason_code = STATE_RETRY, "INTERNAL_ERROR"
                    detail = f"{type(exc).__name__}: {exc}"
                else:
                    contract_error = self._validate_prediction(
                        job.crop, job.expected_model_version, classes, prediction
                    )
                    if contract_error is not None:
                        outcome, reason_code = STATE_TERMINAL_FAILURE, "PREDICTION_CONTRACT_VIOLATION"
                        detail = contract_error
                        prediction = None
                    elif not isinstance(prediction, dict):  # defensive; validation rejects
                        outcome, reason_code = STATE_TERMINAL_FAILURE, "PREDICTION_CONTRACT_VIOLATION"
                        detail = "prediction is not an object"
                        prediction = None
                    elif prediction.get("status") == "classified":
                        outcome, reason_code = STATE_SUCCEEDED, "OK"
                    elif prediction.get("status") == "inconclusive":
                        outcome, reason_code = STATE_INCONCLUSIVE, "INCONCLUSIVE_MODEL_ABSTENTION"
                    else:  # defensive: _validate_prediction already rejected others
                        outcome, reason_code = STATE_TERMINAL_FAILURE, "PREDICTION_CONTRACT_VIOLATION"
                        detail = "unexpected prediction status"
                        prediction = None
                if outcome == STATE_RETRY and attempt_no >= self.max_attempts:
                    outcome, reason_code = STATE_TERMINAL_FAILURE, "ATTEMPTS_EXHAUSTED"
                    detail = f"attempts exhausted after internal error: {detail}"
        if outcome in TERMINAL_STATES:
            failure = {"reason_code": reason_code, "detail": detail} if reason_code != "OK" else None
        else:
            failure = {"reason_code": reason_code, "detail": detail}

        return self._finish(
            job, outcome=outcome, reason_code=reason_code, detail=detail, attempt_no=attempt_no,
            token=token, worker_id=wid, lease_id=lease_id, started_at=started_at, model=model,
            runtime=runtime, prediction=prediction, decode=decode, predictor_name=predictor_name,
            execution_class=execution_class, failure=failure,
            execution_provenance=execution_provenance, grant_authority=eff_grant_authority,
            grant_id=grant_id or "", grant_binding=grant_binding,
        )

    def _finish(
        self,
        job: JobRecord,
        *,
        outcome: str,
        reason_code: str,
        detail: str,
        attempt_no: int,
        token: int,
        worker_id: str,
        lease_id: Optional[str],
        started_at: str,
        model: Optional[Dict[str, object]],
        runtime: Optional[Dict[str, object]],
        prediction: Optional[Dict[str, object]],
        decode: Optional[Dict[str, object]],
        predictor_name: str,
        execution_class: str,
        failure: Optional[Dict[str, object]] = None,
        execution_provenance: Optional[Dict[str, object]] = None,
        grant_authority=None,
        grant_id: str = "",
        grant_binding: Optional[Dict[str, object]] = None,
    ) -> WorkerRun:
        """Commit-boundary finish (P6-R12, Directive 05).

        Order (deterministic, fail-closed):
          1. build the payload with a placeholder completion instant;
          2. `before_publish_hook` (fault injection BEFORE the commit);
          3. `before_commit_hook` (deterministic "trusted clock advanced while
             waiting for the commit lock" failpoint);
          4. `complete(clock=self.clock, precommit_revalidate=...)`: the commit
             instant is sampled INSIDE the BEGIN IMMEDIATE transaction, the
             payload completion instant is stamped with that instant, and the
             precommit revalidation re-checks the LEASE/FENCE and the
             INFERENCE GRANT at the exact commit boundary. A revocation or
             expiry during inference therefore refuses publication (no result
             row, nothing written); a stale worker after takeover is fenced.
        """
        if runtime is None:
            try:
                runtime = runtime_identity()
            except Exception as exc:  # pragma: no cover - environment-level failure
                runtime = {"runtime_identity_error": f"{type(exc).__name__}: {exc}"}
        if failure is None and outcome in TERMINAL_STATES and reason_code != "OK":
            failure = {"reason_code": reason_code, "detail": detail}
        payload = self._build_payload(
            job, state=outcome, attempt=attempt_no, fencing_token=token, worker_id=worker_id,
            lease_id=lease_id, started_at_utc=started_at, completed_at_utc=started_at,
            model=model, runtime=runtime, prediction=prediction, decode=decode, failure=failure,
            execution_class=execution_class, predictor_name=predictor_name,
            execution_provenance=execution_provenance, grant_binding=grant_binding,
        )
        if self._before_publish_hook is not None:
            self._before_publish_hook()
        if self._before_commit_hook is not None:
            self._before_commit_hook()
        eff_grant_authority, grant_refusal = self._resolve_grant_authority(grant_authority)
        if grant_refusal == "INFERENCE_AUTHORITY_OVERRIDE_REFUSED":
            return WorkerRun(
                outcome="REJECTED", reason_code="INFERENCE_AUTHORITY_OVERRIDE_REFUSED",
                detail=("a caller-supplied inference authority cannot override the worker's "
                        "configured owner authority"),
                job_id=job.job_id, state=job.state,
                predictor=predictor_name, execution_class=execution_class, accepted_handoff=True,
            )

        def _precommit(job_row: JobRecord, commit_now_iso: str):
            # LEASE + FENCING at the final transaction boundary (defence in
            # depth; complete() re-checks these against the same instant).
            if job_row.fencing_token != token:
                return False, "FENCED_OUT", "fencing token is not current at the commit boundary"
            if job_row.lease_expires_at_utc is not None and commit_now_iso >= job_row.lease_expires_at_utc:
                return False, "LEASE_EXPIRED_FENCED_OUT", "lease expired at the commit instant"
            # INFERENCE GRANT at the final transaction boundary (R12). A grant
            # revoked/expired during inference refuses publication.
            if not isinstance(eff_grant_authority, ADM.OwnerInferenceGrantAuthorityFixture):
                return False, "NO_TRUSTED_INFERENCE_AUTHORITY", (
                    "owner inference grant authority fixture required at commit boundary"
                )
            ok, code, det, _scope = ADM.check_read_authorization_inference(
                eff_grant_authority,
                grant_id=grant_id or None,
                inference_job_id=job_row.job_id,
                receipt=self.receipt_store.lookup_by_receipt_id(job_row.receipt_id),
                clock=self.clock,
                authorized_operation=ADM.GRANT_OPERATION_INFER,
                model_version=job_row.expected_model_version,
            )
            if not ok:
                return False, f"INFERENCE_GRANT_REFUSED_AT_COMMIT: {code}", det
            return True, "OK", ""

        comp = self.job_store.complete(
            job.job_id, fencing_token=token, outcome=outcome, payload=payload,
            now_iso=self._now_iso(), detail=detail, clock=self.clock,
            precommit_revalidate=_precommit, stamp_commit_instant=True,
        )
        if not comp.ok:
            return WorkerRun(
                outcome=comp.code, reason_code=comp.code, detail=comp.detail, job_id=job.job_id,
                state=comp.job.state if comp.job else None, attempt=attempt_no, published=False,
                result=comp.payload, result_digest=comp.result_digest,
                predictor=predictor_name, execution_class=execution_class, accepted_handoff=True,
            )
        if self._after_publish_hook is not None:
            self._after_publish_hook()
        return WorkerRun(
            outcome=outcome, reason_code=reason_code, detail=detail, job_id=job.job_id,
            state=comp.job.state if comp.job else outcome, attempt=attempt_no,
            published=bool(comp.published), result=comp.payload, result_digest=comp.result_digest,
            predictor=predictor_name, execution_class=execution_class, accepted_handoff=True,
        )

    def _publish_attempts_exhausted(
        self, job: JobRecord, *, worker_id: str, predictor_name: str, execution_class: str,
        execution_provenance: Optional[Dict[str, object]] = None,
        grant_binding: Optional[Dict[str, object]] = None,
    ) -> WorkerRun:
        now_iso = self._now_iso()
        try:
            runtime = runtime_identity()
        except Exception as exc:  # pragma: no cover
            runtime = {"runtime_identity_error": f"{type(exc).__name__}: {exc}"}
        model = None
        try:
            model = self._model_provenance(job.crop, job.expected_model_version)
        except Exception:
            model = None
        payload = self._build_payload(
            job, state=STATE_TERMINAL_FAILURE, attempt=job.attempt, fencing_token=job.fencing_token,
            worker_id=worker_id, lease_id=None, started_at_utc=job.updated_at_utc,
            completed_at_utc=now_iso, model=model, runtime=runtime, prediction=None, decode=None,
            failure={"reason_code": "ATTEMPTS_EXHAUSTED",
                     "detail": f"attempts {job.attempt} >= max_attempts {self.max_attempts}"},
            execution_class=execution_class, predictor_name=predictor_name,
            execution_provenance=execution_provenance, grant_binding=grant_binding,
        )
        comp = self.job_store.publish_terminal_failure(job.job_id, payload=payload, now_iso=now_iso)
        if not comp.ok:
            return WorkerRun(
                outcome=comp.code, reason_code=comp.code, detail=comp.detail, job_id=job.job_id,
                state=comp.job.state if comp.job else None, attempt=job.attempt, published=False,
                result=comp.payload, result_digest=comp.result_digest,
                predictor=predictor_name, execution_class=execution_class, accepted_handoff=True,
            )
        return WorkerRun(
            outcome=STATE_TERMINAL_FAILURE, reason_code="ATTEMPTS_EXHAUSTED",
            detail=f"attempts {job.attempt} >= max_attempts {self.max_attempts}",
            job_id=job.job_id, state=STATE_TERMINAL_FAILURE, attempt=job.attempt, published=True,
            result=comp.payload, result_digest=comp.result_digest,
            predictor=predictor_name, execution_class=execution_class, accepted_handoff=True,
        )


__all__ = [
    "HANDOFF_VERSION", "WORKER_PROTOCOL_VERSION", "RESULT_CONTRACT_VERSION",
    "EXECUTION_CLASS_REAL", "EXECUTION_CLASS_FIXTURE",
    "EXECUTION_MODE_APPROVED", "EXECUTION_MODE_SYNTHETIC",
    "EXECUTION_PATH_APPROVED", "EXECUTION_PATH_SYNTHETIC",
    "STATE_PENDING", "STATE_CLAIMED", "STATE_RETRY", "STATE_SUCCEEDED",
    "STATE_INCONCLUSIVE", "STATE_UNAVAILABLE", "STATE_TERMINAL_FAILURE",
    "ALL_STATES", "TERMINAL_STATES", "CLAIMABLE_STATES", "CPU_POLICY_ENV",
    "WorkerStoreError", "RuntimePolicyViolation", "PredictorOutput",
    "ApprovedModelPredictor", "InferenceJobStore", "JobRecord", "ClaimResult",
    "CompleteResult", "ResultRecord", "ResultReadback", "HandoffAcceptance",
    "WorkerRun", "P6InferenceWorker", "canonical_bytes", "compute_result_digest",
    "seal_result_payload", "job_identity_payload", "deterministic_job_id",
    "cpu_policy_check", "cpu_policy_snapshot", "runtime_identity", "parse_utc",
]
