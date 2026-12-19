# UX-CP00 — user-facing web application: user-story-to-contract matrix

**Status:** inventory and design only. No user-facing application was implemented in this
checkpoint; the only executable change is the F-01 correction described in
`UX_CP00_PACKET.md` §5.

**Method.** Every row was derived from the *running* application, not from documentation and
not from the Engineering Studio allowlist:

* the route census is `evidence/m4b05/ux/ux_cp00_route_inventory.tsv`, produced by walking
  `iter_effective_routes(app.router)` — **90** method+path pairs, **0 unclassified**,
  **0 policy entries unbound**;
* the authoritative count matters: `len(app.routes)` reports **79** and silently omits the
  thirteen routes that live inside lazily included routers (all eleven capture/alert routes and
  `POST /workflow/evaluate`, `POST /workflow/monitor`). An inventory built the naive way would
  have declared the entire camera and alert story "not implemented";
* authentication and permission columns come from the G01 policy classes
  (`PUBLIC_EXPLICIT 8 / HUMAN_AUTHENTICATED 42 / HUMAN_PERMISSION_ENFORCED 30 /
  DEVICE_AUTHORITY 2 / HUMAN_RESOURCE_SCOPED 5 / TRUSTED_INTERNAL_ENFORCED 3`);
* scoping behaviour for captures and alerts was exercised with two isolated authorized actors
  (`evidence/m4b05/ux/ux_cp00_scope_oracle_review.txt`).

Scope of the machine: one tenant (`AGRISENSE_TENANT_ID`, default `local-tenant`), farms and
plots as *scope labels* carried by memberships, no cloud account, no hardware.

Legend for **Real?**: ✅ works today against the real service · ⚠️ works but with a caveat named
in the row · ❌ missing.

---

## Area 1 — Registration, sign-in, logout, account and session lifecycle

| # | User story | Endpoint (method, path) | Schema | Owner | Auth class / permission | Real? | Gap and smallest justified addition | Required tests |
|---|---|---|---|---|---|---|---|---|
| 1.1 | As an invited person I sign in with username and password | `POST /api/v1/g01/sessions` | `{username, password}` → `{token, …}` | G01 identity (`services/g01/identity.py`), authority store | `PUBLIC_EXPLICIT` | ✅ | none | + valid login; − wrong password 401; − unknown user 401 with the same body |
| 1.2 | As a session holder I read who I am and what I may touch | `GET /api/v1/g01/me` | `{user_id, session_id, roles[], memberships[{farm, plot, role}]}` | G01 | `HUMAN_AUTHENTICATED` | ✅ | none — this is the app's scope source of truth | + returns memberships; − no session ⇒ 401 |
| 1.3 | As a session holder I sign out and the token stops working | `DELETE /api/v1/g01/sessions/current` | → `{revoked}` | G01 | `HUMAN_AUTHENTICATED` | ✅ | none | + after logout the same token is 401; − a second logout is still 401, not 500 |
| 1.4 | As an owner I invite an operator into one farm | `POST /api/v1/g01/users` | `{username, password, farm, plot, role}` | G01 | `HUMAN_AUTHENTICATED` + `identity:enroll` (farm `*`) | ✅ | **No self-registration exists, by design.** The user app must present this as *invitation by an owner*, never a signup form | + owner enrolls; − operator enrolls ⇒ 403; − duplicate username refused; − weak password refused (min 12) |
| 1.5 | As an owner I grant/change/revoke a membership | `POST /api/v1/g01/memberships`, `…/{id}/role`, `…/{id}/revoke` | `{user_id, farm, plot, role}`, `{role}`, `{reason}` | G01 | `HUMAN_AUTHENTICATED` + `membership:manage` (`*`) | ✅ | none | + grant then act; − non-owner ⇒ 403; + revoke then the old session loses the scope |
| 1.6 | As any user I change my password | — | — | — | — | ❌ | **No route exists.** Smallest addition: `POST /api/v1/g01/sessions/current/password` re-authenticating the current password and revoking other sessions. Deferred: it touches credential policy ⇒ needs Central approval, not a CP00 patch | + change then old password fails; − wrong current password 401; − other sessions revoked |
| 1.7 | As an auditor I read my own audit trail | `GET /api/v1/g01/audit` | `{entries[]}` | G01 | `HUMAN_AUTHENTICATED` | ✅ | none; the user app shows *my* actions only | + own actions appear; − another tenant's actions never do |

