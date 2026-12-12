# Former replay-only cases, now produced from synthetic state

At the R2A checkpoint, eight catalogue entries could not be derived by a deterministic replay adapter: they were recorded refusals whose trigger lived in an account or session state the adapter did not model, so each was replayed with an explicit fixture and a stated reason (`REPLAY_ONLY`). R2B closes all eight by modelling the state instead. Every case below is asserted in **both** directions by `conformance/validate_cp02b_r2b.py`, so the refusal cannot be a fixture choice: the wrong condition is refused and the corrected condition, after a local-only reset, succeeds.

| # | Contract | Replay-only reason at R2A | Scenario condition | Refusal (measured) | Control that restores success |
|---|---|---|---|---|---|
| 1 | `AUTH-LOGIN` | a recorded `401` cannot be derived from a valid synthetic credential | wrong synthetic credential `wrong-synthetic-not-a-secret` | `401 INVALID_CREDENTIALS` | the correct synthetic credential returns `200` |
| 2 | `AUTH-REFRESH` | refusal depends on session lifetime state | `session-expired` precondition | `401` (declared code) | reset to `default` returns `200` |
| 3 | `AUTH-LOGOUT` | refusal depends on whose session is addressed | `session-other-owner`, body `auth_session_id: ses-0001` | `403 UNAUTHORIZED_SCOPE` (pointer `/body/auth_session_id`) | the owning session logs out `200` |
| 4 | `FARMS` | refusal depends on membership status | `membership-suspended` | `403 UNAUTHORIZED_SCOPE` | reset to `default` returns `200` |
| 5 | `MEMBERSHIPS` | same membership dependency, different surface | `membership-suspended` | `403 UNAUTHORIZED_SCOPE` | reset to `default` returns `200` |
| 6 | `ALERTS-ACK` | refusal depends on alert ownership | `alert-foreign-owner` | `403 UNAUTHORIZED_SCOPE` | the owning account acknowledges `200` (`{"note": null}`, no `resolution_code`) |
| 7 | `ALERTS-RESOLVE` | same ownership dependency, terminal surface | `alert-foreign-owner` | `403 UNAUTHORIZED_SCOPE` | the owning account resolves `200` (`{"resolution_code": "FIXED", "note": null}`) |
| 8 | `COMPONENTS-ROLLOUT` | refusal depends on the acting role | `farmer-role` (`usr-farmer-01`, `OPERATOR`) | `403 UNAUTHORIZED_SCOPE` | no header grants the role; the seeded privileged session returns `200` |

Notes that keep this honest:

- `X-Mock-Fixture` is refused in scenario mode (`422 FIXTURE_INPUT_MISMATCH`, "fixture selection cannot be combined with stateful scenario mode") precisely so that a recorded refusal can never stand in for a generated one.
- Auth is evaluated before schema, authorization before resources, resources before idempotency; the ordering is asserted, not assumed.
- Where a contract declares no dedicated code for a state condition (for example an expired session on a contract that declares only `UNAUTHENTICATED`), the refusal uses the declared code and the message states the synthetic reason and the mapping. No undeclared status is emitted.
- The eight replay-mode catalogue entries remain explicit `REPLAY_ONLY` disposals in `catalog-rerun.json`. Scenario mode is a different surface; it does not retroactively change what the recorded replay can prove, and the eight recorded fixtures were not edited.
- Control 16 ("closures") in `scenario-qualification.json` enforces exactly this table; deleting a condition or weakening a probe makes the control fail rather than pass.
