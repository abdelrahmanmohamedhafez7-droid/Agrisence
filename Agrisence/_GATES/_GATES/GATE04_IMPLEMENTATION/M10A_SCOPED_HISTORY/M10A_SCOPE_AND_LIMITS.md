# M10A Scope — check-pointed five-part history (not lifecycle or telemetry archive)

| Property | M10A delivered behavior |
|---|---|
| Source | Already accepted six-frame `ScopedReadingStore` snapshot only |
| Durability | SQLite metadata checkpoint *only after explicit POST* |
| Isolation | Exact five-part farm/plot/crop/device/session composite key |
| Idempotence | Duplicate same snapshot/sequence returns `already_recorded`, conflict rejects |
| Data stored | 5 safe scope IDs, sequence, first/last UTC timestamps, SHA-256 digest, write time |
| Not stored | Raw climate/soil values, images, user info, model output, Rule3/4 commands, irrigation data |
| Guard | `AGRISENSE_ENABLE_DEV_SCOPED_V2=1` AND `AGRISENSE_ENABLE_M10A_SCOPED_HISTORY=1`, loopback only |
| DB location | Explicit absolute path, expected only under M10A gate kit, never project irrigation DB |
| Limits | 128 checkpoints per 5-part scope, 10,000 total; query limit max 100 |
| Out of scope | Automatic history, ACK simulator, lifecycle persistence, user auth, multi-crop production ranking, hardware |
| Regression | M09E 598 tests unchanged + 24 M10A tests, and preserved real model smoke |

## Remaining Step07 work

This stage is a foundational persistence capability rather than completing the entire monitoring lifecycle. Next tasks: protected simulation ACK protocol, lifecycle transitions and history event joins, final cross-rule decision policy (not only preview), Egypt-specific field-reviewed crop profiles for production recommendations, Gate05–07 acceptance and Step08 handoff.
