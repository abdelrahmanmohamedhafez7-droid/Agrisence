#!/usr/bin/env python3
"""Reproducible bounded CP01-R4 runtime probe for AgriSense AI P2 Flutter handoff.

Safety invariants:
- Sets AGRISENSE_DB_PATH to a fresh isolated scratch SQLite database BEFORE importing api.app.
- Unsets AGRISENSE_TRUSTED_ADAPTER_TOKEN so internal trusted-adapter routes fail closed.
- Uses in-process FastAPI TestClient only (no live server, no public port, no external network).
- Executes ONLY the 8 approved safe read-only GET probes and 1 validation-only negative POST.
- Never modifies repository source, config, or preserved CP01 evidence/OpenAPI files.
"""
from __future__ import annotations

import argparse
from contextlib import redirect_stderr
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import io
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import warnings

EXPECTED_BASE_COMMIT = "ad0ee98dfd76346f7e0e341b0558d8a023cf08d3"
EXPECTED_BASE_TREE = "2857740bc8733b6db5336f855138c854a476c451"
EXPECTED_CP01_ENTRY = "89832b6a0c685fc0198ac3f81f751c877b470bd2"
EXPECTED_OPENAPI_SHA256 = "8c86923bf41a9c2d5d220ca948dafe1fb1dc46c963aa5a8faeda5089df431cf8"

PINNED_SOURCE_BLOBS = {
    "api/app.py": "3f06c080619ecc19c8b9220e908daebf52ed6cb3",
    "api/unified_workflow.py": "448f4a6886b82eeddbf38cc2b6f895c36f25c849",
    "agrisense/api.py": "e9c8084498353f2f21e910a047a6fd201c714136",
}

SAFE_GET_PATHS = [
    "/api/v1/health",
    "/api/v1/iot/status",
    "/api/v1/iot/contracts",
    "/api/v1/providers",
    "/api/v1/profiles/crops",
    "/api/v1/models/registry",
    "/api/v1/workflow/plan",
    "/api/v1/integration/status",
]

NEGATIVE_WORKFLOW_REQUEST = {
    "environment": "open_field",
    "scenario": "recommend_crop",
    "not_a_workflow_field": True,
}

TRACKED_PACKAGES = [
    "fastapi",
    "starlette",
    "pydantic",
    "httpx",
    "python-multipart",
    "Pillow",
    "pytest",
    "numpy",
    "torch",
    "uvicorn",
    "pandas",
    "catboost",
    "xgboost",
    "lightgbm",
    "tensorflow",
    "rfc8785",
    "jsonschema",
    "openapi-spec-validator",
]


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _git(repo_root: Path, *args: str) -> str:
    return subprocess.check_output(
        ["git", *args],
        cwd=str(repo_root),
        text=True,
        stderr=subprocess.STDOUT,
    ).strip()


def _pkg_version(name: str) -> str:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return "NOT_INSTALLED"


def _git_blob_sha(path: Path) -> str:
    data = path.read_bytes()
    header = f"blob {len(data)}\0".encode("utf-8")
    return hashlib.sha1(header + data).hexdigest()


