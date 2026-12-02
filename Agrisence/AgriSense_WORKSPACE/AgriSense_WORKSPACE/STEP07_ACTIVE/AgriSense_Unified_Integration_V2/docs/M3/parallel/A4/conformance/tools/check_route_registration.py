#!/usr/bin/env python3
"""A4-R1 static route-registration reconciliation (R04) — independent,
bidirectional, source-derived.

The A4-06 P1 segment-literal check proved only that path fragments occur in
source files; it could NOT prove the actual method/path/handler/application/
registration relationship (an invented route can contain real fragments).
This checker closes that gap:

  1. It RE-RUNS the actual extraction tool (conformance/tools/extract_route_inventory.py)
     against the immutable R12 source (no committed extraction is trusted).
  2. It derives the disease-mounting facts independently from api/app.py source
     via AST: the `_DISEASE_ROUTES` whitelist, the APIRoute selection/copy
     mechanism, the absence of any disease-app include_router/mount, the
     canonical Rule5 handler, the Team Core Rule1–Rule4 authority marker, and
     the declared FastAPI versions of both apps.
  3. It re-derives the expected inventory route record for EVERY extracted
     registration (application, entrypoint, method, path, handler, line,
     router prefix, mechanism, canonical_mounted, api_version) and compares
     field-by-field against the committed interface-inventory.json.
  4. Completeness is verified IN BOTH DIRECTIONS: every source registration is
     accounted for in the inventory, and every claimed IMPLEMENTED_AT_R12
     inventory route corresponds to an actual source registration. Hardcoded
     route counts are never used as proof of completeness.
  5. Registrations that cannot be resolved statically are reported as exact
     unresolved constructs (from the extractor's dynamic_registration_findings)
     rather than guessed.

Registration controls (in-memory mutation of the inventory; the actual
protected backend files are never modified) prove rejection of:
  X01 invented route composed of real source fragments   -> ROUTE_NOT_IN_EXTRACTION
  X02 correct path with incorrect HTTP method            -> METHOD_MISMATCH
  X03 correct method/path with incorrect handler         -> HANDLER_MISMATCH
  X04 incorrect router prefix                            -> PREFIX_MISMATCH
  X05 incorrect mounting relationship                    -> MOUNT_MISMATCH
  X06 standalone route falsely classified as canonical   -> APP_MISMATCH
  X07 required canonical mounted disease route omitted   -> REQUIRED_DISEASE_MOUNT_MISSING
  X08 unregistered route falsely labeled implemented     -> ROUTE_NOT_IN_EXTRACTION
  X09 actual route missing from the inventory            -> EXTRACTION_ROUTE_UNACCOUNTED
  X10 application version mismatch                       -> APIVERSION_MISMATCH
  X11 required disease whitelist changed                 -> DISEASE_WHITELIST_MISMATCH (facts-level)

Run: python3 check_route_registration.py <a4_dir> <backend_root>
Exit: 0 = reconciled; 1 = any discrepancy (causal signatures printed).
"""
from __future__ import annotations

import ast
import copy
import json
import subprocess
import sys
import tempfile
from pathlib import Path

SIG_ROUTE_NOT_IN_EXTRACTION = "ROUTE_NOT_IN_EXTRACTION"
SIG_EXTRACTION_ROUTE_UNACCOUNTED = "EXTRACTION_ROUTE_UNACCOUNTED"
SIG_METHOD_MISMATCH = "METHOD_MISMATCH"
SIG_HANDLER_MISMATCH = "HANDLER_MISMATCH"
SIG_PREFIX_MISMATCH = "PREFIX_MISMATCH"
SIG_MOUNT_MISMATCH = "MOUNT_MISMATCH"
SIG_APP_MISMATCH = "APP_MISMATCH"
SIG_ENTRYPOINT_MISMATCH = "ENTRYPOINT_MISMATCH"
SIG_PATH_MISMATCH = "PATH_MISMATCH"
SIG_LINE_MISMATCH = "LINE_MISMATCH"
SIG_MECHANISM_MISMATCH = "MECHANISM_MISMATCH"
SIG_APIVERSION_MISMATCH = "APIVERSION_MISMATCH"
SIG_REQUIRED_DISEASE_MOUNT_MISSING = "REQUIRED_DISEASE_MOUNT_MISSING"
SIG_DISEASE_WHITELIST_MISMATCH = "DISEASE_WHITELIST_MISMATCH"
SIG_DISEASE_APP_MOUNTED = "DISEASE_APP_MOUNTED"
SIG_RULE5_MISSING = "RULE5_MISSING"
SIG_TEAM_CORE_AUTHORITY_MISSING = "TEAM_CORE_AUTHORITY_MISSING"
SIG_VERSION_DECL_MISSING = "VERSION_DECL_MISSING"

