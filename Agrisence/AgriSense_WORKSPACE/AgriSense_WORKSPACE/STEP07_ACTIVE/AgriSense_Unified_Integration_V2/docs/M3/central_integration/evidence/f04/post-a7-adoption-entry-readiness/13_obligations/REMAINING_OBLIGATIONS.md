# 08 — remaining obligations, and two pre-existing observations reported without action

## Mandatory integration obligations still open

| # | Obligation | Why it is open | Who owns it |
|---|---|---|---|
| O1 | Central acceptance of the A5_R1_Q02 lane | governance act; the technical predicate is satisfied, the acceptance is not | Central |
| O2 | B23-specific negative cause for the A6 worker entry | the probe established the refusal (`OWNERSHIP_GATE`) but not the cause | implementation |
| O3 | A7 transport independently accepted for F04 use | A7 is adopted, but its transport is not accepted for production use by F04 | Central + implementation |
| O4 | F04 controls G1–G10 exist, each with a killed mutant | proposed only; no F04 code authorized | implementation |
| O5 | F04 schema version bump + refusal test | F04 has no durable objects yet | implementation |
| O6 | Harness startup assertion for `load_json` cwd resolution | mechanism proposed, not implemented | implementation |
| O7 | Night-time authorization observation (below) | pre-existing, out of authorized scope | investigation |
| O8 | Missing test referenced by a docstring (below) | pre-existing, out of authorized scope | housekeeping |
| O9 | F04 transport adapter interface (P4) and broker work (P5) | design only | implementation |

**None of O1–O9 is an F04 *entry* predicate.** They are implementation- and governance-stage
obligations, and this packet does not claim any of them closed.

## Observation 1 — the vent control authorizes movement around the clock (PRE-EXISTING)

Measured on the **pristine HEAD tree** (test blob `89fdb136`), isolated disposable stores,
well-watered synthetic inputs:

```
hour 00 -> AUTHORIZED   hour 03 -> AUTHORIZED   hour 06 -> AUTHORIZED
hour 12 -> AUTHORIZED   hour 18 -> AUTHORIZED   hour 21 -> AUTHORIZED   hour 23 -> AUTHORIZED
```

`rules/rule3_dynamic.py::daypart()` correctly returns `night` outside 06–18, and the profile's
night target for tomato/vegetative is `[16, 22] °C`. Both are correct; the movement verdict is
nevertheless authorized at night.

**This reproduces identically before the R1 correction**, so it is not introduced by it. It was
found by the causal probes built for the correction, and is reported because it is material to F04:
a transport that can deliver a night-time open command is delivering a command the agronomic profile
does not sanction.

It was **not** investigated further and **not** altered: `services/`, `rules/` and the profiles were
outside the authorized file set for R1, and changing a Rule 3 threshold would require scientific
review, not an engineering fix.

## Observation 2 — a docstring references a test that does not exist (PRE-EXISTING)

`tests/test_f03_cp03_connected.py` (~line 92), in `_vent_clock`'s docstring:

> *"…a night-time instant still produces a refusal (see
> `test_B_nighttime_ventilation_is_not_forced_open`)."*

```
grep -c "def test_B_nighttime" tests/test_f03_cp03_connected.py   -> 0
grep -rn "nighttime_ventilation_is_not_forced_open" tests/         -> 1 hit (this docstring only)
```

The referenced control does not exist anywhere in the repository. The docstring is therefore making
a claim about coverage that the suite does not have — which is consistent with Observation 1.
Recorded, not edited: the docstring sits inside the one file R1 was authorized to change, but R1's
authority was a *fixture-clock correction*, and silently rewriting a coverage claim would be a
different change with a different justification.
