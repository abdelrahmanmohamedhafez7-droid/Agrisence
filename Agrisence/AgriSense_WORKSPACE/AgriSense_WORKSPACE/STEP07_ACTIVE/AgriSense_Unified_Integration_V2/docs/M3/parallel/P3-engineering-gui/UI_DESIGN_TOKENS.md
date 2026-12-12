# UI Design Tokens — Engineering Studio

**Source of truth:** `engineering_gui/assets/tokens.css`.
This document explains what each token family means and how status is conveyed.
It does not claim a contrast audit performed by a third party; the ratios below
were computed from the declared sRGB values.

## 1. Surface levels

| Token | Light | Dark | Use |
|---|---|---|---|
| `--surface-canvas` | `#f6f8f4` | `#111613` | Page background. |
| `--surface-raised` | `#ffffff` | `#1a221c` | Cards, tables, controls. |
| `--surface-inset` | `#eef2ea` | `#222c25` | Table headers, chips, nav emphasis. |
| `--surface-header` | `#ffffff` | `#161d18` | Sticky header and navigation. |

Three levels are deliberate: a card must always be distinguishable from the page
and from an inset region without relying on shadows alone.

## 2. Text

`--text-primary` for content, `--text-secondary` for supporting prose, and
`--text-muted` for labels and metadata. Text contrast in the light theme is
15.49:1 (primary on canvas) and 7.99:1 (secondary on raised); in the dark theme
16.39:1 and 10.13:1 respectively.

## 3. Borders and focus

`--border-subtle` separates rows, `--border-strong` outlines controls, and
`--border-focus` is used only for the focus ring. The ring is three pixels with a
two-pixel offset and is applied through `:focus-visible`, so pointer users do not
see a persistent outline while keyboard users always do.

## 4. Actions

`--action-primary-bg` marks the single affirmative action style; `--action-secondary-bg`
marks neutral controls. In this checkpoint no page exposes an affirmative action
that changes backend state — the primary style is reserved for local view
operations, and the absence of state-changing actions is itself a design
property (see AD-14).

## 5. Status semantics

Every status has a background, a foreground and a meaning. The foreground and
background pairs below were measured; all exceed 4.5:1 in both themes.

| Status | Light pair | Ratio | Dark pair | Ratio | Meaning |
|---|---|---|---|---|---|
| healthy | `#14532d` on `#e3f2e6` | 7.86 | `#9fe0b5` on `#1d3a29` | 8.17 | Confirmed, present, received. |
| warning | `#6b4400` on `#fdf0d2` | 7.57 | `#f0c97a` on `#3f3113` | 8.04 | Reported but unconfirmed; acknowledgement; partial. |
| fault | `#8a1c12` on `#fbe3e1` | 7.62 | `#ffb3aa` on `#421d1a` | 8.63 | Fault, expired, blocked, unavailable capture. |
| unknown | `#333a4d` on `#e8eaf0` | 9.42 | `#c3cbe6` on `#232a3a` | 8.63 | Conflicting, not measured, not applicable. |
| offline | `#3a3a3d` on `#e6e6e8` | 9.09 | `#c9c9ce` on `#2a2a2d` | 8.63 | Missing, not requested, not started. |
| synthetic | `#3b2a6b` on `#e6e0f7` | 9.47 | `#d3c8ff` on `#2b2350` | 9.24 | Fixture value; never a measurement. |

Colour is never the only carrier. Each badge renders an icon glyph
(`✓ ! ✕ ? ◌ ◇`) and a text label; state cards pair an icon with a heading; the
synthetic marker is a word as well as a colour.

## 6. Shape, spacing and typography

Radii are 4 px (small), 8 px (medium) and 14 px (large). Spacing follows a four-pixel
scale. Typography uses the system font stack; no webfont is downloaded. Monospace
is reserved for identifiers, units and timestamps.

## 7. Motion

Transitions are short and limited to colour, border and opacity. Under
`prefers-reduced-motion: reduce` every animation and transition is collapsed to
a minimal duration, and the spinner stops rotating.

## 8. Theming

Themes are attribute overrides of the same token names. Adding a theme requires
redefining the surface, text, status and action families together; a theme that
changes only background colours is not accepted because it would break the
measured status contrast.
