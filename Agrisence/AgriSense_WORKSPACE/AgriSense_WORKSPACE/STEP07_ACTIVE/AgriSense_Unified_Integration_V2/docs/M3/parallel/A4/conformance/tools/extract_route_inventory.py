#!/usr/bin/env python3
"""A4-01 static route/schema extraction tool (lane-local, stdlib only).

Parses FastAPI source files with the Python `ast` module and emits a raw,
machine-readable extraction used to build the A4 interface inventory.

This tool performs STATIC discovery only. It does not import, start, or
contact the backend, and it does not fabricate OpenAPI output. Dynamically
registered routes (e.g. route objects appended from another app) are
detected structurally and reported as `dynamic_registration` findings that
require explicit manual reconciliation.

Usage:
    python3 extract_route_inventory.py <backend_root> <output_json>

Exit codes: 0 = extraction completed, 2 = parse/input error.
"""
from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

HTTP_METHODS = {"get", "post", "put", "patch", "delete", "head", "options"}


def _unparse(node: ast.AST | None) -> str | None:
    if node is None:
        return None
    try:
        return ast.unparse(node)
    except Exception:  # pragma: no cover - defensive
        return "<unparseable>"


def _const_str(node: ast.AST | None):
    """Best-effort extraction of a literal string value."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def _decorator_path_and_method(dec: ast.AST):
    """Return (object_name, http_method, path_literal, kwargs_dict, func_expr) for
    a route decorator call, or None if the decorator is not a route decorator."""
    if not isinstance(dec, ast.Call):
        return None
    func = dec.func
    if not isinstance(func, ast.Attribute) or func.attr.lower() not in HTTP_METHODS:
        return None
    obj = func.value
    if not isinstance(obj, ast.Name):
        return None
    path = _const_str(dec.args[0]) if dec.args else None
    kwargs = {}
    for kw in dec.keywords:
        if kw.arg is not None:
            kwargs[kw.arg] = _unparse(kw.value)
    return obj.id, func.attr.lower(), path, kwargs, dec


def _arg_info(arg: ast.arg) -> dict:
    return {
        "name": arg.arg,
        "annotation": _unparse(arg.annotation),
    }


def _collect_exception_codes(fn: ast.AST) -> list[int]:
    """Collect HTTPException status_code literals raised inside a function."""
    codes = []
    for node in ast.walk(fn):
        if isinstance(node, ast.Call):
            f = node.func
            name = None
            if isinstance(f, ast.Name):
                name = f.id
            elif isinstance(f, ast.Attribute):
                name = f.attr
            if name == "HTTPException":
                sc = None
                for kw in node.keywords:
                    if kw.arg == "status_code":
                        sc = kw.value
                if sc is None and node.args:
                    sc = node.args[0]
                if isinstance(sc, ast.Constant) and isinstance(sc.value, int):
                    codes.append(sc.value)
    return sorted(set(codes))


def _collect_body_param_kinds(fn: ast.AST) -> dict:
    """Detect Body(...)/Form(...)/File(...) usage in handler signatures/bodies."""
    kinds = {"Body": [], "Form": [], "File": [], "Query": []}
    for node in ast.walk(fn):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in kinds:
                kinds[node.func.id].append(_unparse(node))
    return {k: v for k, v in kinds.items() if v}


def _docstring_first_line(fn: ast.AST) -> str | None:
    ds = ast.get_docstring(fn)
    if not ds:
        return None
    return ds.strip().splitlines()[0]


def _extract_pydantic_models(tree: ast.Module) -> list[dict]:
    models = []
    for node in tree.body:
        if not isinstance(node, ast.ClassDef):
            continue
        bases = [_unparse(b) for b in node.bases]
        if not any(b and "BaseModel" in b for b in bases):
            continue
        fields = []
        validators = []
        for item in node.body:
            if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                fields.append({
                    "name": item.target.id,
                    "annotation": _unparse(item.annotation),
                    "default": _unparse(item.value),
                    "line": item.lineno,
                })
            elif isinstance(item, ast.FunctionDef):
                decs = [_unparse(d) for d in item.decorator_list]
                if any("validator" in (d or "") for d in decs):
                    validators.append({"name": item.name, "decorators": decs, "line": item.lineno})
        models.append({
            "class": node.name,
            "bases": bases,
            "line": node.lineno,
            "fields": fields,
            "validators": validators,
            "docstring_first_line": _docstring_first_line(node),
        })
    return models


def extract_file(path: Path) -> dict:
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(path))
    result = {
        "file": str(path),
        "lines": len(source.splitlines()),
        "api_router_prefixes": [],
        "routes": [],
        "include_router_calls": [],
        "dynamic_registration_findings": [],
        "exception_handlers": [],
        "pydantic_models": _extract_pydantic_models(tree),
    }

    # APIRouter(...) constructor assignments (prefix/tags)
    router_prefixes = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
            f = node.value.func
            fname = None
            if isinstance(f, ast.Name):
                fname = f.id
            elif isinstance(f, ast.Attribute):
                fname = f.attr
            if fname == "APIRouter":
                kwargs = {kw.arg: _unparse(kw.value) for kw in node.value.keywords if kw.arg}
                for tgt in node.targets:
                    if isinstance(tgt, ast.Name):
                        router_prefixes[tgt.id] = kwargs
                        result["api_router_prefixes"].append({"var": tgt.id, "kwargs": kwargs, "line": node.lineno})

    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for dec in node.decorator_list:
            info = _decorator_path_and_method(dec)
            if info is None:
                continue
            obj_id, method, route_path, kwargs, _ = info
            prefix = ""
            if obj_id in router_prefixes:
                prefix = router_prefixes[obj_id].get("prefix", "") or ""
                prefix = prefix.strip('"\'')
            full_path = None
            if route_path is not None:
                full_path = (prefix.rstrip("/") + "/" + route_path.lstrip("/")) if prefix else route_path
            result["routes"].append({
                "handler": node.name,
                "kind": "async" if isinstance(node, ast.AsyncFunctionDef) else "sync",
                "decorator_object": obj_id,
                "method": method.upper(),
                "path_literal": route_path,
                "router_prefix": prefix or None,
                "full_path_static": full_path,
                "line": node.lineno,
                "decorator_kwargs": kwargs,
                "params": [_arg_info(a) for a in node.args.args if a.arg != "self"],
                "body_param_kinds": _collect_body_param_kinds(node),
                "raises_http_status_codes": _collect_exception_codes(node),
                "docstring_first_line": _docstring_first_line(node),
            })

    # include_router(...) calls
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            f = node.func
            if isinstance(f, ast.Attribute) and f.attr == "include_router":
                result["include_router_calls"].append({
                    "line": node.lineno,
                    "args": [_unparse(a) for a in node.args],
                    "kwargs": {kw.arg: _unparse(kw.value) for kw in node.keywords if kw.arg},
                })

    # exception_handler registrations
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            f = node.func
            if isinstance(f, ast.Attribute) and f.attr == "exception_handler":
                result["exception_handlers"].append({
                    "line": node.lineno,
                    "args": [_unparse(a) for a in node.args],
                })

    # Dynamic registration: look for `X.router.routes.append(...)` / literal path sets
    # feeding membership filters (e.g. _DISEASE_ROUTES).
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for tgt in node.targets:
                if isinstance(tgt, ast.Name) and tgt.id.isupper() or (
                    isinstance(tgt, ast.Name) and tgt.id.startswith("_") and tgt.id.isupper()
                ):
                    if isinstance(node.value, (ast.Set, ast.Tuple, ast.List, ast.Dict)):
                        items = []
                        for el in getattr(node.value, "elts", getattr(node.value, "keys", [])):
                            s = _const_str(el)
                            if s is not None:
                                items.append(s)
                        if items:
                            result["dynamic_registration_findings"].append({
                                "kind": "literal_path_set",
                                "var": tgt.id,
                                "paths": items,
                                "line": node.lineno,
                            })
        if isinstance(node, ast.Call):
            f = node.func
            if isinstance(f, ast.Attribute) and f.attr == "append":
                base = _unparse(f.value) or ""
                if "routes" in base:
                    result["dynamic_registration_findings"].append({
                        "kind": "routes_append",
                        "target": base,
                        "arg": _unparse(node) if node.args else None,
                        "line": node.lineno,
                    })
    return result


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    backend_root = Path(argv[1])
    out_path = Path(argv[2])
    targets = [
        backend_root / "api" / "app.py",
        backend_root / "api" / "unified_workflow.py",
        backend_root / "agrisense" / "api.py",
    ]
    extraction = {"tool": "extract_route_inventory.py", "backend_root": str(backend_root), "files": []}
    for t in targets:
        if not t.exists():
            print(f"MISSING_TARGET: {t}", file=sys.stderr)
            return 2
        extraction["files"].append(extract_file(t))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(extraction, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    total = sum(len(f["routes"]) for f in extraction["files"])
    print(f"OK files={len(extraction['files'])} decorated_routes={total} -> {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
