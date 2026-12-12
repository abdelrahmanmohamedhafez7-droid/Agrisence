# F02 — Root hash and back/forward navigation

## Observed failure

`tests/browser/qualification.spec.mjs`, test “back and forward navigation restore pages”, failed on desktop and mobile.

The trace showed:

1. Initial URL `http://127.0.0.1:<port>/`
2. Click Sensor Studio → `http://127.0.0.1:<port>/#/sensors`
3. `page.goBack()` → `http://127.0.0.1:<port>/`
4. `#page-overview` remained hidden; the router retained `sensors`.

## Root cause

`pageFromHash()` returned `null` for an empty hash. `Router.syncFromLocation()` only changed the active page when the parsed value was truthy, so returning to the root URL left the previous page active.

## Correction

`pageFromHash()` now resolves `""` and `"#"` to `overview`. Known `#/<page>` hashes continue to resolve normally. An unrelated fragment such as `#/unknown` still returns `null`; `syncFromLocation()` leaves the current page in place rather than treating every non-route fragment as a navigation instruction.

The existing browser test retains its original expectations and adds explicit assertions that only the restored page is visible and that the matching navigation link carries `aria-current="page"`. No test was weakened to hide the defect.

## Focused regression

`tests/router.test.mjs` adds three controls:

- root and known hashes resolve correctly;
- `syncFromLocation()` restores Overview from `""` and `"#"`, then returns to Sensor Studio for `#/sensors`;
- `#/unknown` does not displace the current page.
