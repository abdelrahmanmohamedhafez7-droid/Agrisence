# CP04 targeted correction — R1 bounded fixture correction verified

Original independent findings and pinned source identities are retained in
`evidence/CP04-correction/01_original_defect_reproduction.txt`, `02_original_defect_receipt.txt`,
`03_full_lane_pytest.txt`, `04_post_activation_security_failure.txt`. The blocked
subject `fc7817858491df730e820bb7fcf02b4acd9ca614` was independently
reproduced here: one failure, raw `R1/01_blocked_subject.txt`. The historical
308-pass test preceded that failure and is not the CP05 result.

Executable tested: `35667a14965daa19f6edab97628c30f23ca0929c`, tree
`df935acc37e06e5e318af6f7803959d6647a711c`, parent `385631256ffc6619db97cdff6c5d3d217c6c8eef`.

## C04-R1/R2 and R1 mechanism

CP02 operations use a common marker gate; pending, structural-only, missing
required and ambiguous states deny. Self-declared divergent reconciliation stays
pending (Option A), never applies current authority. Equal current is only a
prerequisite: a trusted same-process fixture lifecycle registers a source and
binds actual source and restored file device/inode/path identities. An arbitrary
restore `current_authority_path` alone never creates authority. The guarded
operation obtains `BEGIN IMMEDIATE` on that trusted source, validates supported
CP02 schema and compares current/restored principal, session, membership, role,
grant, tenant, ancestry, device and record inventory. The reservation is held
across the restored target's authorization, selection or mutation commit. Source
lock acquired before target transaction; it is released in `finally`, after
target commit/denial/error. SQLite WAL readers do not prevent writers, hence a
read transaction alone is insufficient. No cross-database write atomicity is
claimed. Divergence, unavailable source, missing binding or lock failure deny;
no caller claim can supply the binding. Process restart loses it and denies.
Scope: same-process trusted disposable fixtures, not tamper-proof against an
unrestricted administrator; no current authority or crypto production approval.
The inventory is conservative: a target-only record change can make later
operations deny until an approved reconciliation exists.

The original post-activation membership regression passes on the frozen
subject, as do role/principal/grant changes, nine operation types, denied audit,
no domain mutation, untrusted source, process restart, missing source and both
deterministic source-writer orderings (`test_cp04_freshness.py`). Normal
non-restored fixture behavior and independent permitted/revoked principals are
covered. F02/F03 restore is structural only, not device or command authority;
F04/F05 shared ownership and trusted authority integration remain required.

## Actual test results and retries

Focused affected run: 63 passed (`R1/03_focused_final.txt`). Initial focused
attempt had one unrelated test setup failure: copied source outside the
required direct temporary-root layout; corrected test then passed. New
freshness causal controls 2/2 detected and restored (`CP05/09_freshness_causal.json`).
Original correction causal controls 2/2 (`CP05/10_correction_causal.json`).
An initial old correction mutant was masked by the new independent freshness
defense (`R1/04_causal.txt`); its existing operation assertion was retained and
a stale-classification assertion added; the retry `R1/05_causal_retry.txt`
passed. Prior CP04 causal 7/7 also passes. Full lane 326 passed on the frozen
subject (`CP05/02_lane_test.txt`, JUnit alongside).

**Disposition:** bounded fixture freshness correction verified, not production.
CP05 remains partial because separate applicable A5/F04 pin checks failed and
broker-dependent governing A6 probes were skipped. See CP05 report. No
production, G01, General Central, or lane acceptance is asserted.