def run_probe(
    *,
    p2_root: Path,
    output_dir: Path | None = None,
    keep_scratch: bool = False,
) -> dict:
    repo_root = Path(_git(p2_root, "rev-parse", "--show-toplevel"))
    backend_root = (
        repo_root
        / "Agrisence"
        / "AgriSense_WORKSPACE"
        / "AgriSense_WORKSPACE"
        / "STEP07_ACTIVE"
        / "AgriSense_Unified_Integration_V2"
    )
    if not (backend_root / "api" / "app.py").is_file():
        raise RuntimeError(f"Backend root missing api/app.py: {backend_root}")

    git_head = _git(repo_root, "rev-parse", "HEAD")
    git_tree = _git(repo_root, "rev-parse", "HEAD^{tree}")
    base_tree_actual = _git(repo_root, "rev-parse", f"{EXPECTED_BASE_COMMIT}^{{tree}}")
    if base_tree_actual != EXPECTED_BASE_TREE:
        raise RuntimeError(
            f"Pinned base tree mismatch: expected {EXPECTED_BASE_TREE}, got {base_tree_actual}"
        )

    source_identity_checks = {}
    for rel, expected_blob in PINNED_SOURCE_BLOBS.items():
        file_path = backend_root / rel
        actual_blob = _git_blob_sha(file_path)
        source_identity_checks[rel] = {
            "expected_git_blob": expected_blob,
            "actual_git_blob": actual_blob,
            "matched": actual_blob == expected_blob,
            "sha256": _sha256_bytes(file_path.read_bytes()),
            "bytes": file_path.stat().st_size,
        }
        if actual_blob != expected_blob:
            raise RuntimeError(f"Source blob mismatch for {rel}: {actual_blob} != {expected_blob}")

    preserved_openapi_path = p2_root / "contracts" / "openapi-current.json"
    preserved_openapi_bytes = preserved_openapi_path.read_bytes()
    preserved_openapi_sha256 = _sha256_bytes(preserved_openapi_bytes)
    if preserved_openapi_sha256 != EXPECTED_OPENAPI_SHA256:
        raise RuntimeError(
            f"Preserved OpenAPI SHA-256 mismatch: {preserved_openapi_sha256} != {EXPECTED_OPENAPI_SHA256}"
        )
    preserved_openapi_obj = json.loads(preserved_openapi_bytes.decode("utf-8"))

    packages = {pkg: _pkg_version(pkg) for pkg in TRACKED_PACKAGES}
    dependency_parity = (
        packages["numpy"] != "NOT_INSTALLED"
        and packages["torch"] != "NOT_INSTALLED"
        and packages["uvicorn"] != "NOT_INSTALLED"
        and sys.version_info[:2] >= (3, 12)
    )

    scratch_dir = Path(tempfile.mkdtemp(prefix="agrisense-p2-cp01-r4-"))
    db_path = scratch_dir / "isolation.sqlite3"

    try:
        # Guard startup environment BEFORE importing api.app.
        os.environ["AGRISENSE_DB_PATH"] = str(db_path)
        os.environ["AGRISENSE_IRRIGATION_TZ"] = "UTC"
        os.environ["AGRISENSE_CORS_ORIGINS"] = ""
        os.environ["AGRISENSE_TORCH_THREADS"] = "1"
        os.environ.pop("AGRISENSE_TRUSTED_ADAPTER_TOKEN", None)

        if str(backend_root) not in sys.path:
            sys.path.insert(0, str(backend_root))

        import api.app as api_module
        from fastapi.routing import APIRoute

        actual_db_path = Path(api_module.store.db_path).resolve()
        db_isolated = actual_db_path.is_relative_to(scratch_dir.resolve())
        if not db_isolated:
            raise RuntimeError(f"Database path escaped scratch dir: {actual_db_path}")

        iot_initial = api_module.iot_adapter.status()
        if iot_initial.get("mode") != "disabled" or iot_initial.get("connected") is not False or iot_initial.get("actuation_enabled") is not False:
            raise RuntimeError(f"Unexpected initial IoT state: {iot_initial}")
        if api_module.models_loaded is not False:
            raise RuntimeError("Expected models_loaded=False on bounded import")
        if len(api_module.buffer) != 0 or len(api_module._buffers) != 0:
            raise RuntimeError("Expected empty climate buffers on clean import")

        fresh_openapi = api_module.app.openapi()
        fresh_openapi_serialized = json.dumps(
            fresh_openapi, sort_keys=True, ensure_ascii=False, indent=2
        ) + "\n"
        fresh_openapi_bytes = fresh_openapi_serialized.encode("utf-8")
        fresh_openapi_sha256 = _sha256_bytes(fresh_openapi_bytes)

        def _expand_routes(routes_list, prefix: str = ""):
            main_count = 0
            included_count = 0
            expanded = []
            for route in routes_list:
                if isinstance(route, APIRoute):
                    if not prefix:
                        main_count += 1
                    else:
                        included_count += 1
                    methods = sorted(m for m in (route.methods or set()) if m not in ("HEAD", "OPTIONS"))
                    full_path = route.path if not prefix or route.path.startswith(prefix) else f"{prefix}{route.path}"
                    for method in methods:
                        expanded.append(
                            {
                                "method": method,
                                "path": full_path,
                                "include_in_schema": bool(route.include_in_schema),
                                "handler_module": route.endpoint.__module__,
                                "handler": route.endpoint.__name__,
                            }
                        )
                elif hasattr(route, "original_router") and hasattr(route.original_router, "routes"):
                    ctx_prefix = getattr(getattr(route, "include_context", None), "prefix", "") or ""
                    sub_expanded, _, _ = _expand_routes(route.original_router.routes, prefix=f"{prefix}{ctx_prefix}" or route.original_router.prefix)
                    included_count += len(sub_expanded)
                    expanded.extend(sub_expanded)
            return expanded, main_count, included_count

        registered_routes, main_apiroute_objects, included_router_ops = _expand_routes(api_module.app.routes)
        registered_routes.sort(key=lambda r: (r["path"], r["method"]))

        visible_routes = {(r["method"], r["path"]) for r in registered_routes if r["include_in_schema"]}
        hidden_routes = [r for r in registered_routes if not r["include_in_schema"]]

        openapi_ops = {
            (method.upper(), path)
            for path, path_item in fresh_openapi.get("paths", {}).items()
            for method in path_item.keys()
            if method.lower() in {"get", "post", "put", "delete", "patch", "options", "head"}
        }
        preserved_ops = {
            (method.upper(), path)
            for path, path_item in preserved_openapi_obj.get("paths", {}).items()
            for method in path_item.keys()
            if method.lower() in {"get", "post", "put", "delete", "patch", "options", "head"}
        }

        if visible_routes != openapi_ops:
            raise RuntimeError(f"Visible route mismatch: {visible_routes ^ openapi_ops}")
        if openapi_ops != preserved_ops:
            raise RuntimeError(f"OpenAPI operation mismatch vs preserved CP01: {openapi_ops ^ preserved_ops}")

        captured_warnings = []
        requests_log = []
        stderr_buf = io.StringIO()
        with warnings.catch_warnings(record=True) as caught, redirect_stderr(stderr_buf):
            warnings.simplefilter("always")
            from fastapi.testclient import TestClient
            client = TestClient(api_module.app)
            for path in SAFE_GET_PATHS:
                resp = client.get(path)
                body = resp.json()
                requests_log.append(
                    {
                        "method": "GET",
                        "path": path,
                        "request": None,
                        "status": resp.status_code,
                        "content_type": resp.headers.get("content-type", ""),
                        "response": body,
                        "expected_status": 200,
                        "assertion_passed": resp.status_code == 200,
                    }
                )
                if resp.status_code != 200:
                    raise RuntimeError(f"Safe GET {path} returned {resp.status_code}")

            buf_before = len(api_module.buffer)
            neg_resp = client.post("/api/v1/workflow/evaluate", json=NEGATIVE_WORKFLOW_REQUEST)
            buf_after = len(api_module.buffer)
            neg_body = neg_resp.json()
            neg_passed = (
                neg_resp.status_code == 422
                and isinstance(neg_body.get("detail"), list)
                and len(neg_body["detail"]) >= 1
                and neg_body["detail"][0].get("type") == "extra_forbidden"
                and buf_before == 0
                and buf_after == 0
                and len(api_module._buffers) == 0
            )
            requests_log.append(
                {
                    "method": "POST",
                    "path": "/api/v1/workflow/evaluate",
                    "request": NEGATIVE_WORKFLOW_REQUEST,
                    "status": neg_resp.status_code,
                    "content_type": neg_resp.headers.get("content-type", ""),
                    "response": neg_body,
                    "expected_status": 422,
                    "assertion_passed": neg_passed,
                    "negative_control": "extra forbidden WorkflowRequest field rejected at request validation before handler; no evaluation/mutation expected",
                    "buffered_readings_before": buf_before,
                    "buffered_readings_after": buf_after,
                }
            )
            if not neg_passed:
                raise RuntimeError(f"Negative workflow validation failed: {neg_resp.status_code} {neg_body}")

            for w in caught:
                captured_warnings.append(
                    {
                        "category": w.category.__name__,
                        "message": str(w.message),
                    }
                )

        # Verify OpenAPI structural & byte-level compatibility with preserved CP01
        preserved_schemas = preserved_openapi_obj.get("components", {}).get("schemas", {})
        fresh_schemas = fresh_openapi.get("components", {}).get("schemas", {})
        openapi_comparison = {
            "preserved_path": "contracts/openapi-current.json",
            "preserved_bytes": len(preserved_openapi_bytes),
            "preserved_sha256": preserved_openapi_sha256,
            "fresh_canonical_bytes": len(fresh_openapi_bytes),
            "fresh_canonical_sha256": fresh_openapi_sha256,
            "byte_identical_canonical_json": fresh_openapi_bytes == preserved_openapi_bytes,
            "parsed_object_equal": fresh_openapi == preserved_openapi_obj,
            "preserved_paths": len(preserved_openapi_obj.get("paths", {})),
            "fresh_paths": len(fresh_openapi.get("paths", {})),
            "preserved_operations": len(preserved_ops),
            "fresh_operations": len(openapi_ops),
            "preserved_schemas": len(preserved_schemas),
            "fresh_schemas": len(fresh_schemas),
            "schema_names_equal": sorted(preserved_schemas.keys()) == sorted(fresh_schemas.keys()),
        }

        method_counts: dict[str, int] = {}
        for m, _ in sorted(openapi_ops):
            method_counts[m] = method_counts.get(m, 0) + 1

        report = {
            "probe_id": "P2-CP01-R4-runtime-probe",
            "captured_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "execution_kind": "in_process_asgi_testclient_not_live_network",
            "git_context": {
                "process_time_head": git_head,
                "process_time_tree": git_tree,
                "pinned_backend_base": EXPECTED_BASE_COMMIT,
                "pinned_backend_tree": EXPECTED_BASE_TREE,
                "expected_cp01_entry": EXPECTED_CP01_ENTRY,
            },
            "source_module": str((backend_root / "api" / "app.py").relative_to(repo_root)),
            "source_identity_checks": source_identity_checks,
            "environment": {
                "python_executable": sys.executable,
                "python_version": platform.python_version(),
                "platform": platform.platform(),
                "dependency_parity_with_target_requirements": dependency_parity,
                "dependency_parity_note": (
                    "Supplementary bounded Python 3.11.2 runtime without heavyweight ML/server packages "
                    "(numpy, torch, uvicorn, catboost, xgboost, lightgbm, tensorflow are NOT_INSTALLED); "
                    "not dependency parity with requirements.txt / requirements-unified.txt (Python 3.12+)."
                ),
            },
            "packages": packages,
            "isolation": {
                "scratch_dir": str(scratch_dir),
                "db_path": str(actual_db_path),
                "db_under_scratch": db_isolated,
                "db_exists": actual_db_path.exists(),
                "db_bytes": actual_db_path.stat().st_size if actual_db_path.exists() else 0,
                "irrigation_timezone": "UTC",
                "cors_origins": "empty",
                "torch_threads": "1",
                "trusted_adapter_token_configured": False,
                "physical_actuation": "disabled by source; no actuator call",
                "external_network": "not used by ASGI calls; no live server started",
            },
            "startup_guards": {
                "import_status": "SUCCESS",
                "models_loaded": api_module.models_loaded,
                "iot_status": iot_initial,
                "default_buffer_len": len(api_module.buffer),
                "scoped_buffers_count": len(api_module._buffers),
            },
            "runtime_registration": {
                "main_apiroute_objects": main_apiroute_objects,
                "included_workflow_router_operations": included_router_ops,
                "expanded_registered_operations": len(registered_routes),
                "schema_included_registered_operations": len(visible_routes),
                "hidden_registered_operations": len(hidden_routes),
                "hidden_routes": hidden_routes,
            },
            "registered_routes": registered_routes,
            "openapi": {
                "status": "EXTRACTED_AND_COMPARED",
                "version": fresh_openapi.get("openapi"),
                "api_version": fresh_openapi.get("info", {}).get("version"),
                "path_count": len(fresh_openapi.get("paths", {})),
                "operation_count": len(openapi_ops),
                "operations_by_method": method_counts,
                "component_schema_count": len(fresh_schemas),
                "comparison_with_preserved_cp01": openapi_comparison,
            },
            "testclient_status": "SUCCESS",
            "warnings_captured": captured_warnings,
            "requests": requests_log,
            "assertions": {
                "source_blobs_verified": True,
                "db_path_isolated": db_isolated,
                "openapi_parsed_equal_preserved": openapi_comparison["parsed_object_equal"],
                "openapi_byte_identical_canonical": openapi_comparison["byte_identical_canonical_json"],
                "route_reconciliation_57_56_1": (
                    len(registered_routes) == 57
                    and len(visible_routes) == 56
                    and len(hidden_routes) == 1
                ),
                "read_only_gets_all_200": all(r["assertion_passed"] for r in requests_log[:-1]),
                "negative_extra_field_422": neg_passed,
                "buffer_unchanged": buf_before == 0 and buf_after == 0,
            },
        }

        if output_dir is not None:
            output_dir.mkdir(parents=True, exist_ok=True)
            (output_dir / "runtime-extraction.json").write_text(
                json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            (output_dir / "openapi-comparison.json").write_text(
                json.dumps(openapi_comparison, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )

        return report
    finally:
        if not keep_scratch and scratch_dir.exists():
            shutil.rmtree(scratch_dir, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run bounded CP01-R4 P2 runtime probe.")
    parser.add_argument(
        "--p2-root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
        help="Path to P2-flutter directory.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Optional directory to write runtime-extraction.json and openapi-comparison.json.",
    )
    parser.add_argument(
        "--keep-scratch",
        action="store_true",
        help="Keep temporary scratch SQLite directory after probe exits.",
    )
    args = parser.parse_args()

    report = run_probe(
        p2_root=args.p2_root.resolve(),
        output_dir=args.output_dir.resolve() if args.output_dir else None,
        keep_scratch=args.keep_scratch,
    )
    assert all(report["assertions"].values()), f"Assertions failed: {report['assertions']}"
    print(
        json.dumps(
            {
                "status": "PASS",
                "python_version": report["environment"]["python_version"],
                "dependency_parity": report["environment"]["dependency_parity_with_target_requirements"],
                "process_time_head": report["git_context"]["process_time_head"],
                "openapi_paths": report["openapi"]["path_count"],
                "openapi_operations": report["openapi"]["operation_count"],
                "openapi_schemas": report["openapi"]["component_schema_count"],
                "registered_routes": report["runtime_registration"]["expanded_registered_operations"],
                "openapi_byte_identical_preserved": report["openapi"]["comparison_with_preserved_cp01"]["byte_identical_canonical_json"],
                "assertions": report["assertions"],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
