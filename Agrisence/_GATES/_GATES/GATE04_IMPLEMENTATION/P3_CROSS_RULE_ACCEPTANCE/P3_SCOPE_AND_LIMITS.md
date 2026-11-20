# P3 Scoped Cross-Rule Read-only Acceptance

## Scope
- Existing `M11A`, `M11B`, `M11C`, `P1A`, `P1B`, `P2B` installation only.
- No source modification, no new crop activation, no field threshold changes.
- Compare six user journeys, verify correct rule separation and sensor research
  screen appears only for `recommend_crop` when explicitly opted-in.
- Verify Rule5 advisory cannot become a Rule3/Rule4 or physical actuation.
- Require real Windows metadata so 6 added scoped HTTP tests are not skipped.
- Re-run full existing regression under isolated temp SQLite paths.

## Exclusions
- Real weather network isn't called by P3; P1B live evidence is prerequisite.
- Disease model weights not invoked in this P3 probe; M11D is separate evidence.
- Real simulator/IoT hardware are not exercised.
- Research overlap order is not verified agronomic suitability ranking.
- Safety result does not provide planting, irrigation, or treatment clearance.
