# P2 CP01 Recovery / Continuation

## Resume point

Continue CP01 in the P2 owned directory only. Backend base is pinned to `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`; A4 final ref `40ed0c3f1f4e78f7914dbf7fd4ad4ca44febe2d9` is read-only. The active Arena branch is `arena/62c0e77d-agrisence` at `d62fd8313f1ff9d566c381ac1e784a943cdc9d33`; do not switch branches or publish this branch. Authenticated readback confirms the designated target `refs/heads/parallel/p2-flutter-handoff` exists at the exact pinned base commit. No CP01 commit or remote write has been made.

## Facts to preserve

- Current crop catalog: 20 profile records, 18 enabled, two archived/disabled (`wheat`, `maize`); 9 enabled entries support greenhouse. Catalog records are research-backed/unverified. Catalog eligibility is distinct from model pipeline availability.
- Climate pipelines are enabled for tomato and cucumber only. Tomato and cucumber climate contracts require their configured pipeline; unknown crops or missing artifacts fail closed. Climate needs 6 timestamped samples at 5-minute cadence, 10 model features, and a 10-minute horizon.
- Disease registry has cucumber v1 and tomato v1. Both are development/research use only; cucumber awaits external validation, tomato is validation-blocked. Rule 5 is optional, bounded, advisory guidance—not diagnosis, treatment, or actuation.
- Pre-planting Rule 1/2 journeys do not actuate. Rule 3 (greenhouse ventilation) and Rule 4 (irrigation) are independent branches when applicable. Rule 4 is not a dependency of disease guidance. Rule 5 remains optional and confidence-bounded. Do not allow open-field journeys to expose greenhouse ventilation.
- Ventilation Window A and Window B remain independent resources. A request for a position is not evidence of physical position. Hardware is not commissioned; simulation lifecycle routes are not farmer controls.
- BH1750 lux is not `Iglob` or verified PPFD; do not substitute it without validated conversion. One indoor BME280 does not supply simultaneous outdoor data. Flow counts need calibration; two float switches provide discrete states only, not tank percentage. Never fabricate sensor conversions or missing fields.
- Internal trusted-adapter token is not a public authentication/JWT lifecycle. Farm/plot values select scope; they do not establish authenticated tenants or authorization.
- A4 Flutter is `STATIC_INVENTORY_ONLY`, not an accepted running client. Its 35/0/0 record belongs to its strict campaign and does not prove Flutter interoperability.

## Safe runtime artifacts

A temporary venv and isolated ASGI artifacts were created outside the repository:

- Venv: `/tmp/agrisense-p2-cp01-venv/`
- Scratch: `/tmp/agrisense-p2-cp01-runtime-final.4WcOMh/`
- Original OpenAPI extraction: `OPENAPI_CURRENT.json`; byte-identical copy under the P2 root: `contracts/openapi-current.json` (106,799 bytes; SHA-256 `8c86923bf41a9c2d5d220ca948dafe1fb1dc46c963aa5a8faeda5089df431cf8`).
- Sanitized run record: `runtime-extraction.json`
- SQLite isolation: `isolation.sqlite3`

The original /tmp files, venv, and database are temporary and not guaranteed to persist; the copied OpenAPI file under the P2 root is durable. The captured environment used Python 3.11.2, FastAPI 0.168.0, Starlette 1.10.0, Pydantic 2.14.4, httpx 0.29.0, python-multipart 0.0.34 and Pillow 13.0.0; NumPy, Torch and Uvicorn were not installed. Starlette emitted an httpx/TestClient deprecation warning. Do not treat this as deployed runtime parity.

If a fresh verification is needed, first verify exact source tree and create a new temporary database/broker isolation. Use only safe read-only GETs and malformed/negative validation controls that are rejected before handler side effects. Do not call unsafe write/delete/reset/reload/override/transition/actuator routes, disable security, or use any simulator mutation. Do not repeat tests that initialize or persist state without an explicit safe review. Never start a live backend merely to get an OpenAPI document.

## Completion protocol

1. Review `STATUS.md`, `manifests/`, `compatibility/`, `contracts/`, `journeys/`, `gaps/`, and `evidence/`.
2. The full OpenAPI document has already been copied beneath this P2 directory and byte-count/SHA-256 checked. Revalidate the manifest after any edits; do not substitute a live or Central document.
3. Preserve the route reconciliation: 57 registered method/path routes = 56 OpenAPI-visible operations plus hidden legacy `GET /health`; the visible set matches exactly.
4. Validate the artifact manifest against only files beneath the P2 owned root. Do not stage by directory wildcard or stage outside that root.
5. Finish at CP01 review. Keep both acceptance booleans false. Do not publish a local Arena branch, force-push, create another remote ref, merge, or open a PR. Any permitted publication is only a normal fast-forward to the exact P2 publication ref and requires checking the current branch/status first.

## Non-destructive rule

Do not reset, clean, rebase, delete, move, or overwrite unexpected repository state. If the branch, source base, destination ref, or working-tree ownership differs from this record, stop and report the mismatch before making changes.
