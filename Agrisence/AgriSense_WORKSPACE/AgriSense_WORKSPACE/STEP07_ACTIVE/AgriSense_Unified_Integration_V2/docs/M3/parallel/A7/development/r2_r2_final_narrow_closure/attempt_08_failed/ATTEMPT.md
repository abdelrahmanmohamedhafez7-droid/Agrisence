# R2-R2 focused attempt 08 — failed, preserved

Candidate `2dc0b61473451fa5d92007384dd263d5fbff4d97`, tree `77775ea72525aa8e411b7de9112bfdb506f5fb47`.

Result: pytest exit 1 — 4 collected, **3 passed**, 1 failed, 8.44 s.

Failure: `AttributeError: 'BoundaryProcess' object has no attribute 'close'` at the point where the
early reader is retired, immediately after both early retained reads had succeeded.

## What this failure is and is not

It is a plain API mistake of mine, not a finding: `BoundaryProcess` exposes `stop()`, not `close()`.
It is recorded rather than quietly fixed because it interrupted a run whose measurements are
otherwise meaningful — the expiring-arm and comparison-arm retained reads both completed before the
exception, so this run independently confirms the symmetric two-receiver design works.

It is also a reminder that this control has never been allowed to pass on a partial result: the
exception aborted the experiment before the expiry window, so nothing here speaks to expiry
causality.

## Correction

`close()` → `stop()` on both retired readers. No other change; no assertion touched.

The environment survived; no reconstruction allowance was consumed.