**Session transport decision (blocking for the app shell).** The token is returned by 1.1 and
is a bearer credential; the backend sets no cookie and CORS is opt-in
(`AGRISENSE_CORS_ORIGINS`, empty by default). A browser app therefore cannot hold the token in
JS storage without becoming an XSS target. See `UX_CP00_ARCHITECTURE.md` §4 for the proposed
same-origin session boundary.

---

## Area 2 — Farm, plot, greenhouse, crop-session and permitted device management

| # | User story | Endpoint | Schema | Owner | Auth | Real? | Gap / smallest addition | Tests |
|---|---|---|---|---|---|---|---|---|
| 2.1 | As a user I see the farms and plots I am a member of | `GET /api/v1/g01/me` | memberships | G01 | `HUMAN_AUTHENTICATED` | ⚠️ | Memberships carry `farm`/`plot` *labels*; there is **no farm or plot entity** and no create/rename/delete route. The app must present them as labels, not as managed objects. Smallest addition: none — inventing a farm entity would create a second source of truth beside G01's memberships | + memberships render; − an empty membership list renders "no farm yet" |
| 2.2 | As a user I open a crop session | `POST /api/v1/g01/crops/sessions` | `{farm, plot, crop, …}` | G01 crop-session store | `HUMAN_PERMISSION_ENFORCED` | ✅ | none | + open; − non-member farm ⇒ 403; − duplicate open session refused; + close then re-read shows closed |
| 2.3 | As a user I list and close crop sessions | `GET /api/v1/g01/crops/sessions`, `GET …/{id}`, `POST …/{id}/close` | list / one / close | G01 | `HUMAN_PERMISSION_ENFORCED` | ✅ | none | + scope filtering with two actors; − foreign id behaves like an absent id |
| 2.4 | As a greenhouse user I record the greenhouse's declared capability | part of `POST /api/v1/workflow/evaluate` (`greenhouse_capability`) | 8 accepted keys (`GREENHOUSE_CAPABILITY_FIELDS`) | workflow service | `HUMAN_PERMISSION_ENFORCED` | ⚠️ | There is **no greenhouse entity**: capability is declared per evaluation and not stored. The app must not present a "greenhouse profile" it cannot persist | + accepted keys pass; − unknown key ⇒ 422 |
| 2.5 | As an owner I enrol a device and bind it | `POST /api/v1/g01/devices`, `POST /api/v1/g01/devices/bindings`, `POST …/{id}/revoke` | device/binding bodies | G01 | `HUMAN_AUTHENTICATED` | ✅ | **No device list route.** The app cannot show enrolled devices without reading `GET /api/v1/sensors/registry` (a sensor catalogue, not devices). Smallest addition: `GET /api/v1/g01/devices` returning enrolled devices and live bindings in the caller's scope | + enrol then list; − non-owner cannot enrol; + revoke then the binding is gone from the list |
| 2.6 | As a user I see the sensor registry and field mapping | `GET /api/v1/sensors/registry`, `GET /api/v1/sensors/mapping` | registry/mapping | api.app (catalogue) | `HUMAN_AUTHENTICATED` | ✅ | write routes (`PUT/DELETE /sensors/registry/{id}`, `POST /sensors/reload`) are `HUMAN_PERMISSION_ENFORCED` — administrative, not user navigation | + read; − non-admin edit ⇒ 403 |

---

## Area 3 — Dashboard, sensor history, freshness and climate charts

