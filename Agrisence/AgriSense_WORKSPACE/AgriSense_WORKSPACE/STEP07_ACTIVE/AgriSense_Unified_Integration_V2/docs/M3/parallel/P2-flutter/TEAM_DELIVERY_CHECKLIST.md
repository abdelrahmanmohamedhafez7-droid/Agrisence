# Team delivery checklist — AgriSense Flutter application

**Package:** AgriSense Flutter team handoff package `0.1.0` (`DEVELOPMENT_INTERFACE_HANDOFF_CANDIDATE`).
**Applies to:** the external Flutter team delivering the AgriSense application against this package.
**How to use:** every line is a checkable item. Tick it, name the artifact that proves it, and make the artifact reachable from the delivered repository. An item without an artifact is not done. The owner's review follows §12 exactly; if any step needs a question, the delivery is incomplete.

| Field | Value (fill in) |
|---|---|
| Team / organisation | |
| Delivery date (UTC) | |
| Repository URL | |
| Branch delivered | |
| Commit SHA tested | |
| Commit tree SHA | |
| Flutter version (`flutter --version`) | |
| Dart SDK version | |
| Supported targets | |

---

## 1. Repository and source completeness

- [ ] Accessible Git repository (HTTPS or SSH that the owner can read), with the delivery branch named above.
- [ ] The exact tested commit and its tree hash recorded above and in `INTEGRATION_HANDOFF.md`.
- [ ] Complete `lib/` Dart source; no generated file that cannot be regenerated; no binary blobs replacing source.
- [ ] `assets/` with images, fonts and `LICENSES` for every font/asset used.
- [ ] All supported platform folders (`android/`, `ios/`, `web/`, `windows/`, `macos/`, `linux/` — delete the ones you do not support and say so).
- [ ] `.gitignore` that excludes build outputs, keystores, `*.jks`, `*.p12`, `.env`, and IDE noise.
- [ ] `git status` clean at the delivered commit (no uncommitted work that the tests depend on).

**Evidence to attach:** `git log -1 --format='%H %T'`, `git status`, tree listing of `lib/`.

## 2. Reproducible build and dependencies

- [ ] `pubspec.yaml` with pinned SDK constraint.
- [ ] `pubspec.lock` committed.
- [ ] `analysis_options.yaml` (lints enabled; no blanket `// ignore_for_file:` culture).
- [ ] Generated sources reproducible: `flutter gen-l10n` (and any codegen) documented with the exact command.
- [ ] `flutter pub get` succeeds from a clean clone.
- [ ] No local path dependency, no git dependency without a pinned revision.

**Evidence to attach:** the three files' contents (or hashes), `flutter pub get` output.

## 3. Architecture and dependency boundaries

- [ ] Feature-first tree per the guide §B.4 (or a documented, justified equivalent approved in writing).
- [ ] One state-management approach (Riverpod, Bloc, or ChangeNotifier) used consistently.
- [ ] One router with typed routes and guards for all 40 screens.
- [ ] One transport abstraction (`AgriTransport`) with a mock implementation and a live implementation stub.
- [ ] No screen imports `http`, `dio` or any HTTP client directly.
- [ ] Domain entities carry no `BuildContext`, no JSON keys, no science formulas.
- [ ] `core/` does not import `features/`.

**Evidence to attach:** import-graph check output or a written architecture decision record.

## 4. Contracts honoured

- [ ] Only the 23 Flutter-consumable routes are called (§E.1). No `ep_v1_readings_post`, no `ep_v1_readings_batch_post`, no engineering/simulation/trusted-adapter route.
- [ ] All 27 proposed contracts are addressed only through the mock or a future approved adapter.
- [ ] Typed DTOs for every consumed contract, each with a fixture-based test taken from `evidence/cp02b-r3/integration-examples.json`.
- [ ] `null` never becomes `0`; unknown enum becomes `UnknownBackendEnum(raw)`.
- [ ] UTC parse and farm-timezone display for every timestamp.
- [ ] Wire units preserved; any display conversion is explicit and labelled.
- [ ] `X-Request-ID` on every request; `X-Idempotency-Key` on every mutation.
- [ ] No optimistic physical confirmation; a `202` renders as pending.
- [ ] All 18 `UNRESOLVED_FAIL_CLOSED` fields render `UNAVAILABLE` (guide §I.1) — none is presented as data.

**Evidence to attach:** DTO test report, a grep proving no forbidden endpoint id appears in `lib/`.

## 5. Safety and journey invariants

- [ ] Pre-planting journals (`J1`, `J2`, `J4`, `J5`) expose no irrigation, stop or window control.
- [ ] Open-field units expose no ventilation route, screen or button; the router guard blocks it.
- [ ] Window A and Window B are independent state machines with independent histories.
- [ ] Camera receipt and disease inference are separate identities; a receipt is never labelled a diagnosis.
- [ ] No client-side `R1`–`R5` computation, ranking, dose, conversion of pulses/lux/switch state.
- [ ] No offline mutation queue.

**Evidence to attach:** guard tests, safety widget tests, screenshots of the refused routes.

## 6. Bilingual and theme delivery

