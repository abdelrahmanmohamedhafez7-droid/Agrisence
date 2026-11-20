# M09E scope and acceptance

- Source baseline: accepted M09D (`574 passed, 1 skipped`, both real climate-model smoke PASS).
- Change: opt-in, loopback-only M09E comparison route; read-only; uses M09D actual Rule1/Rule2 evaluations.
- Active profiles remain tomato/cucumber; no change to production Rule2 or crop profile configuration.
- Synthetic 3-crop fixture demonstrates that `coverage_pct == 100` + identical unit/method/criterion mapping + independent review fields permit a mathematically coherent **test-only** ranking; missing approvals, partial coverage, mismatched units or source records fail closed.
- Runtime API never calls the test ranking helper, never trusts approval fields from HTTP, and always returns empty `scientifically_validated_ranking`, null per-crop planting ranks and no planting authorization.
- Existing candidate list is only a research inventory; external Egyptian crop parameters and reviewers still required.
- Acceptance: zero regression failures, no unexpected skips, static manifest checks, preserved cucumber/tomato real model smoke, zero physical or simulation commands.