REQUIRED_DISEASE_ROUTES = {
    "/api/v1/models",
    "/api/v1/guidance/coverage",
    "/api/v1/image-guidance/{crop_type}",
    "/api/v1/disease/predict",
}
ENTRYPOINT_BY_FNAME = {"app.py": "api/app.py", "unified_workflow.py": "api/unified_workflow.py",
                       "api.py": "agrisense/api.py"}
MECH_DECORATOR = "FastAPI app/router decorator"
MECH_INCLUDE_ROUTER = ("include_router(api/unified_workflow.py router, prefix=/api/v1/workflow) "
                       "at api/app.py line 2669")
MECH_DYNAMIC_COPY = ("dynamic copy: app.router.routes.append for APIRoute paths in _DISEASE_ROUTES "
                     "at api/app.py lines 2672-2678")


def parse_backend_facts(backend: Path) -> dict:
    """Independently derive disease-mounting + version facts from source (AST)."""
    app_src = (backend / "api" / "app.py").read_text()
    app_tree = ast.parse(app_src)
    dis_app_src = (backend / "agrisense" / "api.py").read_text()
    dis_tree = ast.parse(dis_app_src)

    whitelist: set[str] | None = None
    for node in ast.walk(app_tree):
        if isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name) and t.id == "_DISEASE_ROUTES":
                    if isinstance(node.value, ast.Set):
                        whitelist = {e.value for e in node.value.elts if isinstance(e, ast.Constant)}
    # APIRoute selection mechanism present?
    copy_mechanism = ("isinstance(_route, APIRoute)" in app_src
                      and "_route.path in _DISEASE_ROUTES" in app_src
                      and "app.router.routes.append(_route)" in app_src)
    # the complete standalone disease app must NOT be mounted/included
    disease_app_mounted = ("include_router(_disease_app" in app_src) or (
        "app.mount(" in app_src and "_disease_app" in app_src)
    # Rule5 canonical handler + Team Core authority marker
    rule5_handler = '@app.post("/api/v1/rules/5/evaluate"' in app_src
    team_core_marker = '"rules_1_to_4_authority":"team_core"' in app_src.replace(" ", "")
    # declared versions
    import re
    m_can = re.search(r'FastAPI\((?:[^)]*?)version=["\']([^"\']+)["\']', app_src, re.S)
    m_dis = re.search(r'FastAPI\((?:[^)]*?)version=["\']([^"\']+)["\']', dis_app_src, re.S)
    return {
        "whitelist": whitelist,
        "copy_mechanism": copy_mechanism,
        "disease_app_mounted": disease_app_mounted,
        "rule5_handler": rule5_handler,
        "team_core_marker": team_core_marker,
        "canonical_version": m_can.group(1) if m_can else None,
        "standalone_version": m_dis.group(1) if m_dis else None,
    }


def run_extraction(backend: Path) -> dict:
    """Re-run the ACTUAL extraction tool against the read-only source."""
    tool = Path(__file__).resolve().parent / "extract_route_inventory.py"
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "extraction.json"
        p = subprocess.run([sys.executable, str(tool), str(backend), str(out)],
                           capture_output=True, text=True)
        if p.returncode != 0 or not out.is_file():
            raise RuntimeError(f"extraction tool failed: {p.stderr[:300]}")
        return json.loads(out.read_text())


def derive_expected(extraction: dict, facts: dict) -> dict[str, dict]:
    """Derive the expected inventory route record for every extracted
    registration — purely from source-derived facts (not from the overlay)."""
    expected: dict[str, dict] = {}
    whitelist = facts["whitelist"] or set()
    for f in extraction["files"]:
        fname = Path(f["file"]).name
        for r in f["routes"]:
            lookup = r.get("full_path_static") or r.get("path_literal") or ""
            if fname == "api.py":
                copied = r["path_literal"] in whitelist
                app = "canonical_team_backend" if copied else "standalone_disease_app"
                mech = MECH_DYNAMIC_COPY if copied else MECH_DECORATOR
                mounted = copied
            elif fname == "unified_workflow.py":
                app, mech, mounted = "canonical_team_backend", MECH_INCLUDE_ROUTER, True
            else:  # app.py
                app, mech, mounted = "canonical_team_backend", MECH_DECORATOR, True
            prefix = "STD" if app.startswith("standalone") else "CAN"
            route_id = f"{prefix}-{r['method']}-{lookup}"
            version_decl = (facts["canonical_version"] if app == "canonical_team_backend"
                            else facts["standalone_version"])
            expected[route_id] = {
                "route_id": route_id,
                "application": app,
                "entrypoint_file": ENTRYPOINT_BY_FNAME[fname],
                "method": r["method"],
                "path": lookup,
                "path_literal_in_source": r["path_literal"],
                "api_version_contains": version_decl,
                "registration": {
                    "mechanism": mech,
                    "decorator_line": r["line"],
                    "handler_symbol": r["handler"],
                    "router_prefix": r.get("router_prefix"),
                },
                "canonical_mounted": mounted,
            }
    return expected