| # | User story | Endpoint | Schema | Owner | Auth | Real? | Gap / smallest addition | Tests |
|---|---|---|---|---|---|---|---|---|
| 3.1 | As a user I see the deployment's configuration and cadence | `GET /api/v1/config` | `{features, required_readings, sampling_interval_minutes, forecast_horizon_minutes, sensor_registry, feature_mapping, notes}` | api.app | `HUMAN_AUTHENTICATED` | ✅ | Cadence (`5 min`, `6 readings`) is *published here*, so the UI must read it, never hard-code it | + values match the service; − a changed value changes the chart's x-axis |
| 3.2 | As a user I see whether the pipeline is healthy | `GET /api/v1/health`, `GET /health`, `GET /api/v1/integration/status`, `GET /api/v1/components` | status documents | api.app | `PUBLIC_EXPLICIT` / `HUMAN_AUTHENTICATED` | ✅ | `integration/status` and `components` are engineering-grade; the user app shows a *summary* only | + public health; − the user surface exposes no component inventory details |
| 3.3 | As a user I see my sensor's liveness | `GET /api/v1/iot/status`, `GET /api/v1/iot/contracts` | liveness/contracts | api.app | `HUMAN_AUTHENTICATED` | ⚠️ | Liveness is per-device and **not scoped by farm/plot** in the response — the app must not imply per-plot liveness it cannot read | + read; − no cross-tenant leak |
| 3.4 | As a user I read the sensor history of my plot | — | — | — | — | ❌ | **There is no readings read route.** `POST /api/v1/readings`, `POST /readings/batch`, `DELETE /readings` exist and are `TRUSTED_INTERNAL_ENFORCED` (adapter secret), and the buffer is in-process. Sensor charts are therefore *not* implementable from today's contracts. Smallest addition: `GET /api/v1/readings/window?farm=&plot=` (human-authenticated, scope-enforced, read-only) returning the buffered readings with their declared timestamps, synthetic flag and age. This is a **new capability** and needs Central approval before any UI depends on it | + two actors see only their own window; − unauthenticated ⇒ 401; + a stale window reports its age and the freshness bound; − the route never writes |
| 3.5 | As a user I know how fresh my data is | derived from 3.4 / the climate cycle's readiness block | `{status: "awaiting_six_cadenced_readings", received, …}` | workflow service | `HUMAN_PERMISSION_ENFORCED` | ⚠️ | Freshness is currently only visible *inside* a climate-cycle response. Until 3.4 exists the dashboard cannot show freshness without asking for a cycle — and the app must not spend a cycle to draw a badge | + the readiness block is rendered verbatim; − the app never renders a guessed freshness |

---

## Area 4 — Canonical J1–J6 workflow wizard

All six journeys are real today. The wizard posts the operator's declared inputs and renders the
service's response; it decides nothing.

