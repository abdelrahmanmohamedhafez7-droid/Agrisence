# UX-CP05-E — the printable plot report

**Status: delivered.** `/reports` is a document, not a screen. It is written for paper first and
reads correctly in both languages.

## Why the browser's print engine is the PDF stack

No PDF library is installed and none may be added casually: every candidate either ships a
Latin-only font or requires redistributing an Arabic face. The browser already owns a correct
Arabic shaper, a bidi algorithm and an A4 page model, and the notebook already ships a
subsetted Noto Sans Arabic to the page. So the deliverable is a document that the browser can
print — and the page owes everything a print engine needs:

* `@page { size: A4; margin: 18mm 15mm 20mm }` — the page box is declared, not left to defaults.
* `break-inside: avoid` on `.report-section`, table rows and the chart; `thead` is a
  `table-header-group` so a table that continues onto page two repeats its header.
* `.no-print`, `.topbar`, `.shell-sidebar`, `.nav-item`, `.seg` and `.scope-selector` are hidden
  in print: the record does not print the application's chrome.
* The chart is **SVG**, not canvas: canvas is a bitmap at one device resolution and prints soft;
  SVG paths scale to the page.

## What is on the page

| Section | What it states |
|---|---|
| Header | farm · plot, the moment the document was generated, and a stamp that this is a prototype |
| The plot | the plot's own record: shelter, label, the active season and its crop |
| Water | the farm's water figures as SVG bars (delivered / uncertain / reserved) **and** the operation table |
| Air | window A and window B as two separate rows, with position trust and feedback, never merged |
| The last journey | the answer this device actually received: decision, rules that ran, what was missing, ranked crops with their advisory index, and the limitations the farm declares |
| Photographs | the capture record for this plot with its model label and confidence, or the sentence saying none was recorded |
| What this document does not claim | six limits, on the page, in words: nothing was actuated, no index is a yield, no label is a diagnosis, uncertainty is not delivery, an absent reading is not a zero, and the document is not a planting permit |

Where a section has nothing, it says so. It does not estimate, and it does not print an empty
table that a reader could mistake for a zero.

The water table names each operation by the tail of its reference (`…1aa4fa9`), not by a machine
identifier: enough to correlate the row with the farm's own ledger, and nothing more.

Two source honesty rules are visible in the water section: the caption names whether the figures
come from *today's accounting* or from *the operations on record*, because they are different
quantities; and the three bars are labelled as three different things.

## Scope resolution (found and fixed in this pass)

An owner's scope is `*` — a role, not a plot. The first version of the page then reported "the
irrigation record could not be read", which was false: nothing had been read, because no plot had
been named. The page now resolves a concrete plot (explicit selection first, otherwise the first
plot the farm lists) and **prints the fact that it did so**, in the reader's language. A document
that silently picks a plot is worse than one that says it picked.

## Evidence

* `report-en.pdf` — 4 pages, produced by Chromium's print engine from the live page.
* `report-ar.pdf` — 4 pages, `dir="rtl"`, Arabic section headings (`القطعة`/`المياه`/`الهواء`),
  with `NotoSansArabic-Regular` and `NotoSansArabic-SemiBold` embedded in the file: the shaping
  happens in the PDF, not only on screen.
* `screens/07-report-en.png`, `screens/08-report-ar.png`.
* `src/__tests__/reports.test.tsx` — 8 tests: plot/season/water figures, the SVG chart with
  `role="img"`, the two windows kept apart, the journey answer and its rules, an empty section
  that says so, the stated limits, the derived-scope note, and no endpoint or identifier in the
  body.
