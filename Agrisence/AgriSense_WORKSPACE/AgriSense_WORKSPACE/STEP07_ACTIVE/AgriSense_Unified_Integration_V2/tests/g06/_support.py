"""Shared machinery for the GC-G06-S01 controls.

The CP01/CP02 corrections are qualified by controls in the *new* G06 evidence path. Nothing here
re-runs a historical suite to re-derive a conclusion it already published; the commands that were
executed for regression evidence are recorded separately in CP01/CP02's change inventory.

Three isolation rules this module enforces, because each of them has been a defect before:

* the rule registry is **copied** into a private allocation and the module's ``ROOT`` is repointed,
  so a control can register and activate a version without touching the shipped registry;
* the offline-maintenance audit is redirected into that allocation, so a control leaves no audit
  row in the product's own ``data/`` directory;
* nothing here sets ``AGRISENSE_OFFLINE_MAINTENANCE`` globally: a grant is opened and closed by an
  explicit context manager, and the ambient value is restored, including when it was unset.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest

from services import core_component_registry as core
from services.g01 import operational_authority

LANE = Path(__file__).resolve().parents[2]

#: A rule-1 plugin that wraps the shipped analysis and stamps which version answered. The stamp is
#: how a control shows *which* version actually served a request, rather than which one the registry
#: claims is active.
_PLUGIN = '''"""Locally reviewed CP01 control plugin (never shipped, never activated outside a sandbox)."""
from rules.rule1_soil_analysis import analyze_soil

MARKER = {marker!r}
READY_FILE = {ready!r}
RELEASE_FILE = {release!r}


def evaluate(payload, now=None):
    import os
    import time

    output = analyze_soil(payload, now=now)
    if READY_FILE and os.environ.get("G06_GATE") == MARKER:
        with open(READY_FILE, "w", encoding="utf-8") as handle:
            handle.write(MARKER)
        deadline = time.time() + 30
        while not os.path.exists(RELEASE_FILE):
            if time.time() > deadline:      # a control that hangs is a control that fails
                raise RuntimeError("G06 gate was never released")
            time.sleep(0.01)
    output["plugin_marker"] = MARKER
    return output
'''


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    """A private copy of the accepted registry, with the module repointed at it."""
    registry = core.read_registry()
    # every artifact the registry references, not only the builtins: a workflow that routes another
    # rule must still find that rule's reviewed plugin inside the allocation
    for name in core.NAMES:
        for entry in registry["components"][name].values():
            rel = entry["artifact"]
            target = tmp_path / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(core.ROOT / rel, target)
    registry_path = tmp_path / "config" / "core_component_registry.json"
    registry_path.parent.mkdir(parents=True, exist_ok=True)
    registry_path.write_text(json.dumps(registry, indent=2), encoding="utf-8")
    monkeypatch.setattr(core, "ROOT", tmp_path)
    monkeypatch.setattr(core, "REGISTRY_PATH", registry_path)

    audit = tmp_path / "data" / "offline_maintenance_audit.jsonl"
    monkeypatch.setattr(operational_authority, "_audit_root", lambda: tmp_path)
    return SimpleNamespace(root=tmp_path, registry_path=registry_path,
                           history=tmp_path / "CORE_COMPONENT_RELEASE_HISTORY.jsonl",
                           audit=audit)


# --------------------------------------------------------------------------- #
# the offline capability, used exactly as an operator would
# --------------------------------------------------------------------------- #
@contextmanager
def maintenance(operation: str, target: str, *, enabled: bool = True,
                deployment: str | None = None, reason: str = "g06 control: offline activation"):
    """Open one offline maintenance grant inside an explicitly isolated environment."""
    previous = {name: os.environ.get(name)
                for name in (operational_authority.MAINTENANCE_ENV,
                             operational_authority.DEPLOYMENT_ENV)}
    if enabled:
        os.environ[operational_authority.MAINTENANCE_ENV] = "1"
    else:
        os.environ.pop(operational_authority.MAINTENANCE_ENV, None)
    if deployment is None:
        os.environ.pop(operational_authority.DEPLOYMENT_ENV, None)
    else:
        os.environ[operational_authority.DEPLOYMENT_ENV] = deployment
    try:
        with operational_authority.offline_maintenance(operation=operation, target=target,
                                                       reason=reason) as grant:
            yield grant
    finally:
        for name, value in previous.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def register(sandbox, key: str, *, marker: str | None = None, gate=None,
             version: str | None = None) -> Path:
    """Create a reviewed rule-1 plugin spec in the allocation (no registry mutation)."""
    marker = marker or key
    ready = release = None
    if gate is not None:
        ready, release = str(gate[0]), str(gate[1])
    artifact = sandbox.root / "components" / "team_rule1" / key / "component.py"
    artifact.parent.mkdir(parents=True, exist_ok=True)
    artifact.write_text(_PLUGIN.format(marker=marker, ready=ready, release=release),
                        encoding="utf-8")
    spec = {"type": "reviewed_rule_plugin_v1", "version": version or f"rule1-{key}",
            "artifact": artifact.relative_to(sandbox.root).as_posix(),
            "trusted_code_reviewed": True}
    spec_path = sandbox.root / f"spec-{key}.json"
    spec_path.write_text(json.dumps(spec), encoding="utf-8")
    return spec_path


def authorized_register(sandbox, key: str, **kwargs) -> dict:
    spec_path = register(sandbox, key, **kwargs)
    with maintenance("rule.register", f"rule1/{key}") as grant:
        return core.register("rule1", key, spec_path, maintenance=grant)


def authorized_activate(sandbox, key: str) -> dict:
    with maintenance("rule.activate", f"rule1/{key}") as grant:
        return core.activate("rule1", key, maintenance=grant)


def authorized_rollback(sandbox, name: str = "rule1") -> dict:
    target = f"{name}/{core.read_registry()['previous_active'].get(name) or ''}"
    with maintenance("rule.rollback", target) as grant:
        return core.rollback(name, maintenance=grant)


def history_rows(sandbox) -> list[dict]:
    if not sandbox.history.exists():
        return []
    return [json.loads(line) for line in sandbox.history.read_text(encoding="utf-8").splitlines()
            if line.strip()]


def audit_rows(sandbox) -> list[dict]:
    if not sandbox.audit.exists():
        return []
    return [json.loads(line) for line in sandbox.audit.read_text(encoding="utf-8").splitlines()
            if line.strip()]


# --------------------------------------------------------------------------- #
# a genuine separate process
# --------------------------------------------------------------------------- #
#: Runs in its own interpreter: no import cache, no in-memory module, nothing shared with the
#: driving process except the registry file on disk. The isolation is re-declared there because the
#: registry path is a module constant, not an environment variable -- that is the same code path the
#: already-running product takes, not a test-only shortcut.
_CHILD = '''
import json, os, sys
from pathlib import Path
from services import core_component_registry as core

root = Path(sys.argv[1])
core.ROOT = root
core.REGISTRY_PATH = root / "config" / "core_component_registry.json"
key, _entry = core.selected("rule1")
_module_key, module = core.active_module("rule1")
output = core.invoke("rule1", {"measurements": {"ph": 6.4}, "growing_medium": "mineral_soil"})
print(json.dumps({"pid": os.getpid(), "selected": key, "active_module_key": _module_key,
                  "marker": output.get("plugin_marker"),
                  "module_file": str(getattr(module, "__file__", ""))}))
'''


def run_in_separate_process(sandbox) -> dict:
    """Read the registry from a *new* interpreter and report which version answered."""
    script = sandbox.root / "child_probe.py"
    script.write_text(_CHILD, encoding="utf-8")
    environment = {**os.environ, "PYTHONPATH": f"{LANE}{os.pathsep}{LANE / 'tests'}"}
    process = subprocess.run([sys.executable, "-B", str(script), str(sandbox.root)],
                             capture_output=True, text=True, cwd=str(LANE), env=environment,
                             timeout=180)
    assert process.returncode == 0, process.stderr[-3000:]
    return json.loads(process.stdout.strip().splitlines()[-1])


def monitor_payload(*, environment: str = "open_field", crop: str = "cucumber") -> dict:
    """An existing-crop request that really executes Rule 1 through the product entry point.

    The shipped example requests for this scenario carry illustrative, untimestamped soil, so the
    workflow (correctly) never runs Rule 1 on them. This payload supplies a fresh, complete 7-in-1
    reading, which is what makes the routing observable at all.
    """
    from datetime import datetime, timezone

    return {"environment": environment, "scenario": "monitor_existing_crop", "crop": crop,
            "stage": "vegetative", "growing_medium": "mineral_soil", "soil_type": "sandy loam",
            "soil": {"timestamp": datetime.now(timezone.utc).isoformat(),
                     "measurements": {"ph": 6.2, "ec": 1200, "soil_moisture": 40,
                                      "soil_temperature": 23}}}
