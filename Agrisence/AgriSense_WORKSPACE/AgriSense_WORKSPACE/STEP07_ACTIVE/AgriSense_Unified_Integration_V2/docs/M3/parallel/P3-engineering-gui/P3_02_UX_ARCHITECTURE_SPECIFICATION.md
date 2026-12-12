# P3-02 — UX and Architecture Specification

**Checkpoint:** `P3-02_UX_AND_ARCHITECTURE`
**Entry head:** `0b8f9c17e5c90bed00f4ff51e4ec4d19bae105ce`
**Status:** published for independent review; not accepted; not production-ready.

This document specifies the standalone engineering shell implemented under
`engineering_gui/`. It describes what the shell does. It does not claim backend
behaviour, scientific correctness, device connectivity or browser acceptance.

## 1. Purpose and boundaries

The shell is a review surface for the P3 engineering GUI lane. It exists so a
reviewer can inspect the intended information architecture, the fifteen-channel
data model, the six journeys, and the safety boundaries of read-only and
simulation profiles without running a production system.

It is not a second backend. It contains no database, no rule engine, no model
inference and no actuator path. The canonical backend remains the only source of
any real record; this shell never writes to it.

Three source profiles are distinguished conceptually, and only one is implemented
here:

| Profile | Implemented here | Meaning |
|---|---|---|
| `MOCK` | **Yes — default** | Deterministic fixtures assembled in process; session-local view state; no network, no device, no scientific claim. |
| `READ_ONLY_BACKEND` | Declared, **disabled** | Strict GET-only access to an explicitly configured private loopback test backend. Disabled until isolation and request enforcement are proven. |
| Isolated backend simulator | Not implemented | A future, separately authorized context that may reuse the backend's `PumpSimulation`/`VentSimulation` services against an isolated store. Not the read-only profile and not a network service in this checkpoint. |

## 2. Page architecture

Nine pages, each a single `<section>` container rendered by a dedicated module
under `src/pages/`. Routing is hash-based (`#/overview`, `#/sensors`, …) so the
shell runs from a plain static server with no rewrite rules.

| # | Page | Contract |
|---|---|---|
| 1 | Overview | What the current profile can and cannot show; explicit limits. |
| 2 | Sensor Studio | The fifteen channels with raw value, unit, provenance, quality, timestamp, freshness and synthetic marker as separate fields. |
| 3 | Six-Journey Scenario Builder | Select one of J1–J6 and inspect its fixture; selection never issues a request. |
| 4 | AI, Rules & Component Diagnostics | Versions present, registry facts, explicit absence of a compatibility verdict. |
| 5 | Irrigation | Lifecycle states, resource/operation/command identities, three-way water accounting. |
| 6 | Ventilation A & B | Two independent window identities; no aggregate success. |
| 7 | Camera | Eight pipeline stages; non-image buffers never rendered as images; no fabricated diagnosis. |
| 8 | Alerts & Event Timeline | Intent/feedback/acknowledgement/resolution separated; timeline labelled as operation records. |
| 9 | Diagnostics & Settings | Profile, locale, theme, fixture identity, limitations, documentation paths. |

`UI_PAGE_CONTRACTS.json` is the machine-readable version of this table,
including per-page states, synthetic labels and applicable tests.

## 3. Page state model

Every page must handle the same seven states: `loading`, `ready`, `empty`,
`degraded`, `error`, `unavailable` and `stale`. They render through shared
components (`src/components/status.js`):

* `loading` — spinner state card; no partial data presented as final.
* `ready` — normal content.
* `empty` — explicit empty state; never a blank region and never a zero-filled table.
* `degraded` — content is present but flagged: an invalid or conflicting reading,
  a stale value, or an unsupported model case.
* `error` — typed source error message; no fallback to another source.
* `unavailable` — the selected profile cannot serve this page (for example
  `READ_ONLY_BACKEND` while disabled).
* `stale` — cached values retained and labelled; freshness recomputed on
  reconnect.

`SourceState` (`src/state/sourceState.js`) owns the transition rules and refuses
results tagged with an invalidated generation.

## 4. Source profiles and isolation

### 4.1 MOCK (default)

`MockSource` (`src/api/mockAdapter.js`) assembles the fixture bundle from
`src/fixtures/`. It has no network code path: `fetch` is never called. Every
value is synthetic and labelled. State is session-local; nothing persists beyond
the page session.

### 4.2 READ_ONLY_BACKEND (disabled)

`ReadOnlyBackendAdapter` (`src/api/readOnlyAdapter.js`) implements the strict
contract from `READ_ONLY_ADAPTER_ALLOWLIST.json`:

* callers name a symbolic endpoint key, never a URL;
* the adapter owns the path template and the permitted query keys;
* identifiers are validated against a per-endpoint pattern and percent-encoded;
* traversal, absolute-URL substitution, protocol-relative destinations,
  unapproved methods, unapproved query parameters and arbitrary endpoint
  execution are refused;
* redirects (`redirect: "error"`), embedded credentials and non-loopback
  origins are rejected;
* response fields that look like internal paths, configuration or secrets are
  stripped before rendering;
* every failure surfaces as a typed `SourceError`. There is no automatic
  fallback to fixtures.

The adapter is inert unless an operator supplies a private loopback origin. The
profile option in the header is present but disabled, and selecting it produces
an explicit unavailable state rather than a silent switch.

### 4.3 Profile switching