| # | Journey | Endpoint | Body (exactly what the builder emits) | Auth | Real? |
|---|---|---|---|---|---|
| 4.1 | J1 open field · plant a selected crop | `POST /api/v1/workflow/evaluate` | `{environment:"open_field", scenario:"plant_selected_crop", crop, farm, plot, soil{}}` | `HUMAN_PERMISSION_ENFORCED` | ✅ |
| 4.2 | J2 open field · recommend a crop | `POST /api/v1/workflow/evaluate` | `{environment:"open_field", scenario:"recommend_crop", farm, plot, soil{}}` — **no `crop`** | `HUMAN_PERMISSION_ENFORCED` | ✅ (after F-01) |
| 4.3 | J3 open field · monitor an existing crop | `POST /api/v1/workflow/evaluate` | `{…, scenario:"monitor_existing_crop", crop, farm, plot}` | `HUMAN_PERMISSION_ENFORCED` | ✅ |
| 4.4 | J4 greenhouse · plant a selected crop | `POST /api/v1/workflow/evaluate` | `{…, environment:"greenhouse", scenario:"plant_selected_crop", crop, soil{}, greenhouse_capability{}}` | `HUMAN_PERMISSION_ENFORCED` | ✅ |
| 4.5 | J5 greenhouse · recommend a crop | `POST /api/v1/workflow/evaluate` | `{…, environment:"greenhouse", scenario:"recommend_crop", soil{}, greenhouse_capability{}}` — **no `crop`** | `HUMAN_PERMISSION_ENFORCED` | ✅ (after F-01) |
| 4.6 | J6 greenhouse · monitor an existing crop | `POST /api/v1/workflow/evaluate` (or `/monitor` with an image) | `{…, scenario:"monitor_existing_crop", crop, greenhouse_observations{}, run_climate_cycle?: true, climate_context?: {}}` | `HUMAN_PERMISSION_ENFORCED` | ⚠️ evaluation yes; the **climate cycle is never requested by the current GUI** (F-04) |
| 4.7 | As a user I see the workflow graph and active dependencies | `GET /api/v1/workflow/plan`, `GET /api/v1/workflow/dependencies` | graph/dependencies | `HUMAN_AUTHENTICATED` | ✅ |

Backend refusals the UI must render verbatim rather than reinterpret (all observed):
`recommend_crop must not supply a selected crop` (422) · `A crop is required for the
selected/monitoring scenarios` (422) · `awaiting_six_cadenced_readings` (200 with a status
block) · a stale climate window refused (422).

---

## Area 5 — Soil assessment, crop recommendation, R1–R5 results

| # | User story | Endpoint | Auth | Real? | Gap |
|---|---|---|---|---|---|
| 5.1 | As a user I see soil assessment and suitability for the crop I chose | `POST /api/v1/workflow/evaluate` (J1/J4) → `data_sources`, `declared_execution_plan`, `safety` | `HUMAN_PERMISSION_ENFORCED` | ✅ | none |
| 5.2 | As a user I see a ranked advisory recommendation and **no** final decision | same, J2/J5 → `actual_crop_recommendations`, `no_final_crop_recommendation`, `recommendation_policy` | `HUMAN_PERMISSION_ENFORCED` | ✅ | the app must render `crop: null` as "no decision", never as missing data |
| 5.3 | As a user I see rules 1–4 accounting and the rule-5 guidance | `POST /api/v1/pre-planting/evaluate`, `POST /api/v1/rules/5/evaluate`, `GET /api/v1/image-guidance/{crop_type}`, `GET /api/v1/guidance/coverage` | `HUMAN_AUTHENTICATED` | ✅ | rules 1–4 legacy schemas are archived compatibility only; the app shows the unified results, not the legacy ones |
| 5.4 | As a user I understand which model produced a claim | `/api/v1/models/registry`, `/api/v1/models/crops` | `HUMAN_AUTHENTICATED` | ⚠️ | release status is `development_only_*` for both crops: the UI must state "development-only, not a field recommendation" wherever a label appears |

---

## Area 6 — Irrigation advisory and authorized software simulation

| # | User story | Endpoint | Auth | Real? | Gap / constraint |
|---|---|---|---|---|---|
| 6.1 | As a user I read the irrigation state of my plot | `GET /api/v1/irrigation/state?crop=&farm=&plot=` | `HUMAN_AUTHENTICATED` | ✅ | the `crop` parameter is required by the service |
| 6.2 | As a user I ask for an advisory and a *software* pump operation | `POST /api/v1/pump-simulation/operations`, `POST …/{id}/transitions`, `GET …/operations`, `GET …/{id}` | `HUMAN_PERMISSION_ENFORCED` | ✅ | a *simulated* operation only; the app must show the service's own execution flag, never a "pump started" claim |
| 6.3 | As a user I read the pump accounting | `GET /api/v1/pump-simulation/accounting` | `HUMAN_RESOURCE_SCOPED` | ✅ | scope comes from the query |
| 6.4 | (not a user story) writing device state | `PUT /api/v1/irrigation/state`, `POST /api/v1/irrigation/confirmed-dose` | `DEVICE_AUTHORITY` | ✅ | **must never be reachable from the user app** — it is the device's authority, not the operator's |

