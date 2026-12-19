# GC-M4-B05-S01-R1 — Final Engineering Studio Boundary and Local Readiness Corrections

**Increment:** corrective, finite. **Base:** `e36181b0` (S01 CP05). **Branch:**
`arena/92fe256e-agrisence`. **Date:** 2026-12-19 (UTC).
**Flags unchanged:** `GATE_SW_ACCEPTED=FALSE`, `GATE_FULL_ACCEPTED=FALSE`,
`TERM1_ACCEPTED=FALSE`, `PHYSICAL_ENABLEMENT=FALSE`.

S01 is accepted on the evidence it published (193 unit/DOM, 24 browser, 43 focused backend).
R1 does not repeat that campaign. It corrects four defects that the accepted demonstration
either worked around or could not see, and it adds the evidence those corrections require.
Every changed file is listed in §7 with the reason it changed.

---

## 1. What R1 was asked to correct

| # | Correction | Outcome |
|---|---|---|
| R1.1 | The privileged proxy forwarded any method/path to the backend | Closed. Egress allowlist, canonicalisation, loopback-only upstream, same-origin enforcement; refused requests make **zero** upstream connections |
| R1.2 | The G02 durable scheduler never bound in a real launch (`G02_BINDING_MISMATCH`), so the studio could only report it as unreachable | Closed. One 0700 allocation holds the authority, application and scheduler stores; the launcher installs the schema and the status route answers **200** with real durable state |
| R1.3 | G03 and G04 existed only as services; the studio stated the gap and offered nothing | Closed by the smallest authorized adapters: pending capture requests, durable upload receipt, registered inference execution, alert read/sync/acknowledge, outbox read — all mounted, classified and scope-bound |
| R1.4 | An untracked repository database existed with no recorded identity, and the "ingress never creates it" invariant was unproven | Closed by preservation + digest + a clean-checkout reproduction (§5) |
| R1.5 | Tests, evidence, twin sync and the owner procedure | This record, `evidence/m4b05/r1/`, `OWNER_LOCAL_VERIFICATION_R1.md`, corrected `README.md` |

Two integration defects surfaced while making R1.2 and R1.3 real, and both are fixed in this
increment because leaving them would have made the adapters decorative:

* **the scheduler worker's claim did not carry its lease expiry**, so every capture request the
  *operational* worker created had an empty `expires_at` and G03 refused every upload with
  `CAPTURE_EXPIRED` ("an absent expiry is not an infinite one"). Fixed in
  `services/g02/effects.py` by carrying the granted lease's expiry on the claim;
* **the studio forwarded simulation mutations no page offers** (`POST
  /api/v1/pump-simulation/operations/{id}/transitions`). This was found by a negative control
  that had been passing *because* the proxy forwarded everything. It is now a refusal.

---

## 2. R1.1 — the proxy's egress policy

`engineering_gui/lib/proxy_policy.mjs` (new, dependency-free) makes one decision before any
socket is opened: same-origin → loopback upstream → canonical target → route allowlist → query
allowlist. `serve.mjs` no longer parses a target and forwards it; it asks the policy and
refuses with `forwarded: false` when the answer is no.

| Rule | Behaviour |
|---|---|
| Route allowlist | 41 declared `METHOD /path` templates; everything else is `403 PROXY_ROUTE_NOT_ALLOWED` |
| Method allowlist | `GET HEAD POST PUT DELETE OPTIONS` considered; `CONNECT` and anything else is `405` |
| Canonicalisation | one decode, per-segment identifier alphabet, `.`/`..`/empty/`//`/backslash/encoded-separator/control-char targets refused (`400`/`403`) |
| Query allowlist | only parameters declared for that route, plain lowercase names, bounded values, no duplicates, max 8 |
| Upstream origin | `http://` loopback with an explicit port, no userinfo, no path; a remote or `https` origin is refused (`503`) and the shell reports `backend: "refused"` instead of "unconfigured" |
| Same-origin | `Host` must be loopback and the studio's own port; a cross-origin `Origin`, a mismatched port, or `sec-fetch-site: cross-site` is refused (`403`/`421`) |
| Credentials | the session token is attached server-side; the trusted-adapter secret only on the three `TRUSTED_INTERNAL_ENFORCED` routes, and only when configured |

**Controls** (`engineering_gui/tests/proxyPolicy.test.mjs`, 12 cases): nine refusal classes as
pure functions, plus a **live** studio process in front of a counting upstream where six
refused requests and three same-origin violations produce `upstream.seen.length === 0`, and
where the only forwarded requests carry `Authorization` (never returned to the page) and the
adapter secret only on the adapter route.

