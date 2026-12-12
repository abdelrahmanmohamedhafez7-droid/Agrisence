# Preserved owner-side browser failure evidence

The owner-side campaign against `33bc78c810a7c854773181706f887ff4b76d58b6` measured 48 of 56 browser cases passing on the first pass. The eight failures were four distinct groups, each reproduced in both desktop and mobile projects:

1. `tests/browser/download.spec.mjs` — broad `#page-sensors table tbody tr` locator counted 36 rows instead of 15.
2. `tests/browser/qualification.spec.mjs` — back/forward navigation left the Overview page hidden after returning to the root URL.
3. `tests/browser/qualification.spec.mjs` — invalid selector `.reset-confirm text=Confirm reset`.
4. `tests/browser/qualification.spec.mjs` — invalid selector `#page-alerts text=Clear filters`.

These failures are retained as historical facts. The corrected candidate is not reported as passing browser qualification; the owner-side requalification remains outstanding. No raw private Windows paths, usernames or complete trace archive are committed.
