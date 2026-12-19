# AgriSense Engineering Studio — P3 engineering GUI

A standalone review shell for the AgriSense AI V1 engineering GUI lane. It is
deliberately small: semantic HTML, native ES modules, one stylesheet set, no
framework and **zero runtime dependencies**.

> **Not production software.** In MOCK it renders invented fixtures. In
> SIMULATION it talks to a **local loopback backend** through its own proxy, and
> every value on screen then comes from that backend or is marked unavailable.
> It performs no measurement and no actuation, delivers no notification, and
> never contacts a device, a broker or a public endpoint.

## Quick start — two different modes

Requirements: Node.js 20 or newer. The studio itself needs **no package
installation**; the backend mode additionally needs Python 3.12 with the
backend's dependencies (see `docs/M3/central_integration/m4b05/OWNER_LOCAL_VERIFICATION_R1.md`).
The full user and integration guide is
[`ENGINEERING_STUDIO_USER_AND_INTEGRATION_GUIDE.md`](ENGINEERING_STUDIO_USER_AND_INTEGRATION_GUIDE.md);
the browser-qualification boundary is documented in
[`tests/browser/README.md`](tests/browser/README.md).

### MOCK only — fixtures, no backend, no network

```bash
cd engineering_gui
node serve.mjs            # or: PORT=9000 node serve.mjs
```

Open <http://127.0.0.1:8080>. Every page renders deterministic fixtures; the
SIMULATION and HARDWARE_MONITORING profiles are shown as unavailable, with the
reason, rather than approximated. `/api/**` answers `503` and substitutes
nothing.

### SIMULATION — the real backend and the real stores

```bash
cd engineering_gui
AGRISENSE_PYTHON=/path/to/.venv/bin/python node scripts/launch_local.mjs
```

The launcher creates one private allocation (`$AGRISENSE_STUDIO_STATE`, default
`~/.local/state/agrisense-studio`), provisions a local operator account
(`0600`, never in Git), installs the durable scheduler schema, starts uvicorn on
a free loopback port, then starts this studio and prints both URLs. Add
`--scheduler-once` to run exactly one durable worker cycle before handing over.

In this mode the studio:

* forwards only the routes declared in `lib/proxy_policy.mjs` — an allowlist of
  `METHOD /path` templates with declared query parameters — and refuses
  everything else without opening a socket to the backend;
* attaches the operator's session server-side, so no credential reaches browser
  code or browser storage; the trusted-adapter secret is attached only on the
  three routes G01 classifies `TRUSTED_INTERNAL_ENFORCED`;
* serves the capture (G03) and alert (G04) lifecycles through the smallest
  authorized adapters: pending capture requests, durable upload receipts,
  registered inference execution, alert read/sync/acknowledge, outbox read;
* starts no worker and mints no capture request. Durable execution belongs to
  `python -m services.g02 --root <allocation> --environment broker --once`,
  and the studio only reads what it produced.

The server binds loopback only; there is no public-bind escape hatch, because an
environment variable is not separate authorization. A non-loopback `HOST` fails
at startup, and a non-loopback `AGRISENSE_API_ORIGIN` is refused rather than
rewritten.

To run the studio tests (no backend needed):

```bash
npm test          # node --test tests/*.test.mjs
```

`npm start` is an alias for `node serve.mjs`; `npm run qualify` is an alias for
`node scripts/launch_local.mjs`.

## What is on screen

Nine pages, reachable from the navigation bar or the URL hash:

1. Overview
2. Sensor Studio
3. Six-Journey Scenario Builder
4. AI, Rules & Component Diagnostics
5. Irrigation
6. Ventilation A & B
7. Camera
8. Alerts & Event Timeline
9. Diagnostics & Settings

Each page states its data source and provenance in the footer. Every status is
shown with a text label and an icon, never by colour alone.

## Source profiles

| Profile | State | Behaviour |
|---|---|---|
| `MOCK` | Always available | Deterministic fixtures assembled in process; session-local view state; no network. |
| `SIMULATION` | Available when the proxy holds a verified session to a loopback backend | Reads the backend's own data; every listed action is a real request the backend may refuse, with the status and the service's answer shown verbatim. |
| `HARDWARE_MONITORING` | Unavailable | Requires enrolled hardware. Read-only by construction; no device exists, so the profile states its reason instead of pretending. |

There is no automatic fallback between profiles. A failed read-only request is
reported as an error; fixtures are never substituted for it.

## Data rules