**Consequence, recorded deliberately:** the studio can no longer reach backend routes it does
not offer. The browser control that used to demonstrate "an unknown operation writes nothing"
now demonstrates that the proxy refuses the mutation *and* that the backend's own 404 contract
is unchanged when asked directly.

---

## 3. R1.2 — one allocation, a scheduler that actually binds

The launcher previously created `state/g01/authority.sqlite3`, `state/app.sqlite3` and
`state/g02/`. `api/app.py::_g02_binding()` requires
`dirname(realpath(AGRISENCE_G01_DB)) == realpath(AGRISENSE_G02_ROOT)` and the same for
`AGRISENSE_DB_PATH`; two sibling directories can never satisfy that, so
`GET /api/v1/g02/scheduler/status` answered `503 G02_BINDING_MISMATCH` on every real launch.

Now:

```text
$AGRISENSE_STUDIO_STATE/
  account.json             0600  local operator credential (never in Git, never logged)
  farm-locations.json      0600  trusted farm timezones
  allocation/              0700  ── the one allocation
    authority.sqlite3             G01 authority   (AGRISENCE_G01_DB)
    agrisense_state.sqlite3       application     (AGRISENSE_DB_PATH)
    g02* → the scheduler store    (AGRISENSE_G02_ROOT = allocation, AGRISENSE_G02_ENV = broker)
    g03/, g04/                    capture and alert state created by the adapters
```

The launcher runs `python -m services.g02 --root <allocation> --environment broker --install`
(idempotent) before starting uvicorn, so the store exists before the API asks for it. With
`--scheduler-once` it also runs exactly one worker cycle and prints the summary.

**Demonstrated** (`evidence/m4b05/r1/r1_live_transcript.txt`): schedule armed through the
studio, worker executed out-of-process, request read back; and
`GET /api/v1/g02/scheduler/status` → `200` with `schedules`, `workers`, `camera_requests`.
The browser case that previously asserted `G02_BINDING_MISMATCH` now asserts its absence and
the presence of the real status route.

---

## 4. R1.3 — the smallest authorized adapters

`api/g0_lifecycle.py` (new) mounts eleven routes. Nothing in it re-implements a lifecycle rule:
every decision is `CameraLifecycle`'s, `AlertLifecycle`'s or `G01Authority`'s.

| Route | Class (G01) | Permission | Scope binding |
|---|---|---|---|
| `GET /api/v1/captures/requests` | `HUMAN_AUTHENTICATED` | `inventory:read` | stored request's own farm/plot |
| `POST /api/v1/captures` | `HUMAN_PERMISSION_ENFORCED` | `assets:write` (`ANY_SCOPE`) | stored request's farm/plot, never the body |
| `GET /api/v1/captures/{capture_id}` | `HUMAN_AUTHENTICATED` | `inventory:read` | G03 receipt's own scope |
| `POST /api/v1/captures/{capture_id}/inference` | `HUMAN_PERMISSION_ENFORCED` | `assets:write` | G03 receipt's own scope |
| `GET /api/v1/alerts` | `HUMAN_AUTHENTICATED` | `alerts:read` | authority memberships (`allowed_scopes`) |
| `GET /api/v1/alerts/summary` | `HUMAN_AUTHENTICATED` | `alerts:read` | as above |
| `GET /api/v1/alerts/{alert_id}` | `HUMAN_AUTHENTICATED` | `alerts:read` | the alert's own scope; out-of-scope ⇒ 404 |
| `POST /api/v1/alerts/sync` | `HUMAN_PERMISSION_ENFORCED` | `alerts:act` | as above; G04 re-verifies each producer record |
| `POST /api/v1/alerts/{alert_id}/acknowledge` | `HUMAN_PERMISSION_ENFORCED` | `alerts:act` | the alert's own scope, fenced by `state_version` |
| `POST /api/v1/alerts/{alert_id}/resolve` | `HUMAN_PERMISSION_ENFORCED` | `alerts:act` | the alert's own scope, **evidence from G02 only** |
| `GET /api/v1/notifications` | `HUMAN_PERMISSION_ENFORCED` | `notifications:manage` | authority memberships |

Design decisions worth stating:

* **the binding never reaches the browser.** The client supplies a `request_id`; the server
  binds the upload to its own stored request. A caller cannot supply a binding of its own.
* **no free-text resolution evidence.** `AlertLifecycle.resolve()` takes its evidence from the
  producer's durable recovery record. A `note` field is refused by `extra="forbid"` rather than
  accepted and dropped, and an alert with no recovery is refused with `NO_RECOVERY_EVENT`.
