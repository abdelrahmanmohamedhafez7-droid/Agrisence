# C03 — Profile exception boundary

**Status: FIXED AND CAUSALLY VERIFIED.**

## The defect

`iot/f02_ingest.py::_normalization()` resolved the reviewed profile through two
authority lookups wrapped in a bare handler:

```python
try:
    profile = authority.historical_profile(profile_id, profile_version)
    state = authority.historical_state(profile_id, profile_version)
except Exception:
    base['normalization_status'] = 'unsupported'
    return base
```

`ProfileAuthority.historical_profile()` raises `MeasurementRejected('unknown
historical profile')` for an identity it does not hold — that is a **data
disposition**: the reading stays raw-only and no transform is invented. But the
bare `except Exception` also swallowed *every internal fault* — a broken
backend, a corrupted mapping, a `MemoryError`, a bug in the lookup itself — and
rewrote it as the same healthy-looking `unsupported`. The frame then committed
as an ordinary accepted observation whose normalization had silently failed.

This is precisely the R3 V02 defect class: an internal failure masquerading as
accepted data. It cannot be detected downstream, because `unsupported` is a
legitimate and expected value.

## The correction

Handler narrowed to the authority's own signal:

```python
except MeasurementRejected:
```

with `MeasurementRejected` imported from `iot.sensor_math_reference`. No
equation, calibration, schema, F01 contract or model artifact is touched. The
disposition for a genuinely unknown identity is unchanged, byte for byte, and
remains covered by an executable control.

Diff: one import line, one exception class, an expanded comment. Net source
change: `+7 / -1`.

## Causal proof — same fault, two boundaries

`/tmp/c03_causal.py` extracts the pre-fix function **from the committed Git
object** (`git show HEAD:<path>`, via AST, not retyped) and executes it and the
fixed version against an identical authority that raises `_Boom`:

```
=== same internal fault, two exception boundaries ===
  PRE-FIX    -> RETURNED status='unsupported' profile_id=None
  POST-FIX   -> RAISED _Boom (authority backend unavailable)

  pre-fix  swallows the internal fault : True
  post-fix propagates the same fault   : True
  C03 DISCRIMINATES                    : True
```

This is a true discriminator: one cause, two boundaries, opposite outcomes. The
pre-fix body is not a reconstruction — it is read out of the Git object that was
HEAD when the measure ran.

## Executable controls (in `tests/test_f02_b4_r3_verification.py`)

| Control | Asserts |
| --- | --- |
| `test_unknown_profile_identity_is_unsupported_not_failure` | the accepted data disposition survives the narrowing |
| `test_internal_authority_fault_propagates` | a fault in the profile lookup escapes |
| `test_internal_fault_on_state_lookup_propagates` | the boundary covers the state lookup too |
| `test_internal_fault_reaches_the_ingress_boundary_and_persists_nothing` | end-to-end: the frame rolls back, no accepted event or observation is left behind |

The fourth is the one that matters operationally: it drives a real `accept()`
through a managed lease with a faulty authority and asserts that `iot_event` and
`iot_observation` are byte-identical before and after. A partial frame — event
committed, observation silently stripped of its normalization — is therefore
excluded by construction.

## Verified propagation into the rollback guard

`_persist_event`'s caller wraps the whole frame in `except BaseException:
if c.in_transaction: lease._rollback(); raise` (L807-809). A propagated fault
therefore rolls back and fails the lease closed; it does not leave an
active/uncertain marker republished as a success. No new handler was added to
the ingest path to achieve this — the existing guard already does the right
thing once the swallow is removed, which is why the minimum correction was
sufficient.
