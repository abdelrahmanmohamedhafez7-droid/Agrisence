# CP01-R3 — V02 bounded profile semantics

**CHECKPOINT** `F02_B4_CP01_R3_FINAL_VERIFICATION`

Central was right that R2 asserted pin matches without establishing applicability.
This inspects the actual catalog and the actual normalization path and answers the
four finite questions. One concrete defect was confirmed and corrected minimally.

## Q1 — Does normalization enforce profile applicability to the channel's kind?

**No, before the correction. Yes, now.** This was a real defect.

The catalog itself does enforce applicability — `ProfileCatalog.resolve()` compares
the full tuple:

```python
if (p.sensor_model, p.measurement_type, p.method, p.input_stage,
    p.input_unit, p.output_unit) != (sensor_model, measurement_type, method,
                                     input_stage, input_unit, output_unit):
```

But the ingress normalization path never called `resolve()`. It called
`historical_profile()`, which is explicitly a bare identity lookup:

```python
def historical_profile(self, profile_id, version):
    """Lookup retained immutable content, with no present authorization."""
    p = self._profiles.get((profile_id, version))
    if p is None: raise MeasurementRejected('unknown historical profile')
    return p
```

So a retained identity was treated as authorization. The exploitable case is real
and measured: the accepted authority holds 3 `pressure` profiles and a
`relative_humidity`/`air_temperature` family. A **pressure** profile can be attached
to an **air_temperature** channel whenever the input unit coincides, and the
snapshot is then persisted as if authorized.

**Correction** — the minimum necessary, in `_normalization`:

```python
channel_measurement_type = match.get('measurement_type')
profile_measurement_type = getattr(profile, 'measurement_type', None)
if (profile_measurement_type is not None
        and profile_measurement_type != channel_measurement_type):
    base['normalization_status'] = 'unsupported'
    return base
```

No scientific equation, calibration, schema, F01 contract or model artifact was
touched. The rule is: a profile may be applied only to a channel whose authorized
measurement kind it actually declares.

## Q2 — Is unknown identity distinguishable from internal authority failure?

**It was not. It now is.**

Before, `_profile_authority()` was called *inside* the same `try` that caught
identity resolution failures:

```python
authority = _profile_authority()
try:
    profile = authority.historical_profile(...)
except Exception:
    base['normalization_status'] = 'unsupported'
    return base
```

An exception thrown while loading the authority was therefore indistinguishable
from an unknown identity, and was reported as ordinary `unsupported` data.

**Correction**: the authority load was moved out of that `try`. A load failure now
propagates and the lease fails closed; only genuine resolution failures become
`unsupported`.

## Q3 — Could broad exception handling downgrade an internal integrity failure?

**Yes, and that was the same defect as Q2.** Any `Exception` from the authority
path — an integrity failure, an unreadable authority, a corruption — collapsed into
the ordinary `unsupported` disposition. That is exactly the silent downgrade
Central prohibited. The correction removes the downgrade: internal failure is now
a fault, not data.

## Q4 — Are active nonidentity and incompatible-unit snapshots preserved or omitted?

Answered by execution against the real authority, and consistent with the schema:

| Case | Disposition | Snapshot persisted? |
|---|---|---|
| identity absent from authority | `unsupported` | no — all snapshot columns NULL |
| identity retained but state not `active` | `unsupported` | no |
| wire unit ≠ profile input unit | `raw_only` | **no** — the schema forbids claiming a profile here |
| measurement kind mismatch | `unsupported` (**new**) | no |
| identity active, `exact_units`, input == output | `supported` | yes, value transcribed unchanged |
| identity active, transform not identity | `raw_only` | no — no conversion is performed |

The schema can express all of these without change, so no durable representation
limitation needs to be returned.

## Controls

`tests/test_f02_b4_r3_verification.py` — 10 passed:

| Control | Question |
|---|---|
| `test_profile_from_a_different_measurement_kind_is_not_applied` | Q1 negative (the defect) |
| `test_profile_of_the_matching_kind_is_applied` | Q1 positive, so the fix is not a blanket refusal |
| `test_unknown_profile_identity_is_ordinary_unsupported` | Q2 |
| `test_authority_load_failure_fails_closed_not_downgraded` | Q2/Q3 |
| `test_missing_profile_identity_stays_raw_only` | Q4 |
| `test_nonactive_profile_yields_no_snapshot` | Q4 (read-only delegate; the authority is immutable by design) |
| `test_incompatible_unit_omits_snapshot` | Q4 |
| `test_sealed_queued_payload_conservation` | §12 item 10 |
| `test_actual_sqlite_commit_refusal_conserves_rows` | §12 item 11 |
| `test_full_row_conservation_on_refusal_is_exact` | §12 item 12 — row-for-row, not counts |
