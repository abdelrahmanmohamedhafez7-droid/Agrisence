"""Read-only reuse of the accepted F01 contract authorities.

Nothing in this module re-implements F01. It loads, by file path and without
importing any application package or startup code:

  * ``iot/f01_contracts.py``      - accepted structural validator (stdlib + rfc8785)
  * ``contracts/f01/v3/message.schema.json`` - accepted v3 structural projection
  * ``contracts/f01/vectors/v2/vectors.json`` - accepted interoperability vectors

The loader verifies the validator's SHA-256 against the accepted baseline value
before use, and refuses to run if the file differs. The expected protocol
version and the expected deployment are always supplied by the caller from
server-owned state; the wire can never select them.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ACCEPTED_VALIDATOR_SHA256 = "2798037d7aad2626723f629da272a2e69f1ff33de180b95a8661a8f9b0a58452"
ACCEPTED_V3_SCHEMA_SHA256 = "5d3e43e992079c5cd21411bbde31c409578a9abb8a2e184677330332a9ba4648"
ACCEPTED_V2_VECTORS_SHA256 = "2574c4c2128c9a9427952db2538d91d8b5d438e3acfd7f95547439284e215848"

_VALIDATOR_REL = "iot/f01_contracts.py"
_SCHEMA_REL = "contracts/f01/v3/message.schema.json"
_VECTORS_REL = "contracts/f01/vectors/v2/vectors.json"
_E2R1_FIXTURE_REL = "tests/fixtures/f01_e2r1/positive.json"


def find_backend_root(start: Path | None = None) -> Path:
    """Walk up from this file until the accepted validator is found."""
    here = (start or Path(__file__).resolve()).resolve()
    for candidate in [here, *here.parents]:
        if (candidate / _VALIDATOR_REL).is_file():
            return candidate
    raise FileNotFoundError(f"accepted validator {_VALIDATOR_REL} not found above {here}")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@dataclass(frozen=True)
class AcceptedVector:
    vector_id: str
    selected_version: str
    expected_outcome: str
    rejection_category: str | None
    rejection_reason: str | None
    wire_bytes: bytes
    canonical_content_utf8: str | None
    sha256: str | None

    @property
    def is_accept(self) -> bool:
        return self.expected_outcome == "accept"


class F01Authorities:
    """Container for the accepted, read-only F01 authorities."""

    def __init__(self, backend_root: Path | None = None):
        self.backend_root = find_backend_root(backend_root)
        self.validator_path = self.backend_root / _VALIDATOR_REL
        self.schema_path = self.backend_root / _SCHEMA_REL
        self.vectors_path = self.backend_root / _VECTORS_REL
        self.fixture_path = self.backend_root / _E2R1_FIXTURE_REL

        self.validator_sha256 = sha256_file(self.validator_path)
        self.schema_sha256 = sha256_file(self.schema_path)
        self.vectors_sha256 = sha256_file(self.vectors_path)
        if self.validator_sha256 != ACCEPTED_VALIDATOR_SHA256:
            raise RuntimeError(
                "accepted F01 validator hash mismatch: "
                f"{self.validator_sha256} != {ACCEPTED_VALIDATOR_SHA256}"
            )

        for label, actual, expected in (
            ("v3 schema", self.schema_sha256, ACCEPTED_V3_SCHEMA_SHA256),
            ("v2 vectors", self.vectors_sha256, ACCEPTED_V2_VECTORS_SHA256),
        ):
            if actual != expected:
                raise RuntimeError(f"accepted F01 {label} hash mismatch: {actual} != {expected}")

        previous = sys.dont_write_bytecode
        sys.dont_write_bytecode = True  # never create __pycache__ beside accepted sources
        try:
            spec = importlib.util.spec_from_file_location("a7_accepted_f01_contracts", self.validator_path)
            if spec is None or spec.loader is None:
                raise RuntimeError("cannot load accepted F01 validator")
            module = importlib.util.module_from_spec(spec)
            # dataclasses resolves postponed annotations through sys.modules, so the
            # accepted module must be registered under its own name before execution.
            sys.modules[spec.name] = module
            spec.loader.exec_module(module)
        finally:
            sys.dont_write_bytecode = previous
        self.module = module

        self.Deployment = module.Deployment
        self.ContractRejected = module.ContractRejected
        self.validate_message = module.validate_message
        self.parse_strict_json = module.parse_strict_json
        self.PROTOCOL_VERSION_V3 = module.PROTOCOL_VERSION_V3
        self.MAX_DOCUMENT_BYTES = module.MAX_DOCUMENT_BYTES
        self.MAX_SAFE_INTEGER = module.MAX_SAFE_INTEGER

        self.schema = json.loads(self.schema_path.read_text(encoding="utf-8"))
        self.directions = self._directions_from_schema()
        self.vectors = self._load_vectors()

    # ---- schema-derived kind -> direction map ---------------------------
    def _directions_from_schema(self) -> dict[str, str]:
        directions: dict[str, str] = {}
        content = self.schema["properties"]["content"]
        if "$ref" in content:
            content = self.schema["$defs"][content["$ref"].split("/")[-1]]
        for branch in content["oneOf"]:
            props = branch.get("properties", {})
            kind = props.get("kind", {}).get("const")
            direction = props.get("direction", {}).get("const")
            if isinstance(kind, str) and isinstance(direction, str):
                directions[kind] = direction
        if not directions:
            raise RuntimeError("could not derive kind/direction map from accepted v3 schema")
        return directions

    # ---- accepted vectors ------------------------------------------------
    def _load_vectors(self) -> tuple[AcceptedVector, ...]:
        payload = json.loads(self.vectors_path.read_text(encoding="utf-8"))
        out = []
        for entry in payload["vectors"]:
            out.append(
                AcceptedVector(
                    vector_id=entry["id"],
                    selected_version=entry["selected_version"],
                    expected_outcome=entry["expected_outcome"],
                    rejection_category=entry.get("rejection_category"),
                    rejection_reason=entry.get("rejection_reason"),
                    wire_bytes=entry["wire_json"].encode("utf-8"),
                    canonical_content_utf8=entry.get("canonical_content_utf8"),
                    sha256=entry.get("sha256"),
                )
            )
        return tuple(out)

    def v3_vectors(self) -> tuple[AcceptedVector, ...]:
        return tuple(v for v in self.vectors if v.selected_version == self.PROTOCOL_VERSION_V3)

    def vector(self, vector_id: str) -> AcceptedVector:
        for v in self.vectors:
            if v.vector_id == vector_id:
                return v
        raise KeyError(vector_id)

    def vector_deployment(self) -> tuple[str, str]:
        payload = json.loads(self.vectors_path.read_text(encoding="utf-8"))
        dep = payload["deployment"]
        return dep["mode"], dep["environment"]

    # ---- accepted E2-R1 v3 fixture bundle -------------------------------
    def e2r1_fixture(self) -> dict[str, Any]:
        return json.loads(self.fixture_path.read_text(encoding="utf-8"))

    # ---- synthetic v3 message construction ------------------------------
    def wrapper_bytes(self, content: dict[str, Any], session_id: str) -> bytes:
        """Serialise a wrapper whose digest is computed with the accepted JCS authority."""
        import rfc8785

        digest = hashlib.sha256(rfc8785.dumps(content)).hexdigest()
        wrapper = {"session_id": session_id, "content": content, "sha256": digest}
        return json.dumps(wrapper, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

    def content_from_vector(self, vector_id: str) -> tuple[dict[str, Any], str]:
        """Return (content, session_id) of an accepted accept-vector, parsed read-only."""
        raw = self.vector(vector_id).wire_bytes
        wrapper = self.parse_strict_json(raw)
        return wrapper["content"], wrapper["session_id"]

    def rebuild(self, vector_id: str, **overrides: Any) -> bytes:
        """Rebuild an accepted vector's wrapper with field overrides and a fresh digest.

        ``session_id`` is taken from the vector unless overridden. Used to make
        synthetic identity variants of accepted messages; the digest is always
        recomputed with the accepted canonicalisation authority.
        """
        content, session_id = self.content_from_vector(vector_id)
        content = json.loads(json.dumps(content))
        session = overrides.pop("session_id", session_id)
        for key, value in overrides.items():
            if value is _OMIT:
                content.pop(key, None)
            else:
                content[key] = value
        return self.wrapper_bytes(content, session)


class _Omit:
    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return "<omit>"


_OMIT = _Omit()
OMIT = _OMIT