---

## Area 7 — Independent Window A and Window B monitoring

| # | User story | Endpoint | Auth | Real? | Gap |
|---|---|---|---|---|---|
| 7.1 | As a greenhouse user I initialise the ventilation/window state | `POST /api/v1/vent-simulation/initialize` | `HUMAN_PERMISSION_ENFORCED` | ✅ | — |
| 7.2 | As a user I read window A and window B | `GET /api/v1/vent-simulation/state?farm=&plot=` | `HUMAN_RESOURCE_SCOPED` | ⚠️ | **Verification needed:** whether the service models two independently addressable windows. If it models one aggregate opening, the app must render one, not invent two. This is an inventory question for CP01, and inventing "Window B" would be a fabricated entity |
| 7.3 | As a user I evaluate a ventilation scenario | `POST /api/v1/vent-simulation/evaluate` | `HUMAN_PERMISSION_ENFORCED` | ✅ | declared inputs only; no actuation |
| 7.4 | As a user I operate and inspect override windows | `POST /vent-simulation/operations`, `…/{id}/safety`, `…/{id}/transitions`, `GET …/operations/{id}`, `GET/POST /vent-simulation/overrides`, `…/{id}`, `…/{id}/release` | mixed `HUMAN_PERMISSION_ENFORCED` / `HUMAN_RESOURCE_SCOPED` | ✅ | releases require the reason the service demands; the UI must not default it silently |

---

## Area 8 — Direct and durable camera inference, with correct crop/model binding

| # | User story | Endpoint | Schema | Auth | Real? | Gap |
|---|---|---|---|---|---|---|
| 8.1 | As a user I photograph a leaf and get a diagnosis for a crop I name | `POST /api/v1/disease/predict` (multipart `file`, `crop_type`) | `{…label, confidence, model_version}` | `HUMAN_AUTHENTICATED` | ✅ | crop selection is explicit here — this is the *correct* shape the durable path lacks (F-02) |
| 8.2 | As a user I see pending capture requests from the scheduler | `GET /api/v1/captures/requests` | `{contract, scope_filter, requests[], physical_capture_claimed:false}` | `HUMAN_AUTHENTICATED` | ✅ | the binding is (correctly) not returned |
| 8.3 | As a user I upload a frame against a request | `POST /api/v1/captures` (multipart `file`, `request_id`) | `{capture_id, receipt_id, job_id, evidence_tier:"DURABLE_UPLOAD_RECEIPT", exclusion{…}}` | `HUMAN_PERMISSION_ENFORCED` | ✅ | `physical_capture_claimed:false` must be rendered |
| 8.4 | As a user I read a capture's receipt and inference state | `GET /api/v1/captures/{capture_id}` | `{capture{inference_state, state, label, confidence, reason}, receipt_scope}` | `HUMAN_AUTHENTICATED` | ⚠️ | **F-05:** an out-of-scope id answers 403 while an absent id answers 404 — the capture plane has an identifier oracle (alerts do not) |
| 8.5 | As a user I run the registered inference job | `POST /api/v1/captures/{capture_id}/inference` | outcome `{state, reason?, execution_class?}` | `HUMAN_PERMISSION_ENFORCED` | ✅ | **F-02:** the model is pinned to cucumber for every durable capture; the same route exposes F-05 |
| 8.6 | As a user I know which model produced a durable label | — | — | — | ❌ | The projection publishes no model identity at all (only `label`/`confidence`); `model_version` appears only inside a *result* provenance record, and a degraded capture publishes nothing. Proposed: publish the pin identity (crop, version, weights digest, release status) with every capture state |

---

## Area 9 — G02 scheduler and automation visibility