def reconcile(inventory: dict, expected: dict, facts: dict) -> list[str]:
    """Field-by-field bidirectional reconciliation. Returns failure strings."""
    fails: list[str] = []
    inv_routes = {r["route_id"]: r for r in inventory["routes"]}
    impl_ids = {rid for rid, r in inv_routes.items() if r.get("status") == "IMPLEMENTED_AT_R12"}

    # direction 1: every extracted registration accounted for, field-exact
    for rid, exp in expected.items():
        if rid not in inv_routes:
            fails.append(f"{SIG_EXTRACTION_ROUTE_UNACCOUNTED}: {rid} derived from source but absent from inventory")
            continue
        got = inv_routes[rid]
        if got.get("status") != "IMPLEMENTED_AT_R12":
            fails.append(f"{SIG_EXTRACTION_ROUTE_UNACCOUNTED}: {rid} source-registered but inventory status={got.get('status')}")
        for field in ("application", "entrypoint_file", "method", "path", "path_literal_in_source", "canonical_mounted"):
            if got.get(field) != exp[field]:
                sig = {"application": SIG_APP_MISMATCH, "entrypoint_file": SIG_ENTRYPOINT_MISMATCH,
                       "method": SIG_METHOD_MISMATCH, "path": SIG_PATH_MISMATCH,
                       "path_literal_in_source": SIG_PATH_MISMATCH, "canonical_mounted": SIG_MOUNT_MISMATCH}[field]
                fails.append(f"{sig}: {rid}: {field}={got.get(field)!r} expected {exp[field]!r}")
        reg_got, reg_exp = got.get("registration", {}), exp["registration"]
        if reg_got.get("handler_symbol") != reg_exp["handler_symbol"]:
            fails.append(f"{SIG_HANDLER_MISMATCH}: {rid}: handler={reg_got.get('handler_symbol')!r} expected {reg_exp['handler_symbol']!r}")
        if reg_got.get("decorator_line") != reg_exp["decorator_line"]:
            fails.append(f"{SIG_LINE_MISMATCH}: {rid}: line={reg_got.get('decorator_line')} expected {reg_exp['decorator_line']}")
        if reg_got.get("router_prefix") != reg_exp["router_prefix"]:
            fails.append(f"{SIG_PREFIX_MISMATCH}: {rid}: router_prefix={reg_got.get('router_prefix')!r} expected {reg_exp['router_prefix']!r}")
        if reg_got.get("mechanism") != reg_exp["mechanism"]:
            fails.append(f"{SIG_MECHANISM_MISMATCH}: {rid}: mechanism={reg_got.get('mechanism')!r}")
        want_ver = exp["api_version_contains"]
        if want_ver and want_ver not in (got.get("api_version") or ""):
            fails.append(f"{SIG_APIVERSION_MISMATCH}: {rid}: api_version={got.get('api_version')!r} lacks declared {want_ver!r}")

    # direction 2: every claimed IMPLEMENTED route corresponds to source registration
    for rid in sorted(impl_ids):
        if rid not in expected:
            fails.append(f"{SIG_ROUTE_NOT_IN_EXTRACTION}: {rid} claimed IMPLEMENTED_AT_R12 but no source registration derives it")

    # disease-mounting obligations
    wl = facts["whitelist"]
    if wl is None or wl != REQUIRED_DISEASE_ROUTES:
        fails.append(f"{SIG_DISEASE_WHITELIST_MISMATCH}: _DISEASE_ROUTES={sorted(wl) if wl else None}")
    if not facts["copy_mechanism"]:
        fails.append(f"{SIG_DISEASE_WHITELIST_MISMATCH}: APIRoute selection/copy mechanism not found in api/app.py source")
    if facts["disease_app_mounted"]:
        fails.append(f"{SIG_DISEASE_APP_MOUNTED}: the complete standalone disease app appears mounted/included into the canonical app")
    for path in sorted(REQUIRED_DISEASE_ROUTES):
        rid = next((r for r in expected if r.endswith(path) and expected[r]["application"] == "canonical_team_backend"), None)
        if rid is None or not expected[rid]["canonical_mounted"]:
            fails.append(f"{SIG_REQUIRED_DISEASE_MOUNT_MISSING}: canonical disease route not derived as mounted: {path}")
            continue
        got = inv_routes.get(rid)
        if got is None or got.get("canonical_mounted") is not True or got.get("application") != "canonical_team_backend":
            fails.append(f"{SIG_REQUIRED_DISEASE_MOUNT_MISSING}: {rid} not canonical_mounted in inventory")
    for rid, exp in expected.items():
        if rid.startswith("STD-") and exp["canonical_mounted"]:
            fails.append(f"{SIG_MOUNT_MISMATCH}: {rid} standalone route derived as canonical_mounted")
    if not facts["rule5_handler"]:
        fails.append(f"{SIG_RULE5_MISSING}: canonical Rule5 handler @app.post('/api/v1/rules/5/evaluate') not found in api/app.py")
    if not facts["team_core_marker"]:
        fails.append(f"{SIG_TEAM_CORE_AUTHORITY_MISSING}: rules_1_to_4_authority team_core marker not found")
    if facts["canonical_version"] is None or facts["standalone_version"] is None:
        fails.append(f"{SIG_VERSION_DECL_MISSING}: could not declare FastAPI versions from source")
    return fails