* **an out-of-scope id is an unknown id.** `ALERT_UNKNOWN` for both, per the CWE-639 rule the
  G02 routes already follow.
* **honest degradation.** On this host the approved runtime cannot be imported
  (`ImportError: libGL.so.1`), so inference answers `unavailable` with
  `MODEL_RUNTIME_UNAVAILABLE` and no label. The route returns that verbatim.
* **the GUI exercise is the panel, not the disabled statement.** The alerts page keeps its
  boundary statements (they are asserted by the browser suite) and gains a live G04 panel; the
  camera page gains the durable capture panel that states the worker command and lists real
  requests.

---

## 5. R1.4 — the preserved untracked database, and the invariant

`data/agrisense_state.sqlite3` is **untracked, preserved, unchanged**:

| Property | Value |
|---|---|
| path | `data/agrisense_state.sqlite3` (repository default, `data/` is not ignored) |
| sha256 | `3bd8b718be6b85579c1645f92023d1b9bddabf07282eb295b9dd8be390ed9d4d` |
| size | 253 952 bytes |
| mtime | 2026-12-19 13:54:06 UTC (before R1 work began) |
| Git | untracked; never staged, renamed, migrated or opened by R1 code |

The invariant is "ingress never creates the repository's default database". It is reproduced in
a clean checkout of `e36181b0` that does not contain the file:

```text
clean checkout:  tests/test_f02_b4_ingest.py .......... 41 passed
this workspace:  tests/test_f02_b4_ingest.py .......... 40 passed, 1 failed
                 (test_repository_database_is_never_created_by_ingress:
                  asserts the file does not exist; it exists because it is preserved)
```

So the lane-local failure is a **presence** artifact of preserving the file, not evidence that
something created it: in a tree without the file the same test passes, and the file's digest and
mtime are unchanged by this increment. Deleting or moving it is out of scope by instruction.

---

## 6. Results

| Suite | Command | Result |
|---|---|---|
| Studio unit/DOM | `node --test tests/*.test.mjs` (in `engineering_gui`) | **205 passed**, 0 failed, 0 skipped (S01: 193; +12 proxy-policy controls) |
| Browser, real backend | `npm run qualify:backend` against the launcher allocation | **25 passed** (S01: 24; one rewritten by R1.1, one added for the capture plane) |
| Capture/alert adapters | `pytest tests/r1` | **27 passed** |
| Directly affected backend | `pytest tests/r1 tests/g01/test_route_coverage.py tests/g02/test_g02_s02_api.py tests/g04` | **157 passed** |
| Scheduler domain | `pytest tests/r1 tests/g02` | **191 passed, 6 skipped** (skips pre-existing in `tests/g02`) |
| G04 domain | `pytest tests/g04` | **108 passed** |
| G03 domain | `pytest tests/g03` | 11 failures, **identical set to `e36181b0`** (missing `libGL.so.1` for the approved runtime) — verified by running the same files in a `git worktree` of `e36181b0` |
| Repository-DB invariant | `pytest tests/test_f02_b4_ingest.py` | clean checkout 41/41; this workspace 40/41 (presence artifact, §5) |

The R1 controls that matter most, stated as behaviours rather than counts:

1. six refused proxy requests and three same-origin violations produce **zero** upstream
   connections; the session token never appears in a refusal;
2. a remote `AGRISENSE_API_ORIGIN` is refused, not rewritten;
3. `GET /api/v1/g02/scheduler/status` answers 200 in a launcher allocation;
4. a pending capture request is visible only in the caller's scope, carries no binding, and a
   non-member's upload against it is refused;
5. a frame uploaded against a pending request produces G03's durable receipt and a registered
   inference job, and inference reports `MODEL_RUNTIME_UNAVAILABLE` with no label;
6. `POST /api/v1/alerts/sync` admits an S2 `inference_degraded` alert **because G04 re-read the
   capture's durable receipt**, opens an incident, and writes its audit chain;
7. acknowledgement is a fenced transition (`STATE_CONFLICT` on a stale version,
   `ALERT_NOT_OPEN` on a repeat); a resolution without durable recovery evidence is refused and
   the state does not change;
8. an alert outside the caller's scope answers exactly like an unknown one.

---

## 7. Files changed