| # | User story | Endpoint | Auth | Real? | Gap |
|---|---|---|---|---|---|
| 9.1 | As a user I see my schedules, jobs, workers and camera requests | `GET /api/v1/g02/scheduler/status` | `HUMAN_AUTHENTICATED` | ✅ | worker rows are operational data; the user surface shows "when is my next capture due", not worker heartbeats |
| 9.2 | As a user I arm a repeating capture | `POST /api/v1/g02/scheduler/schedules` (`{schedule_id, job_family:"camera.capture.request", interval_s, mode, due_in_s, farm, plot, payload{scope}}`) | `HUMAN_AUTHENTICATED` | ✅ | **the API never executes it**; a durable worker does (`python -m services.g02 … --once`). The app must not imply that saving a schedule takes a photo |
| 9.3 | As a user I pause or resume a schedule | `POST /api/v1/g02/scheduler/schedules/{schedule_id}/enabled` | `HUMAN_AUTHENTICATED` | ✅ | revision fencing: a stale revision is refused, and the UI must refresh after refusal |

---

## Area 10 — Alerts, acknowledgement, recovery-gated resolution, notification status

| # | User story | Endpoint | Auth | Real? | Gap |
|---|---|---|---|---|---|
| 10.1 | As a user I see my alerts and their counts | `GET /api/v1/alerts?farm=&plot=`, `GET /api/v1/alerts/summary` | `HUMAN_AUTHENTICATED` | ✅ | — |
| 10.2 | As a user I open one alert | `GET /api/v1/alerts/{alert_id}` | `HUMAN_AUTHENTICATED` | ✅ | foreign and absent ids are byte-identical (`ALERT_UNKNOWN`) — verified with two actors |
| 10.3 | As a user I pull new producer facts into alerts | `POST /api/v1/alerts/sync` | `HUMAN_PERMISSION_ENFORCED` | ⚠️ | a G02 fact can be refused as `FACT_VOCABULARY_MISMATCH` when the pinned P7 commit is absent from the clone (F-03); the UI must show the refusal's detail, not "no new alerts" |
| 10.4 | As a user I acknowledge an alert | `POST /api/v1/alerts/{alert_id}/acknowledge` (`{state_version}`) | `HUMAN_PERMISSION_ENFORCED` | ✅ | a stale `state_version` is refused `STATE_CONFLICT`; acknowledgement is **not** resolution and the copy must say so |
| 10.5 | As a user I resolve an alert | `POST /api/v1/alerts/{alert_id}/resolve` | `HUMAN_PERMISSION_ENFORCED` | ⚠️ | resolution is **recovery-gated**: without the producer's own durable recovery event the answer is `409 NO_RECOVERY_EVENT`. The UI must not offer a free-text "mark resolved" |
| 10.6 | As a user I see whether a notification was sent | `GET /api/v1/notifications` | `HUMAN_PERMISSION_ENFORCED` | ✅ | delivery is `disabled` on this host; the app must render "no delivery configured", never "sent" |

---

## Area 11 — Simulation Lab with editable synthetic inputs

| # | User story | Endpoint | Auth | Real? | Gap |
|---|---|---|---|---|---|
| 11.1 | As a user I inject six synthetic readings | `POST /api/v1/readings/batch` | `TRUSTED_INTERNAL_ENFORCED` | ⚠️ | **A browser cannot call this**: it requires the trusted-adapter secret. It must go through a server-side boundary that holds the secret and attaches the user's own session, with the payload labelled synthetic |
| 11.2 | As a user I add one reading | `POST /api/v1/readings` | `TRUSTED_INTERNAL_ENFORCED` | ⚠️ | same boundary; a partial set is refused with the exact missing features (`Missing required model features: [...]`) |
| 11.3 | As a user I clear the window and restart | `DELETE /api/v1/readings?farm=&plot=` | `TRUSTED_INTERNAL_ENFORCED` | ⚠️ | same boundary; destructive, so it needs an explicit confirm step |
| 11.4 | As a user I run a climate cycle on a ready window | `POST /api/v1/workflow/evaluate` / `/monitor` with `run_climate_cycle:true` + `climate_context` | `HUMAN_PERMISSION_ENFORCED` | ⚠️ | the cycle needs ≥6 cadenced readings ≤600 s old; refused windows must be shown with `received`/bound (F-04) |
| 11.5 | As a user I see that nothing physical happened | every response's `safety{actuator_execution_performed:false, pump_command_sent:false, hardware_connected:false}` | — | ✅ | must be rendered on every simulation screen |

