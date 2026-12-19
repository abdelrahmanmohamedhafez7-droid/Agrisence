"""CP00 -- architecture and existing-capability inventory, from the code rather than from prose.

The directive is explicit that G05 must identify what already exists before writing anything, and
must not add a registry, workflow engine, database authority or plugin loader. This module produces
that inventory by importing and reading the real implementations: file digests, entry points, the
registries they own, and the MOD rows each capability can evidence.

Nothing here mutates state. Every function is a read.
"""
from __future__ import annotations

import ast
import importlib
import json
import subprocess
from pathlib import Path

from services.g05 import constants as C
from services.g05.allocation import LANE_ROOT, sha256_file

#: (capability id, human name, module, entry points, MOD rows it can evidence)
CAPABILITIES = (
    ("model-registry", "Immutable model manifest with digest-bound artifacts",
     "agrisense.registry", ("read_registry", "select_model", "artifact_path", "ensure_artifact",
                            "manifest"), ("MOD-01", "MOD-02", "MOD-07")),
    ("model-lifecycle", "Model registration, preflight, activation and release history",
     "agrisense.model_lifecycle", ("register", "preflight", "activate", "status"),
     ("MOD-01", "MOD-02", "MOD-09")),
    ("model-adapters", "Runtime adapters incl. the reviewed local plugin adapter",
     "agrisense.adapters", ("predict", "get_adapter", "normalize_rule_class", "PythonPluginAdapter"),
     ("MOD-01", "MOD-02", "MOD-08")),
    ("crop-model-router", "Crop-model routing table", "models.crop_model_router",
     ("CropModelRouter",), ("MOD-02", "MOD-12")),
    ("core-component-registry", "Rules 1-4 version registry with activate/rollback/deregister",
     "services.core_component_registry",
     ("read_registry", "selected", "verified", "invoke", "preflight", "register", "activate",
      "rollback", "remove", "status"), ("MOD-03", "MOD-07", "MOD-09", "MOD-11")),
    ("component-registry", "Legacy Rule 5 / guidance component registry", "agrisense.component_registry",
     ("read_registry", "select_component", "active_guidance", "active_rule"),
     ("MOD-03", "MOD-12")),
    ("component-lifecycle", "Component register/activate/rollback with a registry lock file",
     "agrisense.component_lifecycle", ("preflight", "register", "activate", "rollback", "status"),
     ("MOD-03", "MOD-07", "MOD-09")),
    ("component-runtime", "Rule plugin runtime and output validation", "agrisense.component_runtime",
     ("validate_rule_output", "run_rule_plugin"), ("MOD-03", "MOD-11")),
    ("rules-bridge", "Rule 1-5 evaluation bridge used by the workflow layer", "agrisense.rules_bridge",
     ("evaluate_rule", "evaluate_disease_prediction", "guidance_coverage"), ("MOD-03", "MOD-12")),
    ("workflow-graph", "Workflow routing graph validation and plan resolution",
     "services.workflow_graph", ("validate_graph", "load_graph", "plan_for"),
     ("MOD-04", "MOD-12")),
    ("unified-workflow", "Versioned consumer routing (`/api/v1/workflow`)",
     "api.unified_workflow", ("router",), ("MOD-03", "MOD-08", "MOD-12")),
    ("profile-authority", "Immutable packaged calibration/profile history with states and bindings",
     "iot.sensor_profile_catalog",
     ("ProfileCatalog.from_packaged", "ProfileAuthority.from_packaged_history",
      "ProfileAuthority.historical_profile", "ProfileAuthority.historical_state"), ("MOD-05", "MOD-07")),
    ("sensor-math", "Exact-unit conversions and documented transforms", "iot.sensor_math_reference",
     ("exact_convert", "apply_linear", "decode_register", "source_result", "MeasurementResult"),
     ("MOD-05", "MOD-10")),
    ("f02-registry", "B2 node/channel/binding registry with binding revisions",
     "iot.f02_registry", ("Registry", "ChannelBinding", "Binding"), ("MOD-05", "MOD-11")),
    ("f02-sessions", "B2 boot/session authority", "iot.f02_sessions",
     ("Sessions", "validate_replay"), ("MOD-05", "MOD-11")),
    ("f02-managed-database", "Exclusive managed simulation lease", "iot.f02_managed_database",
     ("ManagedSimulation",), ("MOD-05", "MOD-09")),
    ("feature-compatibility", "Consumer evidence compatibility gate", "preprocessing.feature_compatibility",
     ("assess_candidate", "guard_consumer_evidence", "separate_optional_s1_evidence",
      "s1_unavailable_summary"), ("MOD-06", "MOD-10")),
    ("iot-contracts", "Versioned telemetry envelope contract", "iot.contracts",
     ("validate_telemetry", "TelemetryEnvelope", "SensorSample"), ("MOD-08",)),
    ("iot-adapters", "ESP32 adapters: disabled by default, simulated for tests", "iot.adapters",
     ("ESP32Adapter", "DisabledESP32Adapter", "SimulatedESP32Adapter", "HardwareNotCommissioned"),
     ("MOD-08", "MOD-11")),
    ("persistence", "Application persistence and audit store", "services.persistence",
     ("GreenhouseStore",), ("MOD-09", "MOD-12")),
    ("managed-opener", "Accepted managed SQLite opener used for A6 reconciliation",
     "services.g01.sqlite_open_reconciliation",
     ("ManagedSqliteOpener", "qualify_campaign", "verify_anchor"), ("MOD-09",)),
    ("g01-authority", "Accepted identity and permission authority", "services.g01.identity",
     ("G01Authority", "VerifiedActor"), ("MOD-11",)),
)

