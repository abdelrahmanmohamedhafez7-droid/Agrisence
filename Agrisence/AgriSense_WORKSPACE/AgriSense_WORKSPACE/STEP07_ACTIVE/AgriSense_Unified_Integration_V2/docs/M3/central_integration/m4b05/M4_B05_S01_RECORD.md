# GC-M4-B05-S01 — Engineering GUI Term-1 functional prototype: checkpoint record

Branch `arena/92fe256e-agrisence`. Entry head `ebb1d9c4`. Adopted P3 shell
(`parallel/p3-engineering-gui` @ `e155d5a2`) under `engineering_gui/`. Flutter and
physical hardware were not prerequisites and were not used.

## 1. Checkpoints

| CP | Requirement | Outcome | Evidence |
|---|---|---|---|
| CP00 | Entry/ancestry/clean tree; read G01–G06 ledger and P3 artefacts; verify manifest; adopt the shell; reconcile the channel catalogue and capabilities against real routes/schemas/HW V3.1 | **Done.** Manifest verified against `e155d5a2` (0 problems); shell adopted with `git checkout origin/parallel/p3-engineering-gui -- engineering_gui` (75 files); channel/capability reconciliation recorded in `src/api/capabilities.js` | `engineering_gui/tests/canonicalContract.test.mjs`, `tests/contracts/*` |
| CP01 | Authenticated connection through supported boundaries; three unmistakable profiles; no auto-fallback; no credentials in the browser; no authority bypass; no direct DB access; no physical commands | **Done.** Proxy holds the session server-side; adapter probes identity mandatorily; MOCK has no network path; HARDWARE_MONITORING refuses every write | `tests/backendAdapter.test.mjs`, browser case 3 |
| CP02 | Nine pages integrated with real backend actions and explicit disabled reasons; EN/AR + light/dark preserved; no second rule engine/scheduler/authz/persistence/model registry | **Done.** `capabilityDisclosure(page)` on every page; profile-aware `dataSourceLine`; stale "not implemented" copy removed | `tests/pageDisclosure.test.mjs`, browser cases 4–6 |
| CP03 | Executable J1–J6; R1–R5 provenance; editable synthetic inputs; monitoring not polled; scoped automation; camera lifecycle; alert ack/resolve ≠ notification status; fault/disconnect/reconnect/restart; sim-only reset + evidence export | **Done.** Each item is either a real boundary or a refusal with a reason | `tests/ruleProvenance.test.mjs`, browser cases 7–19, 20–24 |
| CP04 | Integrated qualification: real browser E2E, positive/negative auth & scope, journey↔backend correspondence, inference controls, cross-profile isolation, no silent fixture fallback, verified sim-only mutation/reset, A6 reconciliation, focused regression | **Done.** 193 unit/DOM cases and 24 browser cases, both 0 failures / 0 skipped | `CP04_INTEGRATED_QUALIFICATION.md`, `evidence/m4b05/cp04/` |
| CP05 | Owner local verification: prerequisites, start/stop, one launcher, safe account provisioning, walkthrough, evidence export, troubleshooting, simulated-vs-physical clarity, runtime/test/publication evidence | **Done.** | `OWNER_LOCAL_VERIFICATION.md` |

## 2. Capability reconciliation (21 implemented / 1 unavailable / 12 external)

Implemented routes actually called by the studio (21): `health`, `config`,
`integration-status`, `workflow-plan`, `workflow-dependencies`, `sensor-registry`,
`synthetic-readings`, `readings-buffer`, `journeys` (`/workflow/evaluate`),
`journey-monitor`, `model-registry`, `components`, `rule5-guidance`, `pump-operations`,
`irrigation-state`, `vent-state`, `disease-inference`, `audit-timeline`, `scope-identity`,
`reset` (`DELETE /readings`), `evidence-export` (browser-only).

Unavailable by absence of a boundary (1): `alerts-store` — the G04 lifecycle exists in
the backend services, but this application mounts no HTTP route for it, so acknowledge
and resolve are offered as disabled controls carrying that reason.

External dependency (12): `mqtt-transport`, `co2-ppm`, `ppfd`, `tank-percent`,
`device-telemetry`, `scheduler-status`, `actuator-position`, `physical-delivery`,
`window-position`, `capture-receipt`, `notification-delivery`, `scheduler-management`.
The first nine are Hardware V3.1 absences; the scheduler rows quote the backend's own
`503 G02_BINDING_MISMATCH`; notification delivery sits behind the unmounted G04 boundary.

`assertNoUnbackedClaim()` fails the build if an entry claims "implemented" without a
route, or a non-implemented status without a reason.

## 3. Deliberate deviations (with reasons)

