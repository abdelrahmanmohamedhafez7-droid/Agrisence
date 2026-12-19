"""A6 operation census for G03, and the runtime identity a native qualification rests on.

The census answers two questions with evidence rather than intention:

* did G03 open any store it did not declare? (every open passes through the lifecycle's
  observer and carries a declared operation id)
* which runtime actually executed the qualification? (interpreter, packages, decoder, and
  whether the approved model runtime is present at all)

Nothing here invents a capability: an absent model runtime is reported as absent.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import sys

from services.g03.constants import DECLARED_OPERATIONS


class OperationCensus:
    """Records every declared store operation G03 performs during one campaign."""

    def __init__(self, campaign_id: str):
        self.campaign_id = campaign_id
        self.records: list[dict] = []

    def __call__(self, operation_id: str, path: str) -> None:
        self.records.append({"operation_id": operation_id, "path": str(path),
                             "declared": operation_id in DECLARED_OPERATIONS})

    # -- reporting --------------------------------------------------------- #
    def summary(self) -> dict:
        counts: dict[str, int] = {}
        for record in self.records:
            counts[record["operation_id"]] = counts.get(record["operation_id"], 0) + 1
        undeclared = sorted({record["operation_id"] for record in self.records
                            if not record["declared"]})
        paths = sorted({os.path.basename(record["path"]) for record in self.records})
        return {"campaign_id": self.campaign_id,
                "operations": dict(sorted(counts.items())),
                "observed_operation_count": len(self.records),
                "undeclared_operations": undeclared,
                "paths": paths,
                "verdict": "CENSUS_CLEAN" if not undeclared and self.records
                else ("CENSUS_EMPTY" if not self.records else "CENSUS_UNDECLARED_OPERATION")}

    def qualify(self) -> dict:
        summary = self.summary()
        return {**summary, "declared_operations": list(DECLARED_OPERATIONS)}


def runtime_identity(*, repo_root: str | None = None) -> dict:
    """The identity of the interpreter that ran the qualification, computed not asserted."""
    packages = {}
    for name in ("pytest", "rfc8785", "PIL"):
        try:
            module = __import__(name)
            packages[name] = getattr(module, "__version__", "unknown")
        except Exception:                                       # noqa: BLE001 - availability
            packages[name] = None
    model = {"torch": None, "ultralytics": None}
    for name in model:
        try:
            module = __import__(name)
            model[name] = getattr(module, "__version__", "unknown")
        except Exception:                                       # noqa: BLE001 - availability
            model[name] = None
    identity = {
        "python": sys.version.split()[0],
        "implementation": platform.python_implementation(),
        "executable_basename": os.path.basename(sys.executable),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "packages": packages,
        "model_runtime": model,
        "approved_model_executable": all(value is not None for value in model.values()),
        "dependency_rfc8785": packages.get("rfc8785") is not None,
        "decoder": packages.get("PIL"),
    }
    if repo_root is not None:
        identity["registry_sha256"] = _registry_digest(repo_root)
    identity["identity_digest"] = hashlib.sha256(
        json.dumps(identity, sort_keys=True).encode("utf-8")).hexdigest()
    return identity


def _registry_digest(repo_root: str) -> str | None:
    path = os.path.join(os.path.abspath(str(repo_root)), "model_registry.json")
    if not os.path.isfile(path):
        return None
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


__all__ = ["OperationCensus", "runtime_identity"]
