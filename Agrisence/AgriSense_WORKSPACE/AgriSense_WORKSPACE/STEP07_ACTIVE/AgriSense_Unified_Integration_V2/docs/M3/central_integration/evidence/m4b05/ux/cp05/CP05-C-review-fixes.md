# UX-CP05-C — the four bounded review findings

Each finding is a case of the page answering a question the grower did not ask. The fix in every
case is the same shape: the page keeps what it was told, and refuses to fill a gap.

## 1. Stale results survived a change of farm, plot, crop or window

`IrrigationPage` kept its advice, its operation and its delivered amount when the plot, the
stage, the medium or the method changed; the ventilation page cleared on the window and the plot
but not on the stage. A recommendation for tomato in the vegetative stage could therefore sit on
screen beside a fruiting cucumber on another plot.

Fixed with an effect keyed on exactly the inputs the answer depends on — `[plot.key, stage,
medium, method]` for irrigation, `[window, plot.key, stage]` for each window — which clears the
advice, the operation and the delivered amount. The operation identifier never outlives the
window or plot it belongs to, so an acknowledgement cannot be posted against a stale movement.

## 2. Auto-generated moisture presented as an observation

When a simulation profile with a `start` threshold loaded, the page filled the moisture field
with `start - 5` and sent it as the reading. That is a fabricated observation wearing the
grower's name, and Rule 4 would then decide on it.

The field now starts empty, carries the note "Synthetic input: type the moisture you are
simulating. The notebook never fills this in, and a simulated reading is not an observation",
and the result card still prints the reading it evaluated so the grower can check what was used.

## 3. Silent substitution of `open_field`, stages and media

Three substitutions were removed:

* a plot whose record declared no shelter was offered as `open_field`. It is now offered as
  *shelter not declared*, the page asks the crop profile nothing, and it says so on the form.
* the stage list fell back to the notebook's generic five stages when the crop profile
  documented none. It now lists only documented stages (with an explicit empty choice) and says
  when the profile documents none.
* the medium list fell back to "any documented profile" when the crop profile named no media,
  and the first pair was pre-selected. Now no crop profile means no pair, the first pair is
  never chosen for the grower, and the stage starts unselected.

## 4. Upload idempotency across a crop-session change, over HTTP

`tests/r1/test_ux_cp05_capture_idempotency.py` drives the real upload route:

* upload once (tomato season open), then **close the season and sow cucumber**, then replay the
  same `request_id` → `idempotent: true`, same `capture_id`, `receipt_id`, `capture_identity`
  and `bytes_sha256`, and the binding is the tomato season the receipt recorded (P0-2 holds);
* a *new* request after the change binds cucumber, so the binding follows the season rather than
  being frozen;
* a declaration that disagrees with the new season is refused rather than replayed;
* a caller outside the request's scope cannot replay it and cannot read the capture, before or
  after the change, and cannot distinguish an existing request from an unknown one.

`bff_journey.test.mjs` additionally asserts the bridge forwards the multipart body unchanged
(it adds no request id of its own) and reports the farm's `idempotent` flag verbatim.

## Gates for this pass

| Gate | Result |
| --- | --- |
| `pytest` CP05 suites (r1 ×3, g01 ×2, g03 pins) | 56 passed, 5 skipped |
| `node --test` six BFF files | 148 passed |
| `vitest` (13 files) | 85 passed |
| `tsc -b`, `npm run build` | clean |

## Still owed for CP05-C

The real-Chromium walkthrough of the two control pages — the irrigation lifecycle and both
windows — is not in this pass. It is scheduled with the consolidated browser acceptance run at
the end of the chain, where a light/CO₂-capable evaluation and a two-window movement are driven
in the browser against a live backend.
