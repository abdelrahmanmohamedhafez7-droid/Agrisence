# R2 focused attempt 07 — failed, preserved

Candidate `6fdcd876278578862c2d768b50245b1c12164a81`, tree `63db7d8a1ff16a8681451b2d4494c308c116c2ac`,
parent `7e4240abd40fb73bc4aa3f91a8a9866cc1356e66`; clean worktree. Run root `/tmp/a7cp01-run.610SQ18Y`.
19 passed / 1 failed (19 PASS, 1 FAIL controls).

Single finding — assertion-scoping error only, and an instructive one:

The negative "an unmapped principal's message must never reach the boundary" was checked with
`boundary.wait_record(raw_sha256 == sha256(valid))`. But `valid` is the canonical telemetry vector,
which the *first* mapped case had already delivered minutes earlier, so the assertion matched that
earlier record and failed while the unmapped publish itself was correctly refused with 0x87 and no
new delivery occurred. Absence must be asserted with bytes unique to the negative case; the
control now rebuilds `sequence=901 / event_id="evt-901"` for the unmapped attempt.