**Decision required from Central (CP01):** the Simulation Lab is the one user-facing area that
cannot work without a privileged boundary. Two options:
(a) a narrow same-origin backend-for-frontend that holds the adapter secret and exposes exactly
three synthetic-input routes to an authenticated user, or
(b) no Simulation Lab in the user application at all (the Engineering Studio keeps it).
The recommendation is (a) with the boundary described in `UX_CP00_ARCHITECTURE.md` §4.

---

## Area 12 — Scoped report history, Arabic/English PDF, printing

| # | User story | Endpoint | Real? | Gap |
|---|---|---|---|---|
| 12.1 | As a user I export a report of my session/plot | — | ❌ | **No report, export, PDF or document route exists anywhere in the 90.** Reports must be composed client-side from responses the app already holds (evaluate result, alert list, capture receipts), or a new bounded `GET /api/v1/reports/…` must be authorized |
| 12.2 | As a user I download the same report in Arabic (RTL) and English (LTR) | — | ❌ | pure client-side typesetting; the data is already localized-neutral (labels come from the service, copy from the app) |
| 12.3 | As a user I print it | — | ❌ | client-side print stylesheet; no server involvement |

**Rule for CP04:** a report may contain only values the session actually fetched, each row
carrying the service that produced it and the moment it was read. No computed metric, no
default, no placeholder.

---

## Area 13 — Language, theme, accessibility and account settings

| # | User story | Endpoint | Real? | Gap |
|---|---|---|---|---|
| 13.1 | As a user I switch between Arabic (RTL) and English (LTR) | — (client) | ❌ | nothing server-side; the app owns the catalogue. **All service-provided English labels stay verbatim** — translating a domain refusal would be inventing one |
| 13.2 | As a user I switch light/dark, or follow my OS | — (client) | ❌ | client |
| 13.3 | As a keyboard/screen-reader user I can complete every flow | — | ❌ | client; the existing Engineering Studio's a11y controls are a useful baseline (focus order, `aria-live` for status, no colour-only meaning) |
| 13.4 | As a user I see my account and memberships | `GET /api/v1/g01/me` | ✅ | — |
| 13.5 | As a user I change my password | see 1.6 | ❌ | same gap, same decision |

---

## Summary: what the user application can build **today** without a single new backend route

Areas 1.1–1.3, 1.4–1.5 (invitation-driven), 1.7, 2.2–2.3, 2.6, 3.1–3.2, 4.1–4.7, 5.1–5.4,
6.1–6.4, 7.1, 7.3–7.4, 8.1–8.3, 8.5, 9.1–9.3, 10.1–10.2, 10.4–10.6, 13.4, 13.1–13.3 and
12.1–12.3 as *client-composed* documents.

Blocked on a decision, not on code: 1.6, 2.1 (farm entities), 2.5 (device list), 3.4 (readings
read), 8.4/8.6 (oracle + model identity), 11.1–11.4 (privileged boundary), 12.x (if a server
report is wanted).

Blocked on corrections already identified: 4.2/4.5 (F-01 — **fixed**), 8.4/8.5 (F-02, F-05),
10.3 (F-03), 11.4 (F-04).

Three of those gaps are *small backend additions* (a device list, a readings window read, a
report endpoint); each is a new capability and none is authorized in CP00.