- [ ] `l10n.yaml`, `app_en.arb`, `app_ar.arb` complete (no untranslated key; no English string in an Arabic UI).
- [ ] Language and theme persist independently across restarts.
- [ ] RTL layout correct on every screen; direction-sensitive icons mirrored; numerals and units correct.
- [ ] 2×2 evidence: `en_light`, `en_dark`, `ar_light`, `ar_dark` screenshots for every family.
- [ ] Contrast tokens used as published; any new colour pair has a calculated ratio.
- [ ] 200% text scale does not clip; touch targets ≥ 48 dp.

**Evidence to attach:** screenshot set, `flutter test` output for the 2×2 widget tests, contrast table.

## 7. Tests — source and actual results

- [ ] Unit tests (DTOs, normalizer, formatters, cache keys, redaction).
- [ ] Widget tests (state union per family, 2×2 matrix).
- [ ] Integration tests that start the mock themselves (`flutter test integration_test`).
- [ ] Raw logs with exit codes for `flutter analyze`, `flutter test`, `flutter test integration_test`.
- [ ] `dart format --output=none --set-exit-if-changed .` result.
- [ ] No quarantined/skipped test without a written reason and an owner-visible ticket.

**Evidence to attach:** the log files themselves, unedited, with timestamps and exit codes.

## 8. Analysis and environment results

- [ ] `flutter analyze` output (zero errors; warnings listed and justified).
- [ ] `flutter doctor -v` output, verbatim.
- [ ] Chosen Flutter channel and version, and the platforms the toolchain actually supports on the build machine.

**Evidence to attach:** `flutter doctor -v`, `flutter analyze`, both unedited.

## 9. Builds that actually ran

- [ ] At least one debug build for a declared target, with output path and SHA-256.
- [ ] At least one release-mode build for the same target (`--release` or `appbundle`), with SHA-256 and the signing configuration described (never the key itself).
- [ ] Any other target you claim is built and recorded.
- [ ] No fabricated APK/IPA: if a target was not built, say so explicitly.

**Evidence to attach:** build command, console output tail, artifact path, `sha256sum` output.

## 10. Device / emulator matrix

- [ ] Model/emulator identity, OS version, screen size, locale and theme for every device you tested.
- [ ] What you could not test (e.g. no iOS hardware) stated plainly.
- [ ] Networking note: `10.0.2.2` for the Android emulator, `127.0.0.1` for the iOS simulator, no working loopback on a physical device without a tunnel.

**Evidence to attach:** the matrix table with dates.

## 11. Documentation bundle

- [ ] `README.md` — what the app is, how to run it, how to run the mock, how to run tests.
- [ ] `INTEGRATION_HANDOFF.md` — contract versions consumed, deviations, unresolved decisions, how to switch to an approved API.
- [ ] `CHANGELOG.md` — at least one entry per delivered iteration.
- [ ] File-integrity handoff manifest (path, bytes, SHA-256 for every delivered file).
- [ ] Screen → contract → test matrix (one row per screen).
- [ ] Known deviations list, each with a reason and an owner.
- [ ] Non-secret environment examples (`--dart-define` list) and where each value comes from.

## 12. What the owner will do to review you

1. Clone the repository and check out the stated commit; verify the tree hash.
2. `flutter --version`, `flutter doctor -v` on their machine.
3. `flutter pub get` — must succeed without editing anything.
4. Start the supplied mock: `python mock/server.py --host 127.0.0.1 --port 8765`.
5. `flutter analyze`, `flutter test`, `flutter test integration_test` — compare with your logs.
6. Build one declared target and compare the artifact SHA-256 with yours.
7. Walk `J1`–`J6` on the device/emulator you named, including the refusal paths (open-field ventilation, pre-plant actuation, terminal stop).
8. Spot-check three screens against this guide's §D contract.
9. Confirm no secret, keystore, real user data or owner database is present.

## 13. Rejection criteria (automatic)

The delivery is rejected, without further review, if any of these is true:

- Figma-only, screenshots-only, or a clickable prototype instead of source.
- APK/IPA/binaries without complete source.
- Missing `pubspec.lock`, or a lock that does not match `pubspec.yaml`.
- Hardcoded credentials, tokens, keystores, signing keys, real user data or an owner database.
- Mock integration untested, or claims of "tested" without logs.
- Partial workflows presented as complete.
- An application that cannot switch to an approved API without rewriting screen logic.
- Farmer telemetry ingestion, or any engineering/simulation/trusted-adapter route in `lib/`.
- Any claim of production readiness, real actuation or certified diagnosis.
- A "PENDING" or "not started" marker left in a screen that is claimed delivered.

## 14. Contract-ambiguity reporting

When this package is wrong or unclear, report it with:

1. the endpoint id and contract id (exactly as in `contracts/`),
2. the guide or sidecar section,
3. expected JSON and actual JSON,
4. package version (`0.1.0`), API version (`1.2.4`), contract version (`V1`),
5. a minimal reproducible test.

Do not patch around an ambiguity silently: a silent workaround becomes a production defect that nobody can trace.

## 15. Sign-off

| Statement | Team lead | Date |
|---|---|---|
| All items above are true and evidenced | | |
| No secret, key or real user data is included | | |
| The delivered commit is the tested commit | | |
| Known deviations are listed and owned | | |

| Statement | Owner / reviewer | Date |
|---|---|---|
| Review steps §12 completed | | |
| Delivery accepted / rejected (circle) | | |
