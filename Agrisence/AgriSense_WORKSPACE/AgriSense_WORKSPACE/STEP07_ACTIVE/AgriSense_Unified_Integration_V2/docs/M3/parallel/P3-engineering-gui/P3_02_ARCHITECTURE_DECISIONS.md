# P3-02 — Architecture Decisions

**Checkpoint:** `P3-02_UX_AND_ARCHITECTURE`
**Status:** design record. Decisions describe what this checkpoint implements;
they are not approvals and they do not alter backend behaviour.

## AD-01 — One static shell, no framework

The shell is a single-page application built from native ES modules and semantic
HTML. No framework, bundler or runtime dependency is introduced. Static files
are served by a ~120-line dependency-free Node server (`serve.mjs`) or opened
directly from the filesystem. This keeps the review surface small enough to read
in full and avoids a build step that could silently change what is reviewed.

**Consequence:** the shell cannot rely on a dev-server module graph; every import
uses an explicit `.js` specifier, and the test suite asserts that no source file
reaches the network.

## AD-02 — No second backend

The shell does not implement a server-side data layer, a database, a rule engine
or a model runner. Fixtures are assembled in process by `MockSource`. The
canonical FastAPI application remains the only authority for real records.

**Consequence:** no endpoint duplication, no shadow registry and no shadow
actuation state machine.

## AD-03 — MOCK is the default and the only enabled profile

`ProfileController` starts with `MOCK`. `READ_ONLY_BACKEND` is declared in the
selector but disabled; attempting to enable it produces an explicit unavailable
state. This satisfies the requirement that the default profile makes no network
request and claims nothing about devices or science.

## AD-04 — Read-only access is symbolic, not URL-shaped

The read-only adapter exposes eighteen symbolic endpoint keys that map to the
eighteen proposed GET templates. Callers never construct URLs. The adapter owns
the path template, the permitted query keys and the identifier rules.

**Consequence:** the "arbitrary endpoint" and "user-supplied path" hazards are
removed by construction rather than by convention.

## AD-05 — Identifier and destination validation

Identifiers must match a per-endpoint pattern drawn from a conservative
character set (`[A-Za-z0-9._:-]`, with further restrictions for day values and
operation ids). Traversal segments, slashes, backslashes, query/fragment
characters, percent-encoded separators and null bytes are refused. Origins must
be loopback (`127.0.0.1`, `localhost`, `::1`), must carry no credentials, no base
path and no query or fragment. Redirects are refused at the fetch level.

**Consequence:** a compromised or confused caller cannot turn the read-only
adapter into a proxy.

## AD-06 — Profile switching cancels and clears

Each request is tagged with the profile and a generation counter. A switch
increments the counter, aborts outstanding requests and clears source-specific
state before rendering. Late responses are discarded by `SourceState.apply()`,
which throws `STALE_RESPONSE` rather than merging data across profiles.

## AD-07 — Simulator persistence correction

An earlier draft described the backend simulation services as pure in-process
state machines with no database. That statement was wrong and is corrected here
and in `P3_ARCHITECTURE_PROPOSAL.md`.

The pinned sources show:

* `services/pump_simulation.py` — `PumpSimulation` (line 540) accepts a store
  (line 547); reconciliation and transaction operations use SQLite, including
  `BEGIN IMMEDIATE` (`_reconcile_resource`, `_persist`).
* `services/vent_simulation.py` — explicit SQLite lifecycle documentation;
  `VentSimulation` (line 336) accepts a store (line 344) and performs multiple
  `BEGIN IMMEDIATE` transactions.

Three concepts are therefore kept distinct:

| Concept | Persistence | Status in this checkpoint |
|---|---|---|
| A. Browser MOCK profile | None — deterministic fixtures and session-local view state | Implemented |
| B. Isolated backend simulator | Uses the real services against an explicitly isolated store | Not implemented; future, separately authorized |
| C. `READ_ONLY_BACKEND` | Strict GET-only; no writes by definition | Declared, disabled |

The browser MOCK profile does not execute `PumpSimulation` or `VentSimulation`,
does not claim to, and does not reproduce their state tables. A future reuse of
those services belongs to concept B and requires an isolated store, validated
service configuration and a separate execution context. It is not a
network-accessible simulation service and it is not the read-only profile.

## AD-08 — No duplicated scientific logic

Rule evaluation, model inference and the four refused conversions
(`co2_ppm_from_raw`, `ppfd_from_lux`, `litres_from_pulses`, `tank_percentage`)
are not reimplemented in JavaScript. `src/domain/derived.js` makes the refusal
executable: asking for a forbidden conversion throws instead of returning an
approximation.

## AD-09 — Locale mechanism, not a localization claim

`LocaleController` switches `document.documentElement.lang` and `.dir`, applies
translations from a single message dictionary, and persists the choice in
`sessionStorage`. Arabic is authored for shell chrome; the coverage counter
reports how many authored strings are translated, and the UI states plainly that
long-form prose and fixture data remain English.

## AD-10 — Tokens and status semantics

Colours are declared once in `assets/tokens.css` as semantic tokens and consumed
by class. Status elements always render a text label plus an icon glyph, so
colour-blind and forced-colours rendering retain meaning. Light and dark themes
are `data-theme` overrides of the same tokens.

## AD-11 — Hash routing

`Router` maps `#/overview` … `#/settings` to the nine page containers and falls
back to Overview for unknown fragments. Hash routing requires no server rewrite
rules and preserves browser back/forward behaviour.

## AD-12 — Fixture contract

`SCENARIO_FIXTURE_CONTRACT.json` is the normative description of the fixture
surface: reading fields, quality cases, the six journey mappings, and the
irrigation, ventilation, camera, alert and recovery fixtures. Tests assert that
the implementation matches the contract rather than merely resembling it.

## AD-13 — Test strategy and its limits

Verification is layered:

1. **Unit tests** for domain vocabularies, fixture invariants, adapter refusal
   rules, profile invalidation and locale/theme behaviour (`npm test`, 55 tests).
2. **Static structure tests** for the shell's HTML, CSS tokens, absence of
   network calls outside the adapter, and absence of runtime dependencies.
3. **DOM render smoke test** executed separately with jsdom to confirm that all
   nine pages render without throwing.

A DOM stub is not a browser. No visual regression, interaction timing,
responsive-layout rendering or assistive-technology pass is claimed. Those remain
browser gates (see `evidence/P3-02/04_TOOLCHAIN.md`).

## AD-14 — Explicitly out of scope

* Any backend route, schema, migration or registry change.
* Any real actuator control, preplant actuation or open-field ventilation.
* Any model inference or scientific computation in JavaScript.
* Any network-accessible simulation service.
* Any production deployment, credentials or owner-data access.
