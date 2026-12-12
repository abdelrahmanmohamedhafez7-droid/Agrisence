# P3-03C — Camera diagnostics

**Recorded:** 2026-12-12

## Scenarios

`CAMERA_FIXTURES` provides four selectable cases:

- `heartbeatOnly` — heartbeat present, no capture requested.
- `unavailable` — capture request declined; blocker retained.
- `nonImageBuffer` — a 32-byte buffer whose header check failed; labelled
  `non-image-buffer`.
- `imageReceivedNoDiagnosis` — image receipt present; inference not requested,
  diagnosis absent.

The page renders eight pipeline stages separately: identity, heartbeat,
capture request, capture status, upload, image receipt, inference and
diagnosis. A heartbeat is never presented as a capture; a receipt is never
presented as a diagnosis.

## Non-image handling

`buffer.kind` gates rendering. Only `image` buffers with an `imageReceipt` are
described as `image/jpeg`; a `non-image-buffer` renders a labelled placeholder
with the byte count and an explicit "Not decoded as JPEG" callout. The page
contains no `Image` constructor, no canvas context and no object-URL path, so
no byte sequence can be decoded or displayed as a photograph.

## Executed

```
$ node --test tests/operational.test.mjs
# tests 7   # pass 7   # fail 0
```

The test asserts the four variants, that non-image buffers have no image
receipt, that no fixture carries a diagnosis, and that the page source contains
no decoding API.

## Limit

The durable capture-admission blocker (G03) is preserved; no capture is
requested and no image preview is fabricated.