| Decision | Reason |
|---|---|
| Browser binary from `@sparticuz/chromium` instead of Playwright's own download | Playwright's CDN is blocked in this sandbox; the packaged Chromium 131 is equivalent for DOM/HTTP verification. A normal environment uses `npx playwright install chromium`, and the suite documents both. |
| `jsdom` installed next to the tests, not in the root package | `tests/packageIntegrity.test.mjs` pins a dependency-free runtime; dev tooling stays beside the suites and is gitignored. |
| `serve.mjs` serves source with `no-store` | A 60-second module cache let a browser run execute stale code during qualification. Caching a source file is exactly the failure this build refuses. |
| Three adopted copy assertions were rewritten (profile defaults, diagnostics wording, alerts reason) | They pinned text that CP01–CP03 made false. Each was replaced with the invariant it protected, not dropped. See the commit messages for the before/after. |

## 3.5 One open environment item (reported, not fixed)

`tests/test_f02_b4_ingest.py::test_repository_database_is_never_created_by_ingress` stops
because `<lane>/data/agrisense_state.sqlite3` exists. The file predates this milestone's
commits, is gitignored and untracked, and was produced by a pre-CP00 probe with a default
backend environment. The invariant that caught it requires the file to be **preserved and
reported, never deleted, renamed or migrated**, and that is what was done. The studio
launcher pins its own allocation and does not write there. Full detail and evidence:
`CP04_INTEGRATED_QUALIFICATION.md` §4.5.

## 4. Not claimed

`GATE_SW_ACCEPTED=FALSE`, `GATE_FULL_ACCEPTED=FALSE`, `TERM1_ACCEPTED=FALSE`,
`PHYSICAL_ENABLEMENT=FALSE`. `FRQ-SOAK-1..4` remain open obligations and no run in this
milestone is a soak result. No G01–G06 evidence was reopened or re-run.

## 5. Publication

Cumulative on `arena/92fe256e-agrisence`:

| Commit | Content |
|---|---|---|
| `71e8a8d9` | CP01–CP03: three profiles, backend adapter, capabilities, journey presets, browser harness |
| `95b578fa` | CP02: per-page backend-boundary disclosure; stale "disabled" copy removed |
| `fd2eeac5` | CP03: R1–R5 provenance read live from `/api/v1/integration/status` |
| `000e1bc2` | CP03: editable synthetic inputs, honest alert/camera boundaries, evidence export |
| `9bcbfaf1` | CP04: explicit retry beside the adopted MOCK recovery label |
| `0d2cc68c` | CP04–CP05: JUnit evidence, run identity, qualification write-up, owner runbook |
| `bed58011` | CP04: focused backend regression, including the reported ingest invariant |

All commits are on `arena/92fe256e-agrisence`; nothing was pushed to another branch, force
pushed, merged or deployed.

## 6. Final verification of the published tree

The last browser run was made against the **committed** tree served from the lane path
(not a temporary copy): 24/24 passing, studio `http://127.0.0.1:37025`, backend
`http://127.0.0.1:43223`. The unit/DOM suite was re-run on the same commit: 193 JUnit
cases, 0 failures, 0 skipped.

## 7. Correction increment R1 (additive; this packet is unchanged)

`GC-M4-B05-S01-R1` corrects four defects that this demonstration either worked around or could
not see, without re-running the G01–G06 campaign:

* **R1.1** the studio proxy is now an egress allowlist with canonicalisation, a loopback-only
  upstream and same-origin enforcement; a refused request opens no socket;
* **R1.2** the launcher uses one `0700` allocation for the authority, application and scheduler
  stores, so `GET /api/v1/g02/scheduler/status` answers 200 with real durable state instead of
  `503 G02_BINDING_MISMATCH`;
* **R1.3** the G03/G04 lifecycles are reachable through eleven classified, scope-bound routes,
  and the studio exercises them from its own panels;
* **R1.4** `data/agrisense_state.sqlite3` is preserved byte-identically
  (`sha256 3bd8b718…`, unchanged mtime) and the ingress invariant is reproduced in a clean
  checkout.

Two integration defects were found while doing this and are fixed: the scheduler worker's claim
did not carry its lease expiry (so every operational capture request was un-ingestable), and the
proxy forwarded simulation mutations no page offers.

Read `M4_B05_S01_R1_RECORD.md` for the detail, `OWNER_LOCAL_VERIFICATION_R1.md` for the
procedure, and `evidence/m4b05/r1/` for the transcripts. Flags remain
`GATE_SW_ACCEPTED=FALSE`, `GATE_FULL_ACCEPTED=FALSE`, `TERM1_ACCEPTED=FALSE`,
`PHYSICAL_ENABLEMENT=FALSE`.