* Missing readings stay missing and render as an em dash — never zero.
* Raw values keep their recorded units; no conversion is invented for CO₂, PPFD,
  litres, tank level or physical position.
* Reserved, delivered and uncertain water are separate quantities.
* A command acknowledgement is not delivery confirmation.
* A non-image buffer is never displayed as a photograph.
* No diagnosis is fabricated.

## Security posture

* No credentials, tokens or host configuration are embedded in source.
* The static server serves only files inside this directory and refuses
  traversal, encoded separators and dotfiles.
* The read-only adapter refuses non-loopback origins, embedded credentials,
  redirects, unapproved methods and unapproved query parameters.
* `config.example.json` shows the shape of a future isolated test configuration;
  it contains no real values and the shell does not read it.

## Files

```
index.html            semantic shell and nine page containers
src/main.js           bootstrap and wiring
src/router.js         hash routing
src/locale.js         EN/AR messages and direction
src/theme.js          light/dark switching
src/api/               profiles, mock source, read-only adapter, errors
src/domain/            channels, journeys, states, forbidden conversions
src/state/             source state machine, timeline ordering
src/components/        accessible DOM builders
src/pages/             one renderer per page
src/fixtures/          deterministic fixtures
assets/                tokens, layout, components, page styles
tests/                 unit and static tests
serve.mjs              dependency-free static server
config.example.json    configuration shape (no real values)
```

## بدء سريع (باللهجة المصرية)

بدء التشغيل:

```bash
cd engineering_gui
node serve.mjs
```

بعدها افتح المتصفح على `http://127.0.0.1:8080`. لا يحتاج التشغيل لأي تثبيت —
المشروع لا يحوي أي اعتمادية خارجية.

إذا رغبت تشغيل الاختبارات:

```bash
npm test
```

ملاحظات مهمة:

- الصفحة الافتراضية "Overview" بتقول بوضوح إن كل الأرقام هتظهر معبرة عن
  "fixture" وليس قياس فعلي. لا ينبغي استخدام أي قيمة هنا في قرار زراعي.
- زر تبديل المصدر بيوجد في الشريط العلوي وفيه ثلاث حالات: **MOCK** (قوالب
  تاريخية، مفيش أي اتصال بالشبكة)، **SIMULATION** (الباك-إند الحقيقي في تخصيص
  معزول، والمدخلات معلنة إنها صناعية، ومفيش أي أمر فيزيائي)، و
  **REAL HARDWARE MONITORING** (قراءة فقط، ومش متاحة غير لما يكون فيه
  هاردوير مسجّل فعلاً — وهنا بتظهر معطلة مع سببها المكتوب). مفيش تحويل تلقائي
  بين الحالات، ولو الباك-إند وقع بتظهر رسالة الخطأ وانت اللي تختار.
- التبديل بين الإنجليزية والعربية بيتم زر بجانب زر الثيم؛ الاتجاه بيتغير
  للاتجاه الصحيح مع الحفاظ على ترتيب الأرقام كما هي.
- لو حدث خطأ في الصفحة، زر "Retry" بيعيد تحميل القوالب نفسها؛
  مفيش أي حاجة لفتح خادم خارجي.

## M4-B05 integration (wave after the P3 shell)

The shell is no longer fixture-only. It now runs against the actual integrated backend
through a same-origin proxy, in three profiles:

| Profile | Source | Writes |
|---|---|---|
| `MOCK` | historical fixtures | none |
| `SIMULATION` | the real backend, isolated allocation, declared synthetic inputs | journeys, ingestion, upload inference, readings-buffer reset |
| `REAL HARDWARE MONITORING` | the real backend, read-only | refused before the request; unavailable without enrolled hardware |

Start everything with one command:

```bash
npm run qualify     # provisions a local operator account (0600, outside Git), starts backend + studio
npm test            # 193 unit/DOM cases
npm run test:browser   # 24 real-browser cases (needs tests/browser dependencies)
```

Documents:

- `docs/M3/central_integration/m4b05/OWNER_LOCAL_VERIFICATION.md` — prerequisites, start/stop, walkthrough, troubleshooting.
- `docs/M3/central_integration/m4b05/CP04_INTEGRATED_QUALIFICATION.md` — requirement → test map and the findings.
- `docs/M3/central_integration/m4b05/M4_B05_S01_RECORD.md` — checkpoint ledger, capability reconciliation, deviations.
- `tests/browser/README.md` — how the browser qualification runs, including offline Chromium.
