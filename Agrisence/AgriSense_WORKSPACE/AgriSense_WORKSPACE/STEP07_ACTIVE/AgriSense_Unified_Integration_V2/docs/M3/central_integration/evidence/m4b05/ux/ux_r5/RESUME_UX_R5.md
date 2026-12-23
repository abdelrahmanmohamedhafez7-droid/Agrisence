# UX-R5 resume ledger

NOT an acceptance record. Read this first when continuing.

| Item | Value |
|---|---|
| Branch | `arena/fd54290f-agrisence` (the only branch this session may push) |
| Entry commit / tree | `946336e22a003441e6f3e128c14ae3ced0c2a993` / `2885a46c2994ee87afe90ab3ce587c29554f98df` |
| Last code commit pushed and read back | `fc5aa65b4526c17f6ef43f41d09a55d1bd758976`, tree `ebf7ef1976949f94993b1e67ae0fc57903e96785` |
| Worktree at that commit | clean, apart from this ledger (committed right after it) |

## Slices

| # | Slice | State | Commit |
|---|---|---|---|
| 1 | Plant health and camera | done | `d2517c57beedfdd8bb390b783aa8c0b8fbc5d17e` |
| 2 | Alerts | done | `fc5aa65b4526c17f6ef43f41d09a55d1bd758976` |
| 3 | Irrigation | not started | |
| 4 | Ventilation | not started | |
| 5 | Shared 3D, browser pass, packet | not started | |

## Tests on the slice 2 code

| Check | Result |
|---|---|
| `npx tsc -b` | clean |
| `npx vitest run` | 286 passed, 0 failed (25 files) |
| `node --test server/__tests__/*.test.mjs` | 181 passed, 0 failed |
| `npm run build` | ok |
| Live calls through the bridge, throwaway farm | sync, acknowledge, wrong version 409, close refused 409 `NO_RECOVERY_EVENT`, viewer 403 twice |
| Browser | not run yet in R5 |

Changed paths in slice 2, under `user_web/`: `server/bff.mjs`, `server/__tests__/bff.test.mjs`, `src/api/contract.ts`, `src/i18n/alerts.ts` (new), `src/i18n/catalogue.ts`, `src/i18n/crops.ts`, `src/i18n/leaf.ts`, `src/pages/Alerts.tsx`, `src/pages/Simulation.tsx`, `src/styles/ux.css`, `src/__tests__/alerts.test.tsx`.

## Facts found on a throwaway farm (real services)

- `services.g02 --install` is needed before capture requests can exist. One worker cycle then makes one request.
- The request stays `pending_consumer` in the request list after its photo was stored. The capture history (`requestId`) is what says it has been answered.
- A stored capture accepts JPEG only (`MEDIA_TYPE_NOT_ACCEPTED` for PNG). The one-off check accepts JPEG and PNG.
- A second, different photo for the same request is refused: `CAPTURE_CONFLICT`.
- `alerts/sync` returns 200 with everything skipped as `P7_REUSE_UNAVAILABLE` when commit `dbad70eb21ea8e12644b78b600b69e34ee35cf97` is not in the clone. Before slice 2 the page read as "nothing wrong"; it now says how many records could not be used.
- With that commit present (read-only fetch, no ref) the same farm admits two alerts, both S2, with no notification.
- The scheduler's records come back in a separate `g02` block of the sync answer, and a repeat sighting is marked `duplicate`. The bridge ignored the first and would have counted the second as new. Both are fixed.
- A problem recorded too long ago is refused as `FACT_STALE_REFUSED`. The page now says so instead of "nothing new".

## For Central (backend, not changed here)

- G04: `P7_REUSE_UNAVAILABLE` when the pinned commit is missing from a clone. The farm answers 200 with no alert.
- G04: closing an alert needs a recorded scheduler recovery for the same job. No way to close a photo alert (`inference_degraded`) was seen. Not proven impossible.

## Next action

Slice 3: read `src/pages/Controls.tsx` (`IrrigationPage`), `src/components/Watering.tsx`, `src/__tests__/control.test.tsx` and the irrigation routes in `server/bff.mjs` against part C of the directive. Write failing tests only for real gaps, then fix.
