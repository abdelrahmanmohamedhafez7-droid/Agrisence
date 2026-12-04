# CP01-R2 — C05 residual F04/F05 verification

**CHECKPOINT** `F02_B4_CP01_R2_QUALIFIED_VERIFICATION`

## Part A — mixed plot

### The contract permits the construction

Central's objection to R1 was correct and structural, not cosmetic. The
`Binding` / `ChannelBinding` contract validates **each channel's plot
independently** and imposes **no same-plot constraint** across a revision:

```python
for ch in binding.channels:
    _scope_key(ch.farm, ch.plot)
    if not c.execute("SELECT 1 FROM iot_plot WHERE mode='simulation' AND environment=?
                      AND tenant_id=? AND farm_key=? AND plot_key=? AND status='active'", ...):
        raise ProvisioningError('plot unavailable')
```

Each channel carries its own `farm` and `plot`. So a single binding revision with
`temp`@`plot` and `temp2`@`plot2` is a **legitimately constructible authorized
state**, not a contrived one.

### The control establishes the cause by measurement, then isolates it

`test_same_revision_cross_plot_frame_is_refused_causally` first proves the
preconditions from the database, not from intent:

| Precondition | Verification |
|---|---|
| both channels enabled on the ACTIVE revision | read `iot_channel_revision` |
| the two channels are on **different** plots | `active['temp'].plot != active['temp2'].plot` |
| each channel is **individually granted** | `iot_channel_grant` active rows |
| the frame names the ACTIVE revision | frame's `revision` == active revision |

Therefore a refusal **cannot** be attributed to a revision mismatch. Then:

| Frame | Expected | Observed |
|---|---|---|
| mixed `temp`@plot + `temp2`@plot2, active revision | rejected | `rejected`, reason `not_authorized` |
| `temp`@plot alone, same revision | accepted | `accepted` |
| `temp2`@plot2 alone, same revision | accepted | `accepted` |

The single-variable difference is the **mixture across plots**, and the paired
single-channel acceptances exclude revision, grant, and channel validity as causes.
The refusal is a plot-boundary refusal, and it is **not** mislabelled as a
revision rejection.

Persistence check: after the mixed refusal, `iot_event` and `iot_observation` are
both empty — nothing partial is retained.

## Part B — profile authority pins

Every pin referenced by the profile authority was recomputed from the file bytes
and independently cross-checked against an accepted test module that also pins it:

| Profile file | Recomputed SHA-256 | Result | Also pinned in |
|---|---|---|---|
| `f02-b3-1-r2a-authority-v1.json` | `747f19c3…3ebf` | MATCH | 1 test module |
| `f02-b3-1-r2a-authority-v2.json` | `1ae7a7ef…0b82` | MATCH | 1 test module |
| `f02-b3-1-r2b-authority-v3.json` | `ab28652f…2688` | MATCH | 1 test module |
| `f02-b3-1-r2bc-authority-v4.json` | `12a60529…1ba1` | MATCH | 1 test module |
| `f02-b3-1-r2c-authority-v5.json` | `fa636b81…b136` | MATCH | 1 test module |
| `f02-b3-1-r2c-authority-v6.json` | `08c45ddc…4d91` | MATCH | 1 test module |
| `f02-b3-1-r2c-authority-v7.json` | `ba9e17a4…c6bb` | MATCH | 1 test module |

`PROFILE_PINS_TOTAL=7`, `MATCH=7`, `MISMATCH=0`, `UNPINNED=0`.

### Retention rule, as implemented

Persist the profile identity only when **all** hold:

1. a pinned authority holds the identity,
2. its state is `active`,
3. units are `exact_units`,
4. input unit == output unit.

Otherwise the observation is `raw_only` / `unsupported` with **NULL** normalized
columns. No normalization formula, calibration or scientific quantity is invented.
The declared units and permitted transformation are taken from the pinned
authority, never synthesized.

### Identity distinctions preserved

| Situation | Disposition | Behaviour |
|---|---|---|
| identity not present in any pinned authority | `unsupported` (unknown identity) | ordinary unsupported data, not an error |
| authority active but units not `exact_units` | `raw_only` | raw retained, normalized NULL |
| authority identity pinned but **authority fails to load** | `unsupported` **and** lease fails closed | internal failure is **not** silently converted into ordinary unsupported data |

Raw UTF-8 bytes are preserved for every case, and the R2 sealed frame guarantees
the bytes the executor sees are the bytes that were validated.