# ---------------- controls ----------------

def _mutate(inv: dict, rid: str, fn) -> dict:
    out = copy.deepcopy(inv)
    for r in out["routes"]:
        if r["route_id"] == rid:
            fn(r)
            return out
    raise AssertionError(f"control victim route not found: {rid}")


def controls(inventory: dict, expected: dict, facts: dict) -> list[tuple[str, bool, str]]:
    results = []

    def expect(name: str, sig: str, mutated: dict):
        fails = reconcile(mutated, expected, facts)
        ok = any(sig in f for f in fails)
        results.append((name, ok, f"{sig} {'raised' if ok else 'NOT raised'}; first: {fails[0][:110] if fails else 'none'}"))

    # baseline sanity: unmutated inventory reconciles
    base_fails = reconcile(inventory, expected, facts)
    results.append(("X00 unmutated inventory reconciles", not base_fails,
                    f"{len(base_fails)} failures" + (f": {base_fails[0][:100]}" if base_fails else "")))

    can = next(rid for rid, e in expected.items() if e["application"] == "canonical_team_backend" and rid.startswith("CAN-GET-"))
    std = next(rid for rid, e in expected.items() if rid.startswith("STD-"))
    disease_rid = next(rid for rid, e in expected.items() if e["path"] == "/api/v1/disease/predict")

    # X01 invented route from real fragments (/api/v1 + health + coverage all
    # occur in real source; the composed route does NOT exist as a registration)
    m = copy.deepcopy(inventory)
    m["routes"].append({
        "route_id": "CAN-GET-/api/v1/health/coverage", "application": "canonical_team_backend",
        "entrypoint_file": "api/app.py", "method": "GET", "path": "/api/v1/health/coverage",
        "path_literal_in_source": "/api/v1/health/coverage", "status": "IMPLEMENTED_AT_R12",
        "canonical_mounted": True, "api_version": "canonical FastAPI app version 1.2.4, prefix /api/v1",
        "registration": {"mechanism": MECH_DECORATOR, "decorator_line": 446, "handler_symbol": "health", "router_prefix": None},
    })
    expect("X01 invented route (real fragments)", SIG_ROUTE_NOT_IN_EXTRACTION, m)

    # X02 wrong method
    expect("X02 incorrect HTTP method", SIG_METHOD_MISMATCH,
           _mutate(inventory, can, lambda r: r.__setitem__("method", "PUT")))
    # X03 wrong handler
    expect("X03 incorrect handler", SIG_HANDLER_MISMATCH,
           _mutate(inventory, can, lambda r: r["registration"].__setitem__("handler_symbol", "definitely_not_the_handler")))
    # X04 wrong router prefix
    expect("X04 incorrect router prefix", SIG_PREFIX_MISMATCH,
           _mutate(inventory, can, lambda r: r["registration"].__setitem__("router_prefix", "/wrong-prefix")))
    # X05 wrong mounting relationship
    expect("X05 incorrect mounting relationship", SIG_MOUNT_MISMATCH,
           _mutate(inventory, can, lambda r: r.__setitem__("canonical_mounted", False)))
    # X06 standalone falsely canonical
    expect("X06 standalone classified as canonical", SIG_APP_MISMATCH,
           _mutate(inventory, std, lambda r: r.__setitem__("application", "canonical_team_backend")))
    # X07 required canonical disease route omitted
    m = copy.deepcopy(inventory)
    m["routes"] = [r for r in m["routes"] if r["route_id"] != disease_rid]
    fails = reconcile(m, expected, facts)
    ok = any(SIG_REQUIRED_DISEASE_MOUNT_MISSING in f for f in fails)
    results.append(("X07 required disease route omitted", ok,
                    f"{SIG_REQUIRED_DISEASE_MOUNT_MISSING} {'raised' if ok else 'NOT raised'}"))
    # X08 unregistered route labeled implemented
    m = copy.deepcopy(inventory)
    m["routes"].append({
        "route_id": "CAN-POST-/api/v1/telemetry/ingest", "application": "canonical_team_backend",
        "entrypoint_file": "api/app.py", "method": "POST", "path": "/api/v1/telemetry/ingest",
        "path_literal_in_source": "/api/v1/telemetry/ingest", "status": "IMPLEMENTED_AT_R12",
        "canonical_mounted": True, "api_version": "canonical FastAPI app version 1.2.4, prefix /api/v1",
        "registration": {"mechanism": MECH_DECORATOR, "decorator_line": 1, "handler_symbol": "ingest", "router_prefix": None},
    })
    expect("X08 unregistered route labeled implemented", SIG_ROUTE_NOT_IN_EXTRACTION, m)
    # X09 actual route missing from inventory
    m = copy.deepcopy(inventory)
    m["routes"] = [r for r in m["routes"] if r["route_id"] != can]
    expect("X09 actual route missing from inventory", SIG_EXTRACTION_ROUTE_UNACCOUNTED, m)
    # X10 version mismatch
    expect("X10 application version mismatch", SIG_APIVERSION_MISMATCH,
           _mutate(inventory, can, lambda r: r.__setitem__("api_version", "canonical FastAPI app version 9.9.9, prefix /api/v1")))
    # X11 facts-level: whitelist tamper (in-memory facts only)
    bad_facts = dict(facts)
    bad_facts["whitelist"] = {"/api/v1/models"}
    fails = reconcile(inventory, expected, bad_facts)
    ok = any(SIG_DISEASE_WHITELIST_MISMATCH in f for f in fails)
    results.append(("X11 disease whitelist tamper (facts)", ok,
                    f"{SIG_DISEASE_WHITELIST_MISMATCH} {'raised' if ok else 'NOT raised'}"))
    return results


