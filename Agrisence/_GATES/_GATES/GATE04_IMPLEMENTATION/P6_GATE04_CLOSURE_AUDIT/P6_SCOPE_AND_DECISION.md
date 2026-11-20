# P6 Formal Closure — Scope and Acceptance Policy

- Input: M11A, M11B, M11C, M11D, P1A, P1B, P2B, P3, P4A HF01, P5 accepted Windows Evidence from the **same** Step07 project.
- Live source: 292 pinned SHA256 source files + committed project SHA256SUMS; disabled ESP32 adapter required.
- Output: P6 report + JSON in an entirely new folder under `_GATES`.
- No modifications to source, registries, data, artifacts, weights, or state; no network/API, HTTP tests, or model inference.
- Acceptance: `PASS_WITH_DECLARED_LIMITATIONS` for read-only evidence/source audit; `unconditional_gate04_complete=false` is intentional.
- 04A: Six-journey live weather source verified at the time of P1B; no crop weather suitability scoring approved.
- 04B: P2B opt-in research sensor screening; production multi-crop recommendation still unapproved.
- 04C: Structural scoped branch routing and Rule5 integration passed; agronomic cross-rule conflict validation not established.
- 04D: Component registry/lifecycle/rollback tested with temporary fixtures; no production new-crop activation.
- 04E: test-driver synthetic telemetry and virtual no-op ACK accepted; real teammate simulator/production bridge and agronomic response dynamics not yet integrated.
- No new disease severity feature, physical actuation, crop or model activation.

A future Gate05 run must discriminate demonstrated E2E behavior and mock/fake inputs. Final product handoff cannot falsely relabel outstanding dependencies as implemented.
