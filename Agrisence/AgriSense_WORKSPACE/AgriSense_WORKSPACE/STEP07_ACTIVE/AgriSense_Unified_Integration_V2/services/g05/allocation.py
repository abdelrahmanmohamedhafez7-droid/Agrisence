"""Isolated allocations for G05 replacement controls.

Every accepted lifecycle in this repository resolves its storage from a module-level root
(`agrisense.registry.ROOT`, `services.core_component_registry.ROOT`, ...). G05 must exercise those
lifecycles *without* touching the shipped registries or promoting anything, so an allocation:

1. copies the shipped registries and configuration into a private temporary root;
2. re-points the accepted modules' path globals at that root for the duration of a control;
3. verifies on exit that every shipped file it copied is byte-identical to what it was, so an
   accidental write to the real registry fails the control instead of hiding.

The accepted modules are not modified: only their module-level path globals are rebound, which is the
same mechanism the shipped tests use for their own temporary roots.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path

LANE_ROOT = Path(__file__).resolve().parents[2]

#: Files copied into an allocation, relative to the lane root. Read-only sources.
COPIED_FILES = (
    "model_registry.json",
    "component_registry.json",
    "config/core_component_registry.json",
    "config/workflow_graph.json",
    "config/profiles_dynamic_draft.json",
    "config/sensors_registry.json",
    "config/feature_mapping.json",
)

COPIED_DIRS = ("models", "config/sensor_reference_profiles")
#: Trees that a rebound ``ROOT`` would otherwise strand. `agrisense.rules_bridge` derives its
#: vendor-rule search path from `agrisense.registry.ROOT`, so an allocation that moves ROOT must
#: carry the vendor rules with it -- the coupling is real and is recorded in the CP00 inventory.
COPIED_TREES = ("vendor/rules", "rules", "components")


class AllocationError(RuntimeError):
    pass


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass
class Allocation:
    """A private root that the accepted registries can be pointed at for one control."""

    root: Path
    source_lane: Path = LANE_ROOT
    #: shipped path -> sha256 at allocation time (the immutability contract)
    originals: dict[str, str] = field(default_factory=dict)
    #: set by :meth:`verify_source_untouched` when the shipped files still match
    verified: bool = False

    # -- construction ------------------------------------------------------- #
    @classmethod
    def create(cls, base: str | os.PathLike, *, lane: Path | None = None) -> "Allocation":
        root = Path(base).resolve()
        root.mkdir(parents=True, exist_ok=True)
        source = lane or LANE_ROOT
        allocation = cls(root=root, source_lane=source)
        for relative in COPIED_FILES:
            origin = source / relative
            if not origin.is_file():
                raise AllocationError(f"missing source file for the allocation: {relative}")
            allocation.originals[relative] = sha256_file(origin)
            target = root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(origin, target)
        for relative in COPIED_DIRS:
            origin = source / relative
            target = root / relative
            if origin.is_dir():
                target.mkdir(parents=True, exist_ok=True)
        for relative in COPIED_TREES:
            origin = source / relative
            if not origin.is_dir():
                raise AllocationError(f"missing source tree for the allocation: {relative}")
            target = root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                shutil.rmtree(target)
            shutil.copytree(origin, target)
        return allocation

    # -- helpers ------------------------------------------------------------ #
    def path(self, relative: str) -> Path:
        return self.root / relative

    def write(self, relative: str, content: bytes | str) -> Path:
        target = self.path(relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, str):
            target.write_text(content, encoding="utf-8")
        else:
            target.write_bytes(content)
        return target

    def read_json(self, relative: str) -> dict:
        return json.loads(self.path(relative).read_text(encoding="utf-8"))

    def verify_source_untouched(self) -> dict:
        """The shipped copies must still hash to what they hashed to at allocation time."""
        differences = {}
        for relative, expected in self.originals.items():
            current = sha256_file(self.source_lane / relative)
            if current != expected:
                differences[relative] = {"expected": expected, "actual": current}
        self.verified = not differences
        return {"untouched": self.verified, "files_checked": len(self.originals),
                "differences": differences}

    # -- binding ------------------------------------------------------------ #
    @contextlib.contextmanager
    def bound(self):
        """Point the accepted modules' path globals at this allocation, then restore them."""
        from agrisense import component_registry as component_registry_module
        from agrisense import registry as agrisense_registry
        from services import core_component_registry as core_registry_module
        from services import workflow_graph as workflow_graph_module

        from agrisense import rules_bridge as rules_bridge_module

        bindings = {
            agrisense_registry: {"ROOT": self.root,
                                 "REGISTRY_PATH": self.root / "model_registry.json"},
            rules_bridge_module: {"_RULES_DIR": self.root / "vendor" / "rules"},
            component_registry_module: {
                "ROOT": self.root,
                "REGISTRY_PATH": self.root / "component_registry.json"},
            core_registry_module: {
                "ROOT": self.root,
                "REGISTRY_PATH": self.root / "config" / "core_component_registry.json"},
            workflow_graph_module: {
                "GRAPH_PATH": self.root / "config" / "workflow_graph.json"},
        }
        saved: list[tuple[object, str, object]] = []
        try:
            for module, attributes in bindings.items():
                for name, value in attributes.items():
                    saved.append((module, name, getattr(module, name)))
                    setattr(module, name, value)
            vendor = str(self.root / "vendor" / "rules")
            if vendor not in sys.path:
                sys.path.insert(0, vendor)
            yield self
        finally:
            for module, name, value in reversed(saved):
                setattr(module, name, value)
            vendor = str(self.root / "vendor" / "rules")
            if vendor in sys.path:
                sys.path.remove(vendor)
            # An adapter cache keyed on the shipped registry must not leak across allocations.
            from agrisense import adapters as adapters_module

            adapters_module.get_adapter.cache_clear()

    def snapshot(self, relative: str) -> dict:
        path = self.path(relative)
        return {"path": relative, "exists": path.is_file(),
                "bytes": path.stat().st_size if path.is_file() else 0,
                "sha256": sha256_file(path) if path.is_file() else None}