| File | Why |
|---|---|
| `engineering_gui/lib/proxy_policy.mjs` (new) | R1.1 egress policy, testable as a pure function |
| `engineering_gui/serve.mjs` | asks the policy before any socket; same-origin on the session route; `backend: "refused"` for a refused origin |
| `engineering_gui/tests/proxyPolicy.test.mjs` (new) | 12 controls, including the live zero-upstream negative control |
| `engineering_gui/scripts/launch_local.mjs` | one 0700 allocation; scheduler install; `--scheduler-once`; prints the worker command |
| `engineering_gui/scripts/dev_account.py` | authority store inside the allocation root (`--allocation`) |
| `api/g0_lifecycle.py` (new) | the eleven R1.3 routes and their composition |
| `api/app.py` | mounts the adapters (one `include_router`) |
| `services/g01/route_policy.py` | classifies every new route (unclassified ⇒ denied), with the reasons |
| `services/g02/effects.py` | the claim carries `lease_expires_at_utc`; without it no consumer can bind an image |
| `engineering_gui/src/api/backendAdapter.js` | the capture/alert calls, with the statuses the routes can return |
| `engineering_gui/src/main.js`, `src/live.js` | the two live panels; results survive a re-render |
| `engineering_gui/src/api/capabilities.js` | the catalogue states what is mounted, and refuses to claim delivery or a minted request |
| `engineering_gui/src/pages/{alerts,camera}.js` | the copy that said "no route is mounted" is now false, so it says what is true |
| `tests/r1/test_r1_capture_alert_http.py` (new) | 27 adapter controls over real authority and real stores, including the worker-only request |
| `engineering_gui/tests/capabilities.test.mjs`, `tests/browser/backend.spec.mjs` | the assertions that pinned the old truths |
| `engineering_gui/README.md` | mock-only vs real-backend startup, stated separately |
| `docs/M3/central_integration/m4b05/OWNER_LOCAL_VERIFICATION_R1.md` (new) | the procedure the Owner can actually run, incl. WSL/Linux |
| `docs/M3/central_integration/evidence/m4b05/r1/` (new) | live transcript and results |

**Not changed:** the G01–G06 domain services' rules, the P3 UI design, the S01 packet, any
flag, any physical path (capture, actuation, delivery).

---

## 8. Residual, stated rather than papered over

| Item | Status |
|---|---|
| Approved inference runtime on this host | `MODEL_RUNTIME_UNAVAILABLE` (missing `libGL.so.1`). The receipt is durable; the label is absent. Installing `libgl1` (and `libglib2.0-0`) is in the Owner procedure. Same 11 G03 failures exist at `e36181b0` |
| Physical capture / camera commissioning | disabled and unclaimed; a request exists, an image never comes from a camera |
| Notification delivery | no dispatcher; the outbox is readable, nothing is delivered, no state implies delivery |
| Alert resolution | requires durable G02 recovery evidence; the studio can acknowledge, not close |
| Twin fast-forward | no `arena/803721a2-agrisense` head newer than `cf6ec596` is published, and the twin lives outside this sandbox; nothing to fast-forward. Recorded as *not performed*, not as *failed* |
| `FRQ-SOAK-1..4` | open, unchanged |

---

## 9. Publication

| Commit | Contents |
|---|---|
| `1813af7b` | CP01: R1.1 egress allowlist + controls, R1.2 one allocation + launcher/install, R1.3 adapters + policy classification + GUI panels + 27 adapter tests, the claim-expiry fix in `services/g02/effects.py`, corrected README, R1 record, owner procedure, live transcript and result evidence |
| this commit | CP02: browser run identity against the committed tree, and this publication section |

All commits are on `arena/92fe256e-agrisense`. Nothing was merged, force-pushed, deployed or
tagged, and no other branch was written to.

## 10. Final verification of the published tree

The browser suite was re-run **after** `1813af7b`, against the studio and backend started from
that commit by `scripts/launch_local.mjs` (studio `http://127.0.0.1:34213`, backend
`http://127.0.0.1:35693`, allocation `/tmp/r1-state4/allocation`):

```text
25 passed (1.3m)
```

Run identity: `evidence/m4b05/r1/r1_browser_run.txt`. The studio unit/DOM suite on the same
commit: **205 passed, 0 failed, 0 skipped** (`evidence/m4b05/r1/r1_results.txt`).

## 11. What the Owner should read first

1. `OWNER_LOCAL_VERIFICATION_R1.md` §1.3 — the `libgl1`/`libglib2.0-0` install. Without it the
   capture path is durable but inference reports `MODEL_RUNTIME_UNAVAILABLE`; that is the one
   step whose absence looks like a defect and is not.
2. §3 — the ten-minute exercise of R1.1–R1.4, including the worker command that has to run
   outside the GUI.
3. §2.3 — the failure table, so a `503 G02_BINDING_MISMATCH` or a `403 PROXY_ROUTE_NOT_ALLOWED`
   is read as the boundary working rather than as a broken launch.
