# A4 Flutter Package — External Flutter Interoperability Checklist

**Status: PENDING — not executable by A4.** The external Flutter team's project source is not present
in the verified backend tree, and A4 is forbidden from writing Dart code or a duplicate Flutter
project. This checklist defines what must actually happen before any "Flutter interoperability"
claim. Every item is currently `NOT_TESTED` at baseline R12 `d57dfd05…`.

## A. Contract consumption (backend → client team)

- [ ] Flutter team receives this package at a **frozen accepted version** (not this draft) from
      Central Integration, with the accepted backend release manifest and exact SHA.
- [ ] `endpoints/flutter-endpoint-inventory.json` reconciled against the **actual generated OpenAPI**
      of the accepted backend (A4 inventory is `STATIC_INVENTORY_ONLY`; no OpenAPI was fabricated).
- [ ] Schemas in `schemas/` re-derived or replaced by the accepted OpenAPI schemas; any diff reviewed
      (field renames/semantics changes are breaking → version/adapter, never client heuristics).
- [ ] Fixtures in `fixtures/` regenerated from accepted source; `EXPECTED_OUTCOMES.json` re-authored
      independently; offline conformance re-run green.

## B. Actual client builds & tests (external team obligation)

- [ ] Real Flutter app builds against the accepted contracts (pubspec/toolchain recorded).
- [ ] Widget/integration tests exercising J1–J6 happy paths against an isolated staging backend
      (lane-owned DB, no hardware).
- [ ] Negative-path tests against `fixtures/negative/` expectations: 422/403/404/409/503/500/202
      classes rendered distinctly (no collapse into success or generic "unavailable").
- [ ] Degraded-branch tests: missing optional image (monitoring_partial_without_image), disease
      unavailable, ventilation service_unavailable vs internal_error — independent branches stay valid.
- [ ] Scope tests: omission vs null vs blank (rejected), scope conflict rejection, cross-scope
      buffer isolation in UI.
- [ ] State-mapping tests: requested/desired/authorized/acknowledged/running_or_moving/confirmed/
      failed/unknown rendered per `state-mapping.md`; pump command ≠ delivered water; servo command
      ≠ confirmed position; JPEG receipt ≠ inference.
- [ ] Retry-safety tests per `error-retry-guidance.md` (event_id idempotency; no blind retry of
      readings/cycle; 202 handling).
- [ ] No client-side scientific/unit recomputation (static analysis or review gate).
- [ ] CORS: staging origins explicitly configured via `AGRISENSE_CORS_ORIGINS`; no wildcard;
      credentials disabled.
- [ ] Base URL configuration via environment/app-config placeholders; no hardcoded production hosts;
      no credentials in the repo.

## C. Staging & security prerequisites (owner/Central decisions)

- [ ] Approved staging deployment mode exists (R12 has no production auth/tenancy — G01 pending);
      test accounts/provisioning decided by owner, secrets outside repo.
- [ ] Trusted-adapter token provisioning path decided for confirmed-dose/state endpoints if the
      Flutter app must exercise them (currently internal-adapter only).
- [ ] Hardware remains disabled/uncommissioned: `actuation_enabled=false`, `esp32_connected=false`;
      no physical operation is authorized by any client work.

## D. Evidence obligations before any interop claim

- [ ] Exact tested executable SHA + client build SHA + environment recorded.
- [ ] Raw test logs, counts, exit codes preserved (no fabricated results).
- [ ] Independent review of the interop evidence by the central coordinator.
- [ ] Only then may `ACTUAL_FLUTTER_INTEROPERABILITY` move from `PENDING` to a verified claim.

**A4 assertion:** `ACTUAL_FLUTTER_INTEROPERABILITY = PENDING (external client source/builds not available; no Dart code written by A4).`
