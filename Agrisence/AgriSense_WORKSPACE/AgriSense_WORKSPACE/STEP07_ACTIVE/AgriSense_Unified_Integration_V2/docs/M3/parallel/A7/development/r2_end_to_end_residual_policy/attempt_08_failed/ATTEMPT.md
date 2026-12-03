# R2 focused attempt 08 — failed, preserved

Candidate `323b1fa4a43ae75840d432174a9eb750cfcd56b8`, tree `fbf4ba409291180cba2cc7ffc46ca77ac839f4ff`,
parent `6fdcd876278578862c2d768b50245b1c12164a81`; clean worktree. Run root `/tmp/a7cp01-run.DNLOWLne`.
19 passed / 1 failed (19 PASS, 1 FAIL controls).

Nine of the ten identity cases now behave exactly as derived. The last one exposed a real
harness-level false-positive risk rather than a policy problem:

`revoked_principal` re-uses the canonical `telemetry` bytes that were already delivered as
`current_context` earlier in the same test. `wait_journal` returns the **first** matching record,
so the assertion inspected the earlier `trusted_context.accepted` record while the boundary had in
fact made the correct fresh decision — the journal's last record is
`trusted_context.credential_lifecycle | node sim-main-1 lifecycle is 'revoked'`, preceded by the
`lifecycle_mutation` (`op=revoke_principal`) record. Digest-only matching cannot distinguish two
deliveries of identical bytes, so every repeated-bytes control needs an explicit occurrence index.
