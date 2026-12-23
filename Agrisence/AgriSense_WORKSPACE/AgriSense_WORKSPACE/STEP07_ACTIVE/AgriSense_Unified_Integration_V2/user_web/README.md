# AgriSense · Field Notebook (`user_web/`)

The grower-facing product shell: what a farm's own account sees and does. It is independent
of `engineering_gui/` (the studio), which is unchanged and still runs on its own.

```sh
npm ci                     # reproducible: the lockfile is committed
npm test                   # interface controls (vitest, jsdom)
npm run build              # type-check + production build into dist/
node --test server/__tests__/   # BFF session and proxy controls

NOTEBOOK_UPSTREAM=http://127.0.0.1:5197 \
NOTEBOOK_PORT=5198 NOTEBOOK_HOST=127.0.0.1 \
NOTEBOOK_DIST=$PWD/dist node server/main.mjs
```

`NOTEBOOK_UPSTREAM` must be loopback. The notebook and its BFF are served on **one** origin;
the browser is never given a backend address and there is no CORS header in the product.

## What the browser is allowed to ask for

Only the routes in `server/bff.mjs`'s table, and only in the shapes in `src/api/contract.ts`:

| browser route                     | upstream call                              |
|-----------------------------------|--------------------------------------------|
| `POST/DELETE/GET /api/bff/session`| `/api/v1/g01/sessions`, `/sessions/current`, `/me` |
| `GET  /api/bff/context`           | `/api/v1/g01/me` (memberships)             |
| `GET  /api/bff/capture-requests`  | `/api/v1/captures/requests?farm&plot`      |
| `POST /api/bff/captures`          | `/api/v1/captures` (multipart, bounded)    |
| `GET  /api/bff/captures/:id`      | `/api/v1/captures/:id`                     |
| `POST /api/bff/captures/:id/inference` | `/api/v1/captures/:id/inference`      |
| `GET  /api/bff/alerts`, `/alerts/summary` | `/api/v1/alerts`, `/alerts/summary` |
| `POST /api/bff/alerts/:id/{acknowledge,resolve}` | `/api/v1/alerts/:id/…`         |
| `POST /api/bff/journeys`          | `/api/v1/workflow/evaluate`                |

Anything else under `/api/**` is a 404 and never reaches the farm — including `/api/v1/**`.

## Session model

* one opaque 32-byte random id per sign-in, in an `HttpOnly` `SameSite=Strict` host-only
  cookie (`Path=/`, no `Domain`, `Secure` when the deployment is https);
* the farm's bearer token lives only in the server process's memory, keyed by that id;
* the session dies when G01 says its token is gone (401), when it is revoked
  (`DELETE /api/bff/session` calls `/api/v1/g01/sessions/current` first), or when its TTL
  passes; every one of those is a control in `server/__tests__/bff.test.mjs`;
* the backend remains authoritative for every scope decision: the BFF forwards the token and
  passes the farm's 403/404/422 through rather than deciding.

## What this shell does **not** pretend to do

* **Readings and charts.** Only readings the farm accepted, for one named plot. A gap stays a gap,
  and a plot without readings says so.
* **Reports.** The page is composed from records the farm already holds, for one account and one
  plot. The browser's own print window makes the PDF; nothing is created on the server.
* **Irrigation and ventilation.** Practice only. No route can move water or air. A practice amount
  is calculated from the recorded pump time, and is never called a measured delivery.
* **Simulation.** It writes only to the practice plot, only for the main owner's account, and only
  after a click.
* **Accounts.** The main owner adds people and gives them a first password. There is no sign-up,
  invitation or password-reset message.
* **Notes in the crop guide.** The farm has no field for them, so a note stays on the device and
  says so.

## Dependencies (exact, audited)

| package | version | why |
|---|---|---|
| `react`, `react-dom` | 18.3.1 | the approved stack; no advisories |
| `@fontsource-variable/readex-pro` | 5.3.1 | OFL-1.1 face covering Arabic and Latin, bundled locally (no CDN at runtime) |
| `three` | 0.188.0 | MIT WebGL renderer for the procedural farm scene; its own lazy chunk (`src/scene/`) |
| `vite` | 7.3.8 | esbuild ≥0.27, past GHSA-67mh-4wv8-2f99 |
| `@vitejs/plugin-react` | 5.2.0 | peer-compatible with vite 7 |
| `typescript` | 5.9.3 | type-checking only |
| `vitest` | 5.1.2 | tinypool 2.2, past GHSA-* in 2.1.x |
| `jsdom` | 31.3.0 | DOM for the interface controls |
| `@testing-library/react` / `dom` | 16.3.3 / 10.4.2 | assertions on the rendered DOM |
| `@types/react` / `@types/react-dom` / `@types/node` | 18.3.33 / 18.3.7 / 22.20.8 | types |
| `@playwright/test` | 1.55.1 | screenshot evidence; first release past GHSA-7mvr-c777-76hp |

`npm audit` on this tree after those pins: **0 vulnerabilities** (the earlier `vite@5.4.11` +
`vitest@2.1.8` draft had 3 critical / 2 moderate in dev-only transitive packages, and was
replaced rather than accepted).
