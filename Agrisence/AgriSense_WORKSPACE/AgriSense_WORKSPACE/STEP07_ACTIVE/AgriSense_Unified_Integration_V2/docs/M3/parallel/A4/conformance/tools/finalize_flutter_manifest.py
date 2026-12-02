#!/usr/bin/env python3
"""Finalize PACKAGE_MANIFEST.json for the A4 Flutter integration package.

Computes SHA-256 of every artifact under packages/flutter/ (excluding the
manifest itself), records baseline identity, disposition labels and explicit
limitations. Run AFTER all package files exist; re-run after any regeneration.

Usage: python3 finalize_flutter_manifest.py <backend_root> <a4_dir>
Exit: 0 ok, 2 usage error.
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

BASE = "d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d"


def main(argv):
    if len(argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    a4 = Path(argv[2]).resolve()
    pkg = a4 / "packages" / "flutter"
    artifacts = []
    for p in sorted(pkg.rglob("*")):
        if p.is_file() and p.name != "PACKAGE_MANIFEST.json":
            artifacts.append({
                "path": str(p.relative_to(pkg)),
                "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                "bytes": p.stat().st_size,
            })
    manifest = {
        "package_id": "agrisense-flutter-integration-package",
        "package_version": "0.1.0-a4.draft",
        "disposition": "FLUTTER_PACKAGE_DRAFT (pre-freeze; not production-ready)",
        "lane": "A4",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "baseline_commit": BASE,
        "approved_source_branch": "parallel/integration-preparation",
        "execution_branch": "arena/ab4efc72-agrisence",
        "derived_from": {
            "interface_inventory": "docs/M3/parallel/A4/interface-inventory.json (A4-01, static source discovery)",
            "generator_tools": [
                "conformance/tools/generate_flutter_package.py",
                "conformance/tools/finalize_flutter_manifest.py",
            ],
            "checker": "conformance/check_flutter_fixtures.py",
        },
        "openapi_status": "STATIC_INVENTORY_ONLY",
        "counts": {
            "schemas": sum(1 for a in artifacts if a["path"].startswith("schemas/")),
            "positive_fixtures": sum(1 for a in artifacts if a["path"].startswith("fixtures/positive/")),
            "negative_fixtures": sum(1 for a in artifacts if a["path"].startswith("fixtures/negative/")),
            "documented_internal_fixtures": sum(1 for a in artifacts if a["path"].startswith("fixtures/documented/")),
            "response_mocks": sum(1 for a in artifacts if a["path"].startswith("fixtures/mocks/")),
            "total_artifacts": len(artifacts),
        },
        "status_vocabulary": ["IMPLEMENTED_AT_R12", "REFERENCE_OFFLINE_ONLY", "PLANNED", "BLOCKED", "FIXTURE_ONLY"],
        "limitations": [
            "DRAFT: final contracts freeze only at Central Integration after lane acceptance.",
            "Schemas derived from R12 Pydantic source models; no runtime OpenAPI was generated (no FastAPI in isolated A4 sandbox) and none was fabricated.",
            "All fixtures/mocks are FIXTURE_ONLY offline scenario data; mocks are not captured live responses.",
            "ACTUAL_FLUTTER_INTEROPERABILITY=PENDING (external client source/builds unavailable; no Dart written by A4).",
            "R12 has no user/tenant auth; farm/plot are scope partition keys only (M3-G01 planned).",
            "R13 pending boolean-coercion corrections are NOT part of the R12 contract.",
            "Physical actuation NOT authorized; all simulation surfaces are simulation_only.",
        ],
        "artifacts": artifacts,
    }
    out = pkg / "PACKAGE_MANIFEST.json"
    out.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"OK manifest artifacts={len(artifacts)} counts={json.dumps(manifest['counts'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
