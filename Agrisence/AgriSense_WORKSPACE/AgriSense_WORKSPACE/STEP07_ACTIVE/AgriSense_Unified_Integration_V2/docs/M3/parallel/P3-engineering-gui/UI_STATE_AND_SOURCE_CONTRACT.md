# UI State and Source Contract

**Scope:** `engineering_gui/` only. This contract defines what the shell may
display, how values move from a source to a page, and what happens when that
movement fails. It is not a backend API contract.

## 1. Source profiles

### 1.1 `MOCK`

* Default; enabled without a separate authorization.
* Data: deterministic fixtures under `src/fixtures/`.
* Network: none. The source adapter contains no `fetch` call.
* State: session-local; nothing is written outside the page.
* Claim: every value is synthetic; no scientific, agronomic or safety conclusion
  may be drawn.

### 1.2 `READ_ONLY_BACKEND`

* Disabled in this build.
* Permitted operations: the eighteen allowlisted GET templates only.
* Origin: an explicitly configured private loopback test backend.
* Data: synthetic test data in an isolated store; never owner data.
* Claim: strict read-only transport; no mutations, no inference POST, no
  synthetic ingestion, no arbitrary host or path, no credentials in frontend
  source.
* Failure: explicit typed error. There is **no** automatic fallback to fixtures.

### 1.3 Isolated backend simulator (not implemented)

A future profile may reuse the backend's `PumpSimulation` and
`VentSimulation` services against an isolated store. Those services are
SQLite-backed and are not executed by this shell. Reuse requires a validated
service configuration and a separate authorization; it is not a network service
in this checkpoint and it is not `READ_ONLY_BACKEND`.

## 2. Value contract

Every displayed reading carries the following fields, in this order:

| Field | Type | Rule |
|---|---|---|
| `channel` | string | One of the fifteen channel ids. |
| `value` | number, boolean or `null` | `null` when missing; never zero-filled. |
| `unit` | string | From the channel definition; never invented. |
| `provenance` | enum | `synthetic`, `fixture`, `device`, `derived` or `unverified`. |
| `quality` | enum | `good`, `degraded`, `stale`, `invalid`, `conflict`, `missing`, `unknown`. |
| `timestamp` | ISO string or `null` | Source timestamp; `null` when absent. |
| `freshness` | enum | `fresh`, `stale` or `unknown`, computed against the fixture as-of time. |
| `synthetic` | boolean | `true` for every fixture value. |
| `note` | string or `null` | Optional provenance or unit caveat. |

Missing, invalid and conflicting are distinct states:

* **missing** — no value; renders an em dash; never zero.
* **invalid** — a value is present but outside the channel's plausible envelope;
  it is retained for inspection and flagged.
* **conflict** — more than one source disagrees; no winner is chosen and no
  average is computed.

## 3. Journey contract

Six identifiers, fixed by `JOURNEY_IDS`:

| Identifier | Environment | Intent |
|---|---|---|
| `open_field:plant_selected_crop` | open field | plant selected crop |
| `open_field:recommend_crop` | open field | recommend crop |
| `open_field:monitor_existing_crop` | open field | monitor existing crop |
| `greenhouse:plant_selected_crop` | greenhouse | plant selected crop |
| `greenhouse:recommend_crop` | greenhouse | recommend crop |
| `greenhouse:monitor_existing_crop` | greenhouse | monitor existing crop |

Every journey declares `actuation: "none"`. Selecting a journey changes local
view state only; it never issues a request and never authorizes an action.

## 4. Profile switching contract

On switch:

1. abort every in-flight request;
2. increment the generation counter;
3. clear data, error and action state for the new profile;
4. retain only a provenance label describing what was last shown;
5. render an explicit loading or unavailable state until the new source answers.

A response is accepted only if its profile and generation match the current
values. Anything else is discarded with `STALE_RESPONSE`; it is never merged into
the new profile's data.

## 5. Error taxonomy

| Code | Meaning | UI treatment |
|---|---|---|
| `PROFILE_DISABLED` | Profile cannot be enabled in this build | Unavailable state; no fallback. |
| `PROFILE_UNAVAILABLE` | Profile not configured | Unavailable state. |
| `UNKNOWN_ENDPOINT` | Symbolic key not on the allowlist | Error state; request never issued. |
| `INVALID_IDENTIFIER` | Identifier failed pattern or traversal checks | Error state naming the identifier rule. |
| `NON_LOOPBACK_ORIGIN` | Origin is not loopback or carries credentials | Unavailable state; adapter inert. |
| `REDIRECT_REFUSED` / `NETWORK` / `HTTP_STATUS` | Transport or status failure | Error state with the status; no fixture fallback. |
| `ABORTED` | Cancelled or timed out | Request discarded; previous state retained. |
| `STALE_RESPONSE` | Response from an invalidated generation | Discarded silently; state unchanged. |
| `FORBIDDEN_CONVERSION` | A refused conversion was requested | Never rendered; error logged. |

## 6. Provenance and ordering

Every page footer states the source, bundle identifier, as-of time and
provenance. The timeline component states its ordering limitation and reports
tied timestamps rather than inventing a total order.

## 7. What the contract forbids

* Rendering a non-image buffer as an image.
* Rendering an actuator control.
* Aggregating independent window failures into a success.
* Merging reserved, delivered and uncertain water into one figure.
* Claiming a diagnosis without a diagnosis record.
* Claiming notification delivery.
* Substituting a different model when a requested model is unsupported.
* Converting raw ADC, lux, pulse counts or two floats into another quantity.
