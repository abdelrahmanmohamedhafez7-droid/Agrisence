# P3-03A — Interaction and accessibility evidence

**Recorded:** 2026-12-12

## 1. Repository test

`engineering_gui/tests/interaction.test.mjs` asserts the source-level invariants
that protect these behaviours:

```
$ node --test tests/interaction.test.mjs
# tests 9
# pass 9
# fail 0
```

The file also contains a DOM-level exercise that is skipped when `jsdom` is not
installed, because `jsdom` is not a package dependency and must not be added
implicitly. In this environment the DOM-level exercise was run separately with a
scratch harness outside the repository (see §2).

## 2. DOM harness (scratch, not part of the package)

A jsdom 24.1.3 harness loaded `index.html` with `runScripts: "outside-only"`,
installed the document/window globals, and imported `src/main.js` directly.
Route `#/sensors` was rendered; no network call was made.

Observed results:

| Check | Result |
|---|---|
| Exactly one page visible; eight hidden | pass (`page-sensors` visible) |
| Typing `temp` into `[data-focus-key="sensor-search"]` keeps the typed value | pass (`"temp"`) |
| Focus returns to the rebuilt filter input after the re-render | pass |
| Caret/selection preserved by `restoreFocus` | implemented; not separately asserted because the harness types programmatically |
| Clicking a channel row exposes its field table | pass (`raw value` present) |
| `aria-pressed` on the rebuilt channel button is `true` | pass |
| Locale toggle sets `lang="ar"`, `dir="rtl"` | pass |
| Locale toggle updates `aria-pressed` to `true` | pass |
| Navigation label translated (`استوديو المستشعرات`) | pass |
| Theme toggle sets `data-theme="dark"` and `aria-pressed="true"` | pass |

## 3. What the harness does not establish

This is a DOM construction and event test. It does not measure layout, paint,
hit targets, keyboard focus order across a real browser, screen-reader output,
or the accessibility tree. Those remain browser-dependent and are not claimed.

## 4. Static checks that accompany the harness

- `tests/staticStructure.test.mjs` still asserts semantic landmarks, skip link,
  `aria-live` region, logical CSS properties and absence of inline handlers.
- The page renderer builds text with `textContent`; no `innerHTML` assignment
  exists in `src/`.
- Status badges keep an icon glyph plus a visible label, so state is not
  conveyed by colour alone.
