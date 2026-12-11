# Ventilation Investigation (CP01 §9)

**Status:** COMPLETE — investigation only. No production code, profile, threshold or
existing test was modified.

## Question

A reported behaviour: nighttime ventilation appears to be authorized when the
expectation is that it should not be. Is this a contract violation, or a misleading
fixture docstring?

## Method

Read-only source review plus isolated probes run under the qualified runtime.
Probe transcript: `ventilation_probe.txt`. The probe imports the **accepted** modules
(`rules/rule3_dynamic.py`, `services/vent_controller.py`) and asks the rule the same
question at several local hours. Nothing was patched, and no store was touched.

## Finding 1 — night targets are real and genuinely lower

`services/vent_controller.py::_profile_targets_for_daypart` resolves the profile
band by local hour with `day_start=6, day_end=18`:

| Local hour | Daypart | Cucumber fruiting target t | target rh |
|---|---|---|---|
| 02 | night | `[17.0, 22.0]` | `[55.0, 85.0]` |
| 06 | day | `[24.0, 29.0]` | `[50.0, 75.0]` |
| 12 | day | `[24.0, 29.0]` | `[50.0, 75.0]` |
| 17 | day | `[24.0, 29.0]` | `[50.0, 75.0]` |
| 18 | night | `[17.0, 22.0]` | `[55.0, 85.0]` |
| 22 | night | `[17.0, 22.0]` | `[55.0, 85.0]` |

The day/night distinction is therefore operative, not vestigial.

## Finding 2 — Rule 3 does NOT blanket-prohibit ventilating at night

With the local time at 22:00 (night), inside 30 °C, outside 18 °C — a real cooling
opportunity — the accepted rule reports:

```
"temp is high (30; target 17–22 °C)"
```

i.e. the rule *evaluates the night band and finds the inside temperature high
against it*. It does not refuse to consider the demand because it is night. The
night-time verdict is produced by the same demand logic as the daytime one, with
night targets substituted.

The daytime control at 12:00 with identical readings reports
`"temp is high (30; target 24–29 °C)"` — same shape, day band. The two differ only
in the band, which is correct.

## Finding 3 — no night gate exists in the controller

`grep -n "night" services/vent_controller.py` returns **one** line: the daypart
label assignment itself (`part = "day" if is_day else "night"`). There is no
prohibition clause, no night-specific refusal branch and no emergency override. The
controller's only night-sensitivity is target selection.

This is consistent with the accepted ventilation contract: ventilation is a
**cooling** mechanism governed by demand plus opportunity (outside genuinely
cooler, interlocks satisfied), weather hazards and dwell/anti-chatter — not by a
wall-clock prohibition. A blanket night prohibition would be a *different* rule that
the accepted artifacts do not contain.

## Finding 4 — the misleading artifact is a docstring citing a non-existent test

`tests/test_f03_cp03_connected.py:102` (accepted, blob `b253d4a0…`) contains:

> "a night-time instant still produces a refusal
> (see ``test_B_nighttime_ventilation_is_not_forced_open``)"

`grep -rn "def test_B_nighttime_ventilation_is_not_forced_open"` over the repository
returns **0** matches. The referenced test does not exist and never did in this
tree.

The docstring is also **wrong on its own terms**: a night-time instant does not
"produce a refusal". It produces a verdict against the night band. The helper
`_vent_clock()` uses a daytime instant because Rule 3 is described as a "daytime
cooling rule" — but the code does not implement that description. It implements
demand-against-band, which applies at night too.

## Verdict

**No contract violation in the ventilation rule or controller.** The rule correctly
distinguishes day and night targets and correctly evaluates demand at night. There
is no blanket nighttime authorization *or* prohibition: authorization is
demand-driven and target-relative, which at night means against a cooler band.

**The defect is documentation, in an accepted test file.** The docstring makes two
false claims: that a non-existent test covers night refusal, and that a night-time
instant produces a refusal.

**Coverage gap, stated plainly:** there is no test anywhere asserting what the
night-time behaviour actually is. The docstring claims coverage that does not exist.
The behaviour itself is correct; the *evidence* that it is correct was absent.

## Bounded proposed correction (NOT applied — requires separate authorization)

Option A — minimal, documentation only (recommended):
Rewrite the `_vent_clock()` docstring to state what is true: the helper picks a
daytime instant because it wants a day-band demand; a night-time instant is not
refused, it is evaluated against the night band, and no test currently covers that
path.

Option B — coverage, one new test (separate authorization):
Add `test_B_nighttime_ventilation_is_evaluated_against_the_night_band` asserting the
actual mechanism: at 22:00 with inside 30 °C the rule reports a high-temperature
finding against `[17,22]`, at 12:00 against `[24,29]`, and that no night-specific
prohibition branch exists.

Neither option changes a scientific threshold, the crop profile, production
ventilation code, or an existing test's assertions. Option A alone closes the false
claim; Option B closes the coverage gap.

## Unresolved policy question (explicit, per §9)

Whether the system *should* ever move windows at night is an agronomic policy
question the accepted artifacts do not answer. The code currently permits it when
demand and opportunity coincide. If policy requires a night prohibition, that is a
**new rule** requiring an explicit contract, a profile-level declaration and its own
finite implementation checkpoint — not a bug fix. This question must be settled
before any integrated command acceptance that relies on nighttime window movement.

## What was not done

- No change to `services/vent_controller.py`
- No change to `rules/common.py` or any `rules/*`
- No change to `config/profiles_dynamic_draft.json`
- No change to `tests/test_f03_cp03_connected.py`
- No test added (Option B needs authorization)
- Telemetry and gateway work was not blocked by this investigation
