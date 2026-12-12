# F03 and F04 — Reset confirmation and alert-filter selectors

## F03 — Reset confirmation

The failing selector `.reset-confirm text=Confirm reset` mixed CSS and Playwright text-selector syntax. It was replaced with a scoped role locator:

```js
page.locator(".reset-confirm")
  .getByRole("button", { name: "Confirm reset", exact: true })
```

The Cancel path uses the same scoped role locator with `Cancel`. The complete behavior test is retained: non-default search and channel selection, journey selection, cancel preserves state, reopen, confirm clears search/channel/journey, locale and theme remain unchanged, and no non-GET or external request is issued.

The prior run reached the Confirm step after Cancel had passed; that run does not prove the Confirm path. The corrected test asserts the Confirm path explicitly.

## F04 — Alert filters

The failing selector `#page-alerts text=Clear filters` was replaced with:

```js
page.locator("#page-alerts")
  .getByRole("button", { name: "Clear filters", exact: true })
```

The test now selects a real supported filter (`severity=fault`), verifies the selected value and the corresponding single-alert result, clears it, verifies the full bundle is restored, then repeats with the lifecycle filter (`lifecycle=resolved`). Resource and event-type filters remain visibly disabled because the fixture does not expose those fields; no unavailable metadata is fabricated.

The full selected bundle remains distinct from the filtered list and from the timeline, which intentionally shows the full selected bundle.