def main(argv: list[str]) -> int:
    if len(argv) < 3:
        print(__doc__, file=sys.stderr)
        return 2
    a4 = Path(argv[1]).resolve()
    backend = Path(argv[2]).resolve()
    inventory = json.loads((a4 / "interface-inventory.json").read_text())
    facts = parse_backend_facts(backend)
    extraction = run_extraction(backend)
    expected = derive_expected(extraction, facts)

    unresolved = []
    for f in extraction["files"]:
        for finding in f.get("dynamic_registration_findings", []):
            unresolved.append(f"{f['file']}: {json.dumps(finding)[:160]}")

    fails = reconcile(inventory, expected, facts)
    ctl = controls(inventory, expected, facts)
    ctl_fail = [c for c in ctl if not c[1]]

    print(f"route registration reconciliation: extracted={sum(len(f['routes']) for f in extraction['files'])} "
          f"expected_derived={len(expected)} inventory_routes={len(inventory['routes'])}")
    print(f"reconciliation failures: {len(fails)}")
    for f in fails[:20]:
        print(f"  FAIL: {f}")
    print(f"disease whitelist (source-derived): {sorted(facts['whitelist'] or [])}")
    print(f"copy mechanism present: {facts['copy_mechanism']}; disease app mounted: {facts['disease_app_mounted']}; "
          f"Rule5 handler: {facts['rule5_handler']}; team_core marker: {facts['team_core_marker']}; "
          f"versions: canonical={facts['canonical_version']} standalone={facts['standalone_version']}")
    if unresolved:
        print(f"unresolved dynamic constructs (recorded, not guessed): {len(unresolved)}")
        for u in unresolved[:5]:
            print(f"  NOTE: {u}")
    print(f"registration controls: {sum(1 for c in ctl if c[1])}/{len(ctl)} passed")
    for name, ok, detail in ctl:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name} — {detail}")
    total_fail = len(fails) + len(ctl_fail)
    print(f"route registration: failures={len(fails)} control_failures={len(ctl_fail)} "
          f"unresolved_constructs={len(unresolved)}")
    return 1 if total_fail else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
