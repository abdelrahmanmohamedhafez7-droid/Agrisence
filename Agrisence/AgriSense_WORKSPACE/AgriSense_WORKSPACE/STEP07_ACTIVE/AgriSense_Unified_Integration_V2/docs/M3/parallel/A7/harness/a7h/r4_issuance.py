"""A7 R4 owner-signed issuance: bind an authorization record to the owner's signature.

The authorization gate already binds thirteen identities (candidate HEAD and tree, manifest digest,
authority inventory digest, mode, run id and the ordered selector population). What it cannot do is
answer *who issued the record*: the record is a self-asserted file, so an executor able to write a
file can satisfy every binding. This module adds the missing half - an **owner signature** - and
deliberately keeps the two halves apart:

* the **binding claim** lives in the record and is compared against the objects present;
* the **issuance signature** lives in the record but is verified against a public key that is
  committed to the repository and pinned by an independently recomputed digest.

The private key never enters this repository, this sandbox or this module. Only the public half is
committed, and a public key cannot manufacture a signature.

Non-circularity
---------------
The signed payload is computed over a fixed, ordered set of the record's *authorization fields* plus
the issuance metadata, the runtime identity digest, and the schema/domain/version labels. The
``signature_b64`` field is **excluded** from the payload, so the bytes being hashed never contain the
signature. The record therefore does not have to contain its own digest.

Representation
--------------
``canonical_bytes(record, runtime_sha256)`` = ``json.dumps`` of the canonical object with
``sort_keys=True``, ``separators=(",", ":")``, ``ensure_ascii=False``, encoded UTF-8.
``population`` stays an ordered list, so the payload binds the order. ``payload_digest`` is the
SHA-256 hex of those bytes. The signature is a detached RSA-PSS signature over exactly those bytes.

Verification sequence
---------------------
``verify_issuance`` refuses, in order: a record that is not a JSON object; a fixture marker; a
missing issuance block; a missing signature; a malformed or non-canonical base64 signature; an
unexpected algorithm; a malformed signer; issuance metadata of the wrong type or absent; an unpinned
runtime; a missing or incomplete key pin; a key pin that disagrees with the committed key material;
a signer or signer key that is not the pinned owner; a verifier executable that is not the measured
qualified one; an invalid signature; and a claimed Central issuance with no Central channel.

Records are parsed with ``strict_json_loads``: duplicate keys at any nesting level and a non-object
top level are refusals, never silently resolved.

The key material readers are module-level names so a test can substitute an isolated in-memory key.
The production reader is the only place that touches the committed key file, and it is read-only.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import importlib.metadata
import json
import os
import pathlib
import platform
import re
import shutil
import subprocess
from typing import Any, Mapping

SCHEMA = "a7-r4-owner-signed-authorization/1"
DOMAIN = "a7-r4-owner-signed-authorization"
PAYLOAD_VERSION = 1
ALGORITHM = "rsa-pss-sha256"
PIN_SCHEMA = "a7-r4-owner-key-pin/1"
RUNTIME_SCHEMA = "a7-r4-runtime-identity/1"
RECORD_ENV = "A7_CENTRAL_R4_AUTHORIZATION"
PSS_SALT_LEN = "-1"

#: The qualified runtime this contract is bound to. A signature made for a different runtime is not
#: replayable here: the runtime digest is part of the signed payload, so the pin is what makes the
#: runtime an independent input rather than a value the record can state.
QUALIFIED_OPENSSL_SHA256 = "6d59436742ab03d5816ed80ab805829d0dd1233fede8f847f3b1961163023163"
QUALIFIED_OPENSSL_VERSION = "3.0.22"
QUALIFIED_PYTHON_VERSION = "3.11.2"
QUALIFIED_PACKAGES = {
    "jsonschema": "4.23.0",
    "paho-mqtt": "2.1.0",
    "pytest": "8.3.4",
    "rfc8785": "0.1.4",
}

#: The repository root that carries the committed key material. ``parents[2]`` from this file is the
#: A7 root (``.../A7/harness/a7h/r4_issuance.py`` -> ``.../A7``).
A7_ROOT = pathlib.Path(__file__).resolve().parents[2]
PIN_DIR = (A7_ROOT / "development" / "r3_authoritative_runner_engineering"
           / "requirements_and_control_manifest")
PIN_JSON = PIN_DIR / "a7_r4_owner_public_key_pin.json"
PIN_PEM = PIN_DIR / "a7_r4_owner_public_key.pem"

#: Fields covered by the signed payload. ``signature_b64`` is deliberately absent.
CANONICAL_FIELDS = (
    "authority",
    "repository",
    "execution_ref",
    "candidate_head",
    "candidate_tree",
    "run_id",
    "manifest_identity",
    "inventory_identity",
    "control_manifest_sha256",
    "inventory_sha256",
    "mode",
    "population_sha256",
    "population",
)
ISSUANCE_FIELDS = (
    "signer_id",
    "key_fingerprint",
    "algorithm",
    "issued_utc",
    "delegated_by",
    "central_issuance",
    "central_post_review_pending",
)

#: Refused before anything else. A fixture is a binding claim, never an authorization.
FIXTURE_MARKERS = ("FIXTURE", "NOT_AN_AUTHORIZATION", "SCHEMA_ONLY")

R_FIXTURE = "FIXTURE_RECORD_NOT_AN_ISSUANCE"
R_BLOCK_ABSENT = "AUTHORIZATION_ISSUANCE_BLOCK_ABSENT"
R_SIGNATURE_ABSENT = "AUTHORIZATION_SIGNATURE_ABSENT"
R_SIGNATURE_MALFORMED = "AUTHORIZATION_SIGNATURE_MALFORMED"
R_ALGORITHM_UNEXPECTED = "AUTHORIZATION_ALGORITHM_UNEXPECTED"
R_SIGNER_MALFORMED = "AUTHORIZATION_SIGNER_MALFORMED"
R_RUNTIME_UNPINNED = "AUTHORIZATION_RUNTIME_UNPINNED"
R_KEY_PIN_ABSENT = "AUTHORIZATION_KEY_PIN_ABSENT"
R_KEY_PIN_MISMATCH = "AUTHORIZATION_KEY_PIN_MISMATCH"
R_SIGNER_KEY_MISMATCH = "AUTHORIZATION_SIGNER_KEY_MISMATCH"
R_SIGNATURE_INVALID = "AUTHORIZATION_SIGNATURE_INVALID"
R_CENTRAL_CLAIM = "CENTRAL_ISSUANCE_CLAIMED_NOT_ESTABLISHED"
R_RECORD_MALFORMED = "AUTHORIZATION_RECORD_MALFORMED"
R_ISSUANCE_MALFORMED = "AUTHORIZATION_ISSUANCE_METADATA_MALFORMED"
R_KEY_PIN_INCOMPLETE = "AUTHORIZATION_KEY_PIN_INCOMPLETE"
R_VERIFIER_UNMEASURED = "AUTHORIZATION_VERIFIER_EXECUTABLE_UNMEASURED"

#: Every pin field the verifier compares. A pin that omits one is incomplete, not permissive: an
#: absent recorded value used to pass ``recorded is not None and recorded != observed``, which let a
#: pin with no fingerprint accept any key. Each is a required non-empty string.
REQUIRED_PIN_FIELDS = ("schema", "signer_id", "algorithm", "key_fingerprint", "pem_sha256",
                       "der_sha256")
#: The exact Python type each issuance field must carry. ``bool`` is checked with ``is``-style
#: identity below so ``"false"`` (a string) and ``0`` (an int) are refused rather than coerced.
ISSUANCE_FIELD_TYPES = {
    "signer_id": str,
    "key_fingerprint": str,
    "algorithm": str,
    "issued_utc": str,
    "delegated_by": str,
    "central_issuance": bool,
    "central_post_review_pending": bool,
}
_HEX64_RE = re.compile(r"\A[0-9a-f]{64}\Z")


class DuplicateKeyError(ValueError):
    """A JSON object repeated a key. ``json.loads`` keeps the last value silently."""


def _reject_duplicate_keys(pairs: list) -> dict:
    seen: set = set()
    out: dict = {}
    for key, value in pairs:
        if key in seen:
            raise DuplicateKeyError(f"DUPLICATE_KEY:{key}")
        seen.add(key)
        out[key] = value
    return out


def strict_json_loads(text: str, *, require_object: bool = True) -> Any:
    """Parse JSON refusing duplicate keys at every nesting level.

    ``json.loads`` resolves ``{"a":1,"a":2}`` to ``{"a":2}`` without complaint, so a record could
    carry one value for the signer and another for the verifier. ``object_pairs_hook`` sees every
    object - top level and nested issuance metadata alike - before it is reduced to a dict.
    ``require_object`` additionally refuses a top-level value that is not a JSON object.
    """
    value = json.loads(text, object_pairs_hook=_reject_duplicate_keys)
    if require_object and not isinstance(value, dict):
        raise ValueError(f"TOP_LEVEL_NOT_OBJECT:{type(value).__name__}")
    return value

_PEM_RE = re.compile(
    r"-----BEGIN PUBLIC KEY-----\n([A-Za-z0-9+/=\n]+?)-----END PUBLIC KEY-----\n?\Z")


# --------------------------------------------------------------------------- representation
def canonical_object(record: Mapping[str, Any], runtime_sha256: str | None) -> dict[str, Any]:
    """The deterministic payload object. The signature is never a member of it."""
    issuance = record.get("issuance") or {}
    obj = {field: record.get(field) for field in CANONICAL_FIELDS}
    obj["issuance"] = {field: issuance.get(field) for field in ISSUANCE_FIELDS}
    obj["runtime_sha256"] = runtime_sha256
    obj["schema"] = SCHEMA
    obj["domain"] = DOMAIN
    obj["payload_version"] = PAYLOAD_VERSION
    return obj


def canonical_bytes(record: Mapping[str, Any], runtime_sha256: str | None) -> bytes:
    return json.dumps(canonical_object(record, runtime_sha256), sort_keys=True,
                      separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def payload_digest(record: Mapping[str, Any], runtime_sha256: str | None) -> str:
    return hashlib.sha256(canonical_bytes(record, runtime_sha256)).hexdigest()


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def issuance_block(*, signer_id: str, key_fingerprint: str, issued_utc: str,
                   delegated_by: str, algorithm: str = ALGORITHM,
                   central_issuance: bool = False,
                   central_post_review_pending: bool = True) -> dict[str, Any]:
    """The issuance metadata a record carries. The signature is computed, never supplied."""
    return {
        "signer_id": signer_id,
        "key_fingerprint": key_fingerprint,
        "algorithm": algorithm,
        "issued_utc": issued_utc,
        "delegated_by": delegated_by,
        "central_issuance": central_issuance,
        "central_post_review_pending": central_post_review_pending,
    }


# --------------------------------------------------------------------------- runtime identity
def openssl_path() -> str | None:
    """Resolve the OpenSSL executable: an explicit override, the toolchain, then ``PATH``."""
    candidate = os.environ.get("A7_OPENSSL")
    if candidate and pathlib.Path(candidate).is_file():
        return candidate
    toolchain = os.environ.get("A7_TOOLCHAIN_ROOT")
    if toolchain:
        # Both the qualified-runtime layout (``<root>/toolchain/openssl``) and a bare layout are
        # accepted; the qualified package is the former.
        for inner in (pathlib.Path(toolchain) / "toolchain" / "openssl" / "bin" / "openssl",
                      pathlib.Path(toolchain) / "openssl" / "bin" / "openssl"):
            if inner.is_file():
                return str(inner)
    return shutil.which("openssl")


def _package_version(name: str) -> str | None:
    try:
        return importlib.metadata.version(name)
    except Exception:
        return None


def runtime_identity(openssl: str | None = None) -> dict[str, Any]:
    """The observed runtime identity. Deterministic for a given environment.

    Every field is measured, never asserted: the OpenSSL digest is the SHA-256 of the executable
    that would verify the signature, the Python version is ``platform``'s, and each package version
    is read from the environment's own metadata.
    """
    exe = openssl or openssl_path()
    digest = None
    version = None
    if exe:
        try:
            digest = hashlib.sha256(pathlib.Path(exe).read_bytes()).hexdigest()
        except OSError:
            digest = None
        try:
            proc = subprocess.run([exe, "version"], capture_output=True, text=True, timeout=30)
            if proc.returncode == 0:
                # ``openssl version`` prints e.g. "OpenSSL 3.0.22 25 Aug 2026 (Library: ...)"; the
                # identity is the first token that is a version, not the product name.
                version = next((tok for tok in proc.stdout.split() if tok[:1].isdigit()), None)
        except Exception:
            version = None
    packages = {name: _package_version(name) for name in sorted(QUALIFIED_PACKAGES)}
    return {
        "schema": RUNTIME_SCHEMA,
        "openssl": {"path": exe, "sha256": digest, "version": version},
        "python": {"version": platform.python_version()},
        "packages": packages,
    }


def runtime_sha256(runtime: Mapping[str, Any] | None) -> str | None:
    if not isinstance(runtime, Mapping):
        return None
    return hashlib.sha256(canonical_json(dict(runtime)).encode("utf-8")).hexdigest()


def runtime_is_pinned(runtime: Mapping[str, Any] | None) -> tuple[bool, dict[str, Any]]:
    """Whether the observed runtime is the qualified one, with the observed values.

    A name or a self-declared boolean is not protection: every field is compared against the
    qualified literal, and the observation is returned so a refusal can state what was measured.
    """
    if not isinstance(runtime, Mapping) or runtime.get("schema") != RUNTIME_SCHEMA:
        return False, {"why": "runtime identity is absent or is not the qualified schema"}
    openssl = runtime.get("openssl") or {}
    observed = {
        "openssl_sha256": openssl.get("sha256"),
        "openssl_version": openssl.get("version"),
        "python_version": (runtime.get("python") or {}).get("version"),
        "packages": runtime.get("packages") or {},
    }
    problems = []
    if observed["openssl_sha256"] != QUALIFIED_OPENSSL_SHA256:
        problems.append("openssl sha256 is not the qualified digest")
    if observed["openssl_version"] != QUALIFIED_OPENSSL_VERSION:
        problems.append("openssl version is not the qualified version")
    if observed["python_version"] != QUALIFIED_PYTHON_VERSION:
        problems.append("python version is not the qualified version")
    for name, want in QUALIFIED_PACKAGES.items():
        if observed["packages"].get(name) != want:
            problems.append(f"{name} is not the qualified version")
    return (not problems), {"problems": problems, "observed": observed,
                            "qualified": {"openssl_sha256": QUALIFIED_OPENSSL_SHA256,
                                          "openssl_version": QUALIFIED_OPENSSL_VERSION,
                                          "python_version": QUALIFIED_PYTHON_VERSION,
                                          "packages": dict(QUALIFIED_PACKAGES)}}


# --------------------------------------------------------------------------- key material
def pem_der(pem: str) -> bytes | None:
    """The DER bytes of an SPKI public key PEM, or ``None`` when the PEM is malformed."""
    match = _PEM_RE.match(pem)
    if not match:
        return None
    try:
        return base64.b64decode("".join(match.group(1).split()), validate=True)
    except (binascii.Error, ValueError):
        return None


def pem_fingerprints(pem: str) -> dict[str, str] | None:
    der = pem_der(pem)
    if der is None:
        return None
    return {"pem_sha256": hashlib.sha256(pem.encode("utf-8")).hexdigest(),
            "der_sha256": hashlib.sha256(der).hexdigest()}


def load_pin(pin_path: pathlib.Path | None = None) -> tuple[dict[str, Any] | None, str | None]:
    """Read the committed key pin. ``(pin, None)`` or ``(None, reason)``."""
    path = pin_path or PIN_JSON
    try:
        raw = pathlib.Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        return None, f"{type(exc).__name__}: {exc}"
    try:
        pin = strict_json_loads(raw, require_object=True)
    except Exception as exc:
        return None, f"{type(exc).__name__}: {exc}"
    if pin.get("schema") != PIN_SCHEMA:
        return None, f"pin schema is not {PIN_SCHEMA}"
    incomplete = pin_incomplete(pin)
    if incomplete:
        return None, f"{R_KEY_PIN_INCOMPLETE}:{incomplete}"
    return dict(pin), None


def pin_incomplete(pin: Mapping[str, Any] | None) -> str | None:
    """Name the first required pin field that is absent or not a non-empty string, else ``None``."""
    if not isinstance(pin, Mapping):
        return "pin"
    for field in REQUIRED_PIN_FIELDS:
        value = pin.get(field)
        if not isinstance(value, str) or not value.strip():
            return field
    for field in ("key_fingerprint", "pem_sha256", "der_sha256"):
        if not _HEX64_RE.match(pin[field]):
            return field
    return None


def production_pinned_key(pem_path: pathlib.Path | None = None,
                          pin_path: pathlib.Path | None = None) -> tuple[str | None, str | None]:
    """Load the committed owner public key and validate it against the committed pin.

    Returns ``(pem, None)`` or ``(None, reason)``. The path is resolved and confined to the pin
    directory, so a pin cannot redirect the verifier at another file. The PEM's own SHA-256 and the
    DER fingerprint are recomputed from the bytes read; a disagreement with the pin is a refusal,
    never a warning.
    """
    base = PIN_DIR.resolve()
    pem_file = pathlib.Path(pem_path) if pem_path is not None else PIN_PEM
    try:
        pem_file = pem_file.resolve()
        pem_file.relative_to(base)
    except (OSError, ValueError):
        return None, "KEY_PIN_PATH_ESCAPE"
    if not pem_file.is_file():
        return None, "KEY_PEM_ABSENT"
    try:
        pem = pem_file.read_text(encoding="utf-8")
    except OSError as exc:
        return None, f"KEY_PEM_UNREADABLE: {type(exc).__name__}"
    fingerprints = pem_fingerprints(pem)
    if fingerprints is None:
        return None, "KEY_PEM_MALFORMED"
    pin, why = load_pin(pin_path)
    if pin is None:
        return None, why or R_KEY_PIN_ABSENT
    incomplete = pin_incomplete(pin)
    if incomplete:
        return None, f"{R_KEY_PIN_INCOMPLETE}:{incomplete}"
    # Strict equality. A recorded value that is absent is handled above as an incomplete pin; it is
    # never read as "no constraint".
    for field, observed in (("pem_sha256", fingerprints["pem_sha256"]),
                            ("der_sha256", fingerprints["der_sha256"]),
                            ("key_fingerprint", fingerprints["der_sha256"])):
        if pin.get(field) != observed:
            return None, f"KEY_PIN_MISMATCH:{field}"
    if pin.get("algorithm") != ALGORITHM:
        return None, "KEY_PIN_ALGORITHM_UNEXPECTED"
    return pem, None


# --------------------------------------------------------------------------- signature
def _decode_signature(value: Any) -> tuple[bytes | None, str | None]:
    """Strictly decode a base64 signature. Non-canonical base64 is a refusal, not a repair."""
    if not isinstance(value, str) or not value:
        return None, "empty"
    if re.search(r"\s", value):
        return None, "whitespace"
    try:
        raw = base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError) as exc:
        return None, f"{type(exc).__name__}: {exc}"
    if base64.b64encode(raw).decode("ascii") != value:
        return None, "non-canonical base64"
    return raw, None


def verify_signature_openssl(pem: str, signature: bytes, data: bytes,
                             openssl: str | None = None) -> tuple[bool, dict[str, Any]]:
    """Verify a detached RSA-PSS signature with OpenSSL. Returns ``(ok, detail)``."""
    exe = openssl or openssl_path()
    if not exe:
        return False, {"error": "no openssl executable is available"}
    import tempfile
    with tempfile.TemporaryDirectory(prefix="a7-r4-sig-") as name:
        root = pathlib.Path(name)
        key = root / "pub.pem"
        sig = root / "sig.bin"
        payload = root / "payload.bin"
        key.write_text(pem, encoding="utf-8")
        sig.write_bytes(signature)
        payload.write_bytes(data)
        try:
            proc = subprocess.run(
                [exe, "dgst", "-sha256", "-verify", str(key),
                 "-sigopt", "rsa_padding_mode:pss",
                 "-sigopt", f"rsa_pss_saltlen:{PSS_SALT_LEN}",
                 "-signature", str(sig), str(payload)],
                capture_output=True, text=True, timeout=60)
        except Exception as exc:
            return False, {"error": f"{type(exc).__name__}: {exc}"}
    ok = proc.returncode == 0
    return ok, {"openssl": exe, "returncode": proc.returncode,
                "stdout": proc.stdout.strip()[:200], "stderr": proc.stderr.strip()[:200]}


#: Module-level seams. Tests substitute these; production leaves them alone.
pinned_key = production_pinned_key
read_pin = load_pin
verify_signature = verify_signature_openssl


# --------------------------------------------------------------------------- verification
def verify_issuance(record: Mapping[str, Any], *, runtime: Mapping[str, Any] | None = None,
                    pin_path: pathlib.Path | None = None,
                    pem_path: pathlib.Path | None = None,
                    openssl: str | None = None) -> tuple[bool, str, dict[str, Any]]:
    """Refuse unless the record carries a genuine owner signature over exactly its bindings."""

    def refuse(code: str, **detail: Any) -> tuple[bool, str, dict[str, Any]]:
        return False, code, detail

    # A record is a JSON object. Anything else (a list, a string, ``None``) has no fields to bind
    # and must not reach ``.get`` lookups that would read it as an empty, and therefore
    # harmless-looking, record.
    if not isinstance(record, Mapping):
        return refuse(R_RECORD_MALFORMED, detail=f"TOP_LEVEL_NOT_OBJECT:{type(record).__name__}")

    for marker in FIXTURE_MARKERS:
        if record.get(marker) is True:
            return refuse(R_FIXTURE, marker=marker)

    issuance = record.get("issuance")
    if not isinstance(issuance, Mapping) or not issuance:
        return refuse(R_BLOCK_ABSENT, checked="issuance")

    signature_b64 = record.get("signature_b64")
    if signature_b64 is None:
        return refuse(R_SIGNATURE_ABSENT, checked="signature_b64")
    signature, why = _decode_signature(signature_b64)
    if signature is None:
        return refuse(R_SIGNATURE_MALFORMED, detail=why)

    algorithm = issuance.get("algorithm")
    if algorithm != ALGORITHM:
        return refuse(R_ALGORITHM_UNEXPECTED, recorded=algorithm, expected=ALGORITHM)

    signer_id = issuance.get("signer_id")
    if not isinstance(signer_id, str) or not signer_id.strip():
        return refuse(R_SIGNER_MALFORMED, recorded=signer_id)

    # Exact issuance metadata types. Every field in the signed issuance block must be present with
    # the type the contract states; ``None`` is not a value of any of them, a string is not a bool,
    # and an int is not a bool either (``bool`` is a subclass of ``int``, hence the explicit check).
    for field, expected_type in ISSUANCE_FIELD_TYPES.items():
        if field not in issuance:
            return refuse(R_ISSUANCE_MALFORMED, field=field, problem="absent")
        value = issuance[field]
        if expected_type is bool:
            if value is not True and value is not False:
                return refuse(R_ISSUANCE_MALFORMED, field=field, problem="not a bool",
                              recorded_type=type(value).__name__)
        elif not isinstance(value, expected_type) or isinstance(value, bool):
            return refuse(R_ISSUANCE_MALFORMED, field=field,
                          problem=f"not a {expected_type.__name__}",
                          recorded_type=type(value).__name__)
        elif expected_type is str and not value.strip():
            return refuse(R_ISSUANCE_MALFORMED, field=field, problem="empty")
    recorded_key = issuance["key_fingerprint"]
    if not _HEX64_RE.match(recorded_key):
        return refuse(R_ISSUANCE_MALFORMED, field="key_fingerprint", problem="not a sha256 hex")

    observed_runtime = runtime if runtime is not None else runtime_identity(openssl=openssl)
    pinned, runtime_detail = runtime_is_pinned(observed_runtime)
    if not pinned:
        return refuse(R_RUNTIME_UNPINNED, observed=runtime_detail)

    pin, why = read_pin(pin_path)
    if pin is None:
        return refuse(R_KEY_PIN_ABSENT, detail=why)
    incomplete = pin_incomplete(pin)
    if incomplete:
        return refuse(R_KEY_PIN_INCOMPLETE, field=incomplete)
    if pin["algorithm"] != ALGORITHM:
        return refuse(R_KEY_PIN_MISMATCH, field="algorithm", recorded=pin["algorithm"])

    pem, why = pinned_key(pem_path=pem_path, pin_path=pin_path)
    if pem is None:
        code = R_KEY_PIN_MISMATCH if str(why).startswith("KEY_PIN_MISMATCH") else (
            R_KEY_PIN_INCOMPLETE if str(why).startswith(R_KEY_PIN_INCOMPLETE) else (
                R_KEY_PIN_ABSENT if why in (R_KEY_PIN_ABSENT, "KEY_PEM_ABSENT")
                else "KEY_MATERIAL_REFUSED"))
        return refuse(code, detail=why)

    fingerprints = pem_fingerprints(pem)
    if fingerprints is None:
        return refuse("KEY_MATERIAL_REFUSED", detail="KEY_PEM_MALFORMED")
    # Required, present and equal - never "absent therefore satisfied".
    for field, observed in (("key_fingerprint", fingerprints["der_sha256"]),
                            ("der_sha256", fingerprints["der_sha256"]),
                            ("pem_sha256", fingerprints["pem_sha256"])):
        if pin[field] != observed:
            return refuse(R_KEY_PIN_MISMATCH, field=field, recorded=pin[field], observed=observed)
    if pin["signer_id"] != signer_id:
        return refuse(R_SIGNER_KEY_MISMATCH, field="signer_id",
                      recorded=pin["signer_id"], signer=signer_id)
    if recorded_key != fingerprints["der_sha256"]:
        return refuse(R_SIGNER_KEY_MISMATCH, field="key_fingerprint",
                      recorded=recorded_key, signer_key=fingerprints["der_sha256"])

    # The executable that verifies the signature is the executable whose identity was measured:
    # same path, and the same bytes now as when measured. A verifier that measured one binary and
    # ran another would carry a pinned runtime identity that says nothing about the verification.
    measured = (observed_runtime.get("openssl") or {}) if isinstance(observed_runtime, Mapping) else {}
    exe = measured.get("path")
    if not isinstance(exe, str) or not exe or not pathlib.Path(exe).is_file():
        return refuse(R_VERIFIER_UNMEASURED, problem="measured runtime names no openssl executable",
                      measured_path=exe)
    if openssl is not None and os.path.realpath(openssl) != os.path.realpath(exe):
        return refuse(R_VERIFIER_UNMEASURED, problem="requested verifier is not the measured one",
                      requested=openssl, measured_path=exe)
    try:
        exe_now = hashlib.sha256(pathlib.Path(exe).read_bytes()).hexdigest()
    except OSError as exc:
        return refuse(R_VERIFIER_UNMEASURED, problem=f"{type(exc).__name__}: {exc}", measured_path=exe)
    if exe_now != measured.get("sha256") or exe_now != QUALIFIED_OPENSSL_SHA256:
        return refuse(R_VERIFIER_UNMEASURED, problem="verifier executable bytes differ from the "
                      "measured qualified digest", measured_path=exe, measured_sha256=measured.get("sha256"),
                      present_sha256=exe_now, qualified_sha256=QUALIFIED_OPENSSL_SHA256)

    digest = runtime_sha256(observed_runtime)
    payload = canonical_bytes(record, digest)
    ok, detail = verify_signature(pem, signature, payload, openssl=exe)
    if not ok:
        return refuse(R_SIGNATURE_INVALID, **detail)

    if issuance.get("central_issuance") is True:
        # No Central issuance channel exists in this contract. Claiming one is a refusal, not a
        # label: the historical authority tag stays, but it must not be read as a Central decision.
        return refuse(R_CENTRAL_CLAIM, label="CENTRAL_ENGINEERING_R4_AUTHORIZATION")
    return True, "ISSUANCE_VERIFIED", {
        "signer_id": signer_id,
        "key_fingerprint": fingerprints["der_sha256"],
        "payload_digest": hashlib.sha256(payload).hexdigest(),
        "runtime_sha256": digest,
        "runtime": observed_runtime,
        "openssl": detail.get("openssl"),
    }


# --------------------------------------------------------------------------- test seam
class fixture_signature:
    """An isolated, in-memory owner key for tests. **Not a trust mechanism.**

    Production code never calls this. It generates a throwaway RSA key, builds a record whose
    ``issuance`` metadata and ``signature_b64`` cover exactly the record's canonical payload, and
    points the module's key reader at that key, so the gate's issuance path can be exercised without
    the owner's key, without the network and without creating anything on the owner's repository.
    """

    def __init__(self, record: Mapping[str, Any], *, signer_id: str = "owner-abdelrahman",
                 issued_utc: str = "2026-12-09T00:00:00Z", delegated_by: str = "fixture",
                 runtime: Mapping[str, Any] | None = None,
                 central_issuance: bool = False,
                 central_post_review_pending: bool = True,
                 key_size: int = 3072, openssl: str | None = None):
        import tempfile
        self.openssl = openssl or openssl_path()
        self.record = dict(record)
        self.runtime = dict(runtime) if runtime is not None else runtime_identity(
            openssl=self.openssl)
        handle = tempfile.NamedTemporaryFile(delete=False, suffix=".pem")
        handle.close()
        self._private = handle.name
        self._public = self._private + ".pub"
        self._generate(key_size)
        pem = pathlib.Path(self._public).read_text(encoding="utf-8")
        self.pem = pem
        fingerprints = pem_fingerprints(pem)
        assert fingerprints is not None
        self.fingerprints = fingerprints
        self.record["issuance"] = issuance_block(
            signer_id=signer_id, key_fingerprint=fingerprints["der_sha256"],
            issued_utc=issued_utc, delegated_by=delegated_by,
            central_issuance=central_issuance,
            central_post_review_pending=central_post_review_pending)
        self.record["signature_b64"] = self.sign(self.record)
        self._saved: tuple[Any, Any] | None = None

    def _generate(self, key_size: int) -> None:
        if not self.openssl:
            raise RuntimeError("no openssl executable is available for the fixture key")
        subprocess.run([self.openssl, "genpkey", "-algorithm", "RSA",
                        "-pkeyopt", f"rsa_keygen_bits:{key_size}", "-out", self._private],
                       capture_output=True, check=True, timeout=120)
        subprocess.run([self.openssl, "pkey", "-in", self._private, "-pubout",
                        "-out", self._public],
                       capture_output=True, check=True, timeout=60)

    def sign(self, record: Mapping[str, Any]) -> str:
        """Sign the record's canonical payload with the fixture private key."""
        digest = runtime_sha256(self.runtime)
        payload = canonical_bytes(record, digest)
        if not self.openssl:
            raise RuntimeError("no openssl executable is available for the fixture signature")
        import tempfile
        with tempfile.TemporaryDirectory(prefix="a7-r4-fixturesign-") as name:
            root = pathlib.Path(name)
            sig = root / "sig.bin"
            body = root / "payload.bin"
            body.write_bytes(payload)
            subprocess.run([self.openssl, "dgst", "-sha256", "-sign", self._private,
                            "-sigopt", "rsa_padding_mode:pss",
                            "-sigopt", f"rsa_pss_saltlen:{PSS_SALT_LEN}",
                            "-out", str(sig), str(body)],
                           capture_output=True, check=True, timeout=60)
            return base64.b64encode(sig.read_bytes()).decode("ascii")

    def pin(self) -> dict[str, Any]:
        return {
            "schema": PIN_SCHEMA,
            "signer_id": self.record["issuance"]["signer_id"],
            "algorithm": ALGORITHM,
            "key_fingerprint": self.fingerprints["der_sha256"],
            "pem_sha256": self.fingerprints["pem_sha256"],
            "der_sha256": self.fingerprints["der_sha256"],
            "pinned_utc": self.record["issuance"]["issued_utc"],
            "pem_path": "fixture.pub.pem",
        }

    def __enter__(self) -> "fixture_signature":
        global pinned_key, read_pin
        self._saved = (pinned_key, read_pin)
        pinned_key = lambda pem_path=None, pin_path=None: (self.pem, None)
        read_pin = lambda pin_path=None: (self.pin(), None)
        return self

    def __exit__(self, *exc: Any) -> None:
        global pinned_key, read_pin
        if self._saved is not None:
            pinned_key, read_pin = self._saved
        pathlib.Path(self._private).unlink(missing_ok=True)
        pathlib.Path(self._public).unlink(missing_ok=True)
