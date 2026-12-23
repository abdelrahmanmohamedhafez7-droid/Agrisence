# UX-R5 resume ledger

NOT an acceptance record. Read this first when continuing.

| Item | Value |
|---|---|
| Branch | `arena/fd54290f-agrisence` (the only branch this session may push) |
| Entry commit / tree | `946336e22a003441e6f3e128c14ae3ced0c2a993` / `2885a46c2994ee87afe90ab3ce587c29554f98df` |
| Last code commit pushed and read back | `39a7cdd9e1ebef9d99f1c3d29398fe3361aff819`, tree `1f98588ca80c1284139cc211fdc9c2ba8379109e` |
| Worktree at that commit | clean, apart from this ledger (committed right after it) |

## Slices

| # | Slice | State | Commit |
|---|---|---|---|
| 1 | Plant health and camera | done | `d2517c57beedfdd8bb390b783aa8c0b8fbc5d17e` |
| 2 | Alerts | done | `fc5aa65b4526c17f6ef43f41d09a55d1bd758976` |
| 3 | Irrigation | done, one commit with 4 because they share `ControlPage` | `39a7cdd9e1ebef9d99f1c3d29398fe3361aff819` |
| 4 | Ventilation | done | `39a7cdd9e1ebef9d99f1c3d29398fe3361aff819` |
| 5 | Shared 3D, browser pass, packet | picture is on both control pages (same commit); browser pass and packet not done | |

## Tests on the slice 3 and 4 code

| Check | Result |
|---|---|
| `npx tsc -b` | clean |
| `npx vitest run` | 295 passed, 0 failed (25 files) |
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

Slice 5: write `ux_r5/acceptance.mjs` (short, text and JSON only), run it with the farm on 8127 and the notebook on 8098, fix what it finds, then write `UX_R5_PACKET.md`. Stop before UX-R6.