Switching profiles increments a generation counter, cancels in-flight requests
via `AbortController`, clears every source-specific datum and action, and blocks
late responses whose tag no longer matches the active profile. Provenance is
retained only as a label; data never crosses profiles.

## 5. Typed data model

### 5.1 Channels

`src/domain/channels.js` defines the fifteen channels used by the F04 node:
temperature (°C), humidity (%), pressure (hPa), soil_moisture (%VWC),
soil_temperature (°C), soil_ph (pH), soil_ec (mS/cm), soil_nitrogen,
soil_phosphorus and soil_potassium (mg/kg), illuminance (lux), raw_adc (count),
flow_pulses (count), float_low and float_high (boolean).

Unit ambiguities are recorded rather than resolved: soil EC is displayed with the
unit as recorded because the repository does not settle dS/m versus mS/cm, and
humidity is not converted to absolute humidity.

### 5.2 Readings

A reading is a flat record: `channel`, `value`, `unit`, `provenance`, `quality`,
`timestamp`, `freshness`, `synthetic`, `note`. Missing, invalid and conflicting
readings are distinct: missing is `null`; invalid and conflicting keep their
value for inspection but are never presented as trustworthy. `missingChannels()`
reports channels with no value at all.

### 5.3 Journeys

`src/domain/journeys.js` fixes the six canonical identifiers
(`open_field|greenhouse` × `plant_selected_crop|recommend_crop|monitor_existing_crop`).
Every journey declares `actuation: "none"`.

## 6. Simulator and persistence

The browser MOCK profile does **not** execute the backend's simulation services.
The pinned backend `services/pump_simulation.py` and `services/vent_simulation.py`
are SQLite-backed: they accept a store, open `BEGIN IMMEDIATE` transactions and
reconcile persisted state. A browser fixture bundle cannot claim to be those
services, and this shell does not import, reimplement or shadow them.

A future *isolated backend simulator* may reuse those services, but only inside
an explicitly isolated store and execution context, under separate authorization.
That is a distinct profile from `READ_ONLY_BACKEND`, and it is not a
network-accessible service in this checkpoint.

## 7. Irrigation semantics

The irrigation page renders a fixture operation with these separate identities:
resource (`zone-*`), operation (`op-irr-*`) and command (`cmd-irr-*`). The
lifecycle vocabulary is closed: `desired`, `authorized`, `acknowledged`,
`running`, `confirmed`, `unknown`, `expired`, `blocked`.

Water is reported as three separate quantities — reserved, delivered and
uncertain. An acknowledgement is not delivery; an unknown outcome is carried as
uncertain rather than as delivered; an expired confirmation window never becomes
a delivery claim. No control surface exists on the page.

## 8. Ventilation semantics

Windows A and B are separate resources with separate histories. `summariseWindowPair()`
reports counts and explicitly refuses an aggregate success verdict: if either
window is faulted, blocked or unknown, the pair is not reported as successful.
No open-field greenhouse ventilation control is exposed.

## 9. Camera semantics

The camera page models eight ordered stages: identity, heartbeat, capture request,
capture status, upload, image receipt, inference, diagnosis. Rendering rules:

* a buffer whose kind is `non-image-buffer` renders as a labelled placeholder,
  never as an image;
* an image receipt renders a labelled receipt card, not a decoded photograph;
* inference and diagnosis render “not performed” / “not available” unless a
  fixture explicitly supplies them;
* the durable capture blocker (`CAPTURE_ADMISSION_BLOCKER`) is displayed, not
  bypassed.

## 10. Alerts and timeline

Alerts expose `intent`, `feedback`, `acknowledged`, `resolved`, `expired`,
`duplicate` and `unknown_offline` as separate states. Duplicate records share the
same alert id and are marked duplicate rather than merged. Severity carries a
`severitySource` of `synthetic` or `reported`; synthetic severity is never mixed
into a list of real faults without a visible separator. No notification delivery
is attempted.

The timeline is explicitly a view of operation records. `orderTimeline()`
sorts by timestamp, preserves ties in arrival order, and states its limitation:
ingest-side, device-side and backend-internal events are not represented.

## 11. Accessibility and responsive behaviour

* Semantic landmarks: banner header, labelled navigation, one main region,
  contentinfo footer.
* Skip link as the first focusable element.
* Visible `:focus-visible` outline with a three-pixel ring.
* Status conveyed by text and icon, not colour alone.
* `prefers-reduced-motion` disables transitions and animations.
* `prefers-contrast: more` strengthens borders.
* Responsive breakpoints at 40 rem and 30 rem; the layout collapses to a single
  column on narrow screens.
* Keyboard operation: native links and buttons only; no custom key handling that
  traps focus.
* No external font downloads; a system font stack is used.

## 12. Localization

English is the authored default. Arabic is provided for shell chrome (navigation,
labels, state messages, page titles) and switches `lang`/`dir` on the document
element, producing RTL layout through CSS logical properties. Product data,
fixture values and long-form prose remain English; the shell does not claim full
localization.

## 13. Verification performed

`npm test` runs 55 dependency-free unit and structural tests under Node's built-in
test runner. They cover domain vocabularies, fixture invariants, the read-only
adapter's refusal rules, profile invalidation, locale/theme behaviour, the static
structure of the shell, and the documentation contracts. A jsdom-based render
smoke test was executed separately to confirm that all nine pages render without
throwing; it is recorded in `evidence/P3-02/` and is not browser evidence.

No browser engine was available in this environment (see `evidence/P3-02/04_TOOLCHAIN.md`);
therefore no visual, interaction or assistive-technology acceptance is claimed.