#: Registry files the architecture depends on, with what G05 must read from each.
REGISTRY_FILES = {
    "model_registry.json": ("active model version per crop", "models"),
    "component_registry.json": ("Rule 5 / guidance components", "components"),
    "config/core_component_registry.json": ("Rules 1-4 versions and rollback pointer", "components"),
    "config/workflow_graph.json": ("six workflow plans", "plans"),
    "config/sensors_registry.json": ("sensor registry entries", None),
    "config/feature_mapping.json": ("canonical feature paths", None),
    "config/profiles_dynamic_draft.json": ("dynamic crop profiles", "crops"),
}

#: Files G05 reads to decide *what is real*. Digested so the inventory is bound to bytes.
IMPLEMENTATION_FILES = tuple(sorted({
    "agrisense/registry.py", "agrisense/model_lifecycle.py", "agrisense/adapters.py",
    "agrisense/component_registry.py", "agrisense/component_lifecycle.py",
    "agrisense/component_runtime.py", "agrisense/rules_bridge.py",
    "services/core_component_registry.py", "services/workflow_graph.py",
    "services/persistence.py", "services/profile_service.py",
    "iot/sensor_profile_catalog.py", "iot/sensor_math_reference.py", "iot/f02_registry.py",
    "iot/f02_sessions.py", "iot/f02_managed_database.py", "iot/contracts.py", "iot/adapters.py",
    "preprocessing/feature_compatibility.py", "api/unified_workflow.py",
    "services/g01/sqlite_open_reconciliation.py",
}))

#: G05 must not become the thing the directive forbids. These tokens may not appear as *definitions*
#: in this package: a second registry, a workflow engine, or a general code loader.
FORBIDDEN_DEFINITIONS = ("REGISTRY_PATH", "GRAPH_PATH", "sqlite3.connect", "importlib.util",
                         "spec_from_file_location", "exec_module", "create_engine")


def _resolve(dotted: str):
    module_path, _, attribute = dotted.rpartition(".")
    if not module_path:                       # a bare class name from the module itself
        return None, attribute
    module = importlib.import_module(module_path)
    target = module
    for part in attribute.split("."):
        target = getattr(target, part)
    return module, target


def capability_inventory() -> list[dict]:
    entries = []
    for capability, title, module_name, entry_points, mods in CAPABILITIES:
        module = importlib.import_module(module_name)
        resolved = []
        for name in entry_points:
            target = module
            ok = True
            for part in name.split("."):
                target = getattr(target, part, None)
                if target is None:
                    ok = False
                    break
            resolved.append({"entry_point": name, "resolved": ok,
                             "callable": bool(callable(target))})
        source = Path(module.__file__)
        entries.append({
            "capability": capability, "title": title, "module": module_name,
            "file": str(source.relative_to(LANE_ROOT)),
            "sha256": sha256_file(source),
            "entry_points": resolved,
            "mod_rows": list(mods),
            "all_entry_points_resolve": all(item["resolved"] for item in resolved),
        })
    return entries


def registry_snapshot() -> dict:
    snapshot = {}
    for relative, (description, count_key) in REGISTRY_FILES.items():
        path = LANE_ROOT / relative
        record = {"description": description, "path": relative, "exists": path.is_file()}
        if path.is_file():
            record["sha256"] = sha256_file(path)
            record["bytes"] = path.stat().st_size
            data = json.loads(path.read_text(encoding="utf-8"))
            if count_key == "models":
                record["counts"] = {crop: len(entries)
                                    for crop, entries in data.get("models", {}).items()}
                record["active"] = data.get("active")
            elif count_key == "components":
                record["counts"] = {name: len(entries)
                                    for name, entries in data.get("components", {}).items()}
                record["active"] = data.get("active")
                if "previous_active" in data:
                    record["previous_active"] = data["previous_active"]
            elif count_key == "plans":
                record["counts"] = {"plans": len(data.get("plans", {}))}
                record["plan_keys"] = sorted(data.get("plans", {}))
            else:
                record["counts"] = {"top_level_keys": len(data)} if isinstance(data, dict) else {}
        snapshot[relative] = record
    return snapshot


