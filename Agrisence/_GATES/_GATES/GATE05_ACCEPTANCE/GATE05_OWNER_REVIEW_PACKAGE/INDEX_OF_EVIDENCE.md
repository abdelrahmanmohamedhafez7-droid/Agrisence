# GATE05 OWNER REVIEW — INDEX OF EVIDENCE

Date: 2026-11-20 · branch `arena/38ada4cb-agrisence` · HEAD `42678cf`

## Final test evidence

- Command: `/home/user/Agrisence/.venv/bin/python -m pytest tests tests_disease -q`
- Result: **394 passed, 1 warning in 8.84s**
- Test count breakdown: `tests/` = 308, `tests_disease/` = 86, total = 394

## Profile / catalog evidence

- Crops: **18** (tomato, cucumber + 16 research-backed)
- Reference registry: **40** entries, all unverified
- Validator: `valid=True, errors=0, warnings=59`
  (18 unverified_crop, 40 reference_unverified, 1 threshold_unverified)
- Production readiness: **False** (by design)

## Rule 2 registry evidence

- Active: `rule2_comprehensive_v2` (version `rule2-comprehensive-v2.0.0`)
- Previous (rollback): `team_v1_2_4` (sha256 pinned, builtin unchanged)
- Both preflight green
- Smoke status: `technical_preflight_passed`

## Compliance-relevant hashes

```
PROJECT_COMPLETION_REPORT.md      08ca798f...  (2026-11-20)
REMAINING_GAPS_AND_DEPENDENCIES.md  d0c490dc...  (2026-11-20)
LOCAL_SETUP_AND_RUNBOOK.md        9eb7a1be...  (2026-11-20)
ARCHITECTURE_AND_COMPONENT_REPLACEMENT_GUIDE.md c458ed55...  (2026-11-20)
config/profiles_dynamic_draft.json f16edcca...  (2026-11-20)
config/outdoor_weather_screening.json f8af4bf8...  (2026-11-20)
```

## Review checklist — owner must verify

- [ ] Gate05 explicitly NOT approved; no Gate06/07 started.
- [ ] All 394 tests pass on a clean machine (expected `ln -s`-free).
- [ ] Profile files have `provisional_unverified` status on every threshold.
- [ ] `weather_scored` semantics documented and honestly reflected in UI.
- [ ] Rule 2 builtin rollback is functional and tests the rebuilt plugin.
- [ ] Rule 4 irrigation remains blocked until agronomist-verified thresholds.
- [ ] No disease model files changed; disease models + guidance unchanged.
- [ ] Evidence package verified end-to-end (Rule 1, Rule 2, Rule 3, Rule 4, Rule 5, workflow graph, unified workflow, preplanting service, profile validator).