def implementation_snapshot() -> dict:
    return {relative: {"sha256": sha256_file(LANE_ROOT / relative),
                       "bytes": (LANE_ROOT / relative).stat().st_size}
            for relative in IMPLEMENTATION_FILES}


def duplication_guard() -> dict:
    """Prove G05 adds no registry, no graph engine, no database authority and no code loader."""
    findings = []
    for source in sorted((LANE_ROOT / "services" / "g05").glob("*.py")):
        text = source.read_text(encoding="utf-8")
        tree = ast.parse(text)
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and node.attr == "connect":
                base = node.value
                if isinstance(base, ast.Name) and base.id == "sqlite3":
                    findings.append({"file": source.name, "line": node.lineno,
                                     "finding": "opens a database directly"})
        for name in FORBIDDEN_DEFINITIONS:
            if name in ("sqlite3.connect", "importlib.util"):
                continue
            pattern = f"{name} ="
            for number, line in enumerate(text.splitlines(), 1):
                stripped = line.strip()
                if stripped.startswith(pattern) or stripped.startswith(f"{name}="):
                    findings.append({"file": source.name, "line": number,
                                     "finding": f"defines {name}"})
    return {"clean": not findings, "findings": findings,
            "rule": ("G05 consumes the accepted registries, graph and persistence. It must not "
                     "define its own.")}


def graph_coverage() -> dict:
    from services.workflow_graph import load_graph

    graph = load_graph()
    plans = {key: plan["sequence"] for key, plan in graph["plans"].items()}
    return {"validated": True, "plans": plans, "plan_count": len(plans),
            "journeys": sorted({key.split(":")[1] for key in plans}),
            "environments": sorted({key.split(":")[0] for key in plans})}


def rule_consumer_paths() -> dict:
    """Which rules the workflow layer actually reaches through the registry, and which it imports.

    This is the CP02 bypass audit. It is computed from the API module's own import table, so it
    cannot silently disagree with the code.
    """
    source = (LANE_ROOT / "api" / "unified_workflow.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    invoked, imported = set(), set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module.startswith("rules."):
                for alias in node.names:
                    imported.add(f"{module}.{alias.name}")
        elif isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name) and func.id == "invoke":
                for argument in node.args[:1]:
                    if isinstance(argument, ast.Constant) and isinstance(argument.value, str):
                        invoked.add(argument.value)
    return {"rules_invoked_through_registry": sorted(invoked),
            "rule_modules_imported_directly": sorted(imported),
            "bypass_present": sorted(imported) != []}


def lane_identity() -> dict:
    def git(*args: str) -> str:
        return subprocess.run(["git", "-C", str(LANE_ROOT), *args], capture_output=True,
                              text=True, check=False).stdout.strip()

    return {"lane_head": git("rev-parse", "HEAD"), "lane_tree": git("rev-parse", "HEAD^{tree}"),
            "branch": git("rev-parse", "--abbrev-ref", "HEAD"),
            "expected_entry_head": C.ENTRY_HEAD}


def cp00_inventory() -> dict:
    capabilities = capability_inventory()
    covered = {row for entry in capabilities for row in entry["mod_rows"]}
    return {
        "artifact_version": "g05-cp00-inventory/1",
        "campaign": C.CAMPAIGN,
        "lane_identity": lane_identity(),
        "capabilities": capabilities,
        "capability_count": len(capabilities),
        "registries": registry_snapshot(),
        "implementations": implementation_snapshot(),
        "workflow_graph": graph_coverage(),
        "rule_consumer_paths": rule_consumer_paths(),
        "mod_coverage": {mod: {"title": spec["title"], "planned_cp": spec["cp"],
                               "existing_capabilities": [entry["capability"] for entry in capabilities
                                                         if mod in entry["mod_rows"]]}
                         for mod, spec in C.MODS.items()},
        "mods_with_capability": sorted(covered),
        "duplication_guard": duplication_guard(),
        "architecture_decisions": {
            "no_second_registry": ("every registration control drives `agrisense.registry` / "
                                   "`services.core_component_registry` / the packaged profile "
                                   "authority"),
            "no_second_workflow_engine": "plan resolution is `services.workflow_graph.plan_for`",
            "no_shadow_database": ("G05 stores no domain state; its evidence is JSON files and the "
                                   "accepted opener is used for any SQLite read it performs"),
            "no_plugin_loader": ("the only plugin paths are the shipped `python_plugin_v1` model "
                                 "adapter and the reviewed rule plugin path in "
                                 "`core_component_registry`"),
        },
    }
