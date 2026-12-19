# GC-G04-S01 — CP00 requirement ledger and producer-adoption record

**Status flags, unchanged and unchangeable by this document:** `G01_ACCEPTED=TRUE`,
`G02_ACCEPTED_BOUNDED=TRUE`, `G03_CANONICAL_A06=OPEN_ENVIRONMENT_BLOCKED`,
`G03_ACCEPTED=FALSE_PENDING_CANONICAL_QUALIFICATION`,
`G04_ACCEPTED=FALSE_PENDING_CENTRAL_REVIEW`, `G05_STARTED=FALSE`, `G06_STARTED=FALSE`,
`TERM1_ACCEPTED=FALSE`, `GATE_SW_ACCEPTED=FALSE`, `GATE_FULL_ACCEPTED=FALSE`,
`PHYSICAL_ENABLEMENT=FALSE`.

**Entry:** branch `arena/92fe256e-agrisense`, HEAD `8be39c39aebe0829fd9029713045479f3506a01f`,
tree `c154b938bcd99369269ffa06a7aa25ac35f51244`, worktree clean; remote heads matched
(`main d80f903e`, `parallel/central-integration 41db190a`, `parallel/p1-runtime-recovery ad830a79`,
`parallel/p7-g04-alerts-notifications dbad70eb`); no tags. Matches Central's directive.

Machine-readable companion: `G04_REQUIREMENT_LEDGER.json`. Executed evidence:
`G04_CONTROLS.json` + `JUNIT_G04_CONTROLS.xml`. Qualification: `G04_QUALIFICATION.json`.

---

## 1. What P7 offered, and what G04 actually took

P7's handoff was verified at CP00 (746/746 manifest entries re-derived, sidecar digest match,
18 interface ids, allowlist confined to three P7 roots — `P7_HANDOFF_AUDIT.json`). Verification is
not adoption: P7's CP05 Independent Central disposition is **still pending**, its gates 0/1/4/7/9
remain open, every P7 identifier is fixture/synthetic-classed, and `p2-g04-proposed/1.0.0` is a
proposal. P7's own CP04 record states that a fixture receipt "cannot substitute" for an accepted
contract.

G04 therefore adopts by **identity, not by copy**:

| P7 artifact | SHA-256 at `dbad70eb` | How G04 uses it |
|---|---|---|
| `adapter.py` | `3eb90d1f…ce561bc` | **executed** in memory from the pinned blob after digest verification; supplies the deterministic candidate identity and the delivery vocabulary |
| `cp03_outbox.py` | `c8081908…d32118a1` | **policy only**: `MAX_ATTEMPTS=4`, `RETRY_BACKOFF_SECONDS=(5,10,20)` |
| `cp04_indicators.py` | `010316de…299a36c38` | **policy only**: 2-second yellow window |
| `cp02_lifecycle.py` | `8a215cdb…c787c36e589` | recorded, **not adopted**: fixture-classed lifecycle |

Not adopted, with reasons: P7's lifecycle, outbox engine and indicator store are fixture-classed
(`principal-fixture-`, `recipient-fixture-`, `synthetic-destination:` grammars, disposable schema
v1, `SYNTHETIC_CLOCK_SEMANTICS`). Importing them into a product path would launder fixtures into
production; their *values* transfer, their *machinery* does not. If the pinned blob cannot be read
or does not match its digest, G04 refuses (`P7_REUSE_UNAVAILABLE`) instead of substituting a
lookalike — asserted by `test_pinned_p7_blobs_match_their_recorded_digests` and
`test_adapter_is_executed_from_the_pinned_ref_not_copied_into_the_lane`.

The identity G04 reuses is P7's own function, including its deliberate exclusion of source *state*:
a conflicting replay cannot masquerade as a new event, and the separate fingerprint exposes the
conflict. `test_candidate_identity_excludes_state_…` asserts this against the pinned code.

## 2. Producer contracts (consumer side only — no producer edits)

**G02 → G04 (`g02-p7-handoff/1`).** G04 reads `g02_audit` rows with `action='handoff.event'`
through a declared, `query_only`, delegated open (`g04-g02-handoff-read`) and maps the four accepted
kinds. `terminal_failure` and `outcome_uncertain` become S1 alerts, `blocked_dependency` S2, and
`recovery` is never an alert: it is the **only** evidence that may resolve one. Unknown kinds are
skipped by name and the skip is recorded. Verified read-only by
`test_g02_handoffs_are_read_only_from_the_accepted_store` (G02's own audit length is unchanged).

**G03 → G04 (durable capture evidence).** G03's accepted boundary control
(`test_the_projection_module_is_not_consumed_outside_its_own_boundary`) states that
`services/g03/projection.py` is *internal by construction: no other service imports it*. G04
therefore does not import it. G04 reads the same durable rows that projection reads
(`g03_capture`, `g03_receipt`) through G03's own accepted `G03Store`, on **G04's** A6 ledger, so
those opens appear in the population as delegated operations instead of disappearing
(`g03-state-read` observed in the campaign). The published stage labels are derived by an explicit
crosswalk, and the crosswalk is not taken on trust: 
`test_the_stage_crosswalk_agrees_with_g03s_own_projection` compares it against G03's own
projection before and after a worker pass, so a divergence fails here. G04 alerts only on
`UNAVAILABLE_OR_DEGRADED` / `TERMINAL_FAILURE` / `INCONCLUSIVE` (as `inference_degraded`), never
shows a label, and never treats pending inference as degradation. The durable receipt — not the
inference — drives yellow. See `G04-DEP-11` for the boundary delta that a production consumer
contract would need.

## 3. Requirement ledger, derived from executed checks

22 requirements, each mapped to named JUnit checks: 68 tests plus 1 A6 campaign check, 69 executed checks, 0 failed, 0 skipped.
A requirement is `executed-passed` only if every mapped check passed; a missing check would be
`not-executed`, not passed.

| Requirement | Title | Checks |
|---|---|---|
| G04-R01 | P7 adoption by identity; unverified component refused | 3 |
| G04-R02 | Deterministic identity, state excluded, scope separated, vocabulary enforced | 3 |
| G04-R03 | Durable, atomic admission; scoped recipients; revocation | 4 |
| G04-R04 | Replay dedup; distinct events distinct; storm suppression keeps the cause | 4 |
| G04-R05 | Ack ≠ resolution; resolution needs producer recovery evidence; mute ≠ resolve | 4 |
| G04-R06 | Explicit refusals: stale / unavailable / unknown / unscoped / unknown outcome / forged receipt | 4 |
| G04-R07 | Hash-chained audit survives restart and detects tampering; concurrent writers | 3 |
| G04-R08 | G02 consumed read-only; recovery is evidence only; idempotent consumption | 4 |
| G04-R09 | Producer unavailability stays unavailable; no invented alerts; no default green | 3 |
| G04-R10 | G03 durable evidence consumed; stage crosswalk pinned to G03's projection; degradation not inferred from pending | 4 |
| G04-R11 | Durable intent; delivered only on provider `delivered` | 3 |
| G04-R12 | Exclusive leases; crash recovery | 3 |
| G04-R13 | Retry/backoff/terminal failure recorded | 2 |
| G04-R14 | Provider unavailable reported as unavailable; raising dispatcher ≠ lost intent | 3 |
| G04-R15 | Recipient revocation terminates pending intents | 1 |
| G04-R16 | Red for open S1; ack does not silence the buzzer | 2 |
| G04-R17 | Mute independent of resolution, alert stays visible | 1 |
| G04-R18 | Yellow follows durable receipt for 2 s, not inference completion | 2 |
| G04-R19 | Green needs evidence and freshness; intent never mutates the alert; node scope | 3 |
| G04-R20 | No physical actuation path; no undeclared operation; no uninstrumented open | 3 |
| G04-R21 | A6 reconciles declared population on one shared ledger; wrong declaration fails | 4 |
| G04-R22 | Campaign exercises the behaviour it reports | 1 |

## 4. Dependencies and exclusions (register, unabridged)

| ID | State | Consequence |
|---|---|---|
| G04-DEP-01 | OPEN | P7 CP05 disposition pending, gates open, ids synthetic → adoption limited to the pure adapter + policy values; no P7 acceptance claimed |
| G04-DEP-02 | OPEN | no accepted scope authority supplies tenant/crop/device → allocation-configured labels, `AllocationScope` |
| G04-DEP-03 | OPEN | FCM unconfigured → in-process provider double; provider-unavailable is first class; no real push claimed |
| G04-DEP-04 | OPEN | G01 has no alert permissions (14 permissions, roles owner/operator/viewer) → G04 maps onto `inventory:read` / `device:manage`; proposed `alerts:read`/`alerts:act` delta recorded, **not applied** |
| G04-DEP-05 | OPEN | P4 indicator contract still proposed (`p2-g04-proposed/1.0.0`) → intent only, no GPIO/firmware |
| G04-DEP-06 | OPEN | severity map, 300 s dedup, 20-admission storm limit, 900 s freshness are candidate policy |
| G04-DEP-07 | OPEN_ENVIRONMENT_BLOCKED | canonical A06 still blocked → this evidence qualifies nothing beyond the sandbox candidate |
| G04-DEP-08 | MONITORED | `g02-p7-handoff/1` drift requires re-running CP02 controls |
| G04-DEP-09 | MONITORED | `g03-consumer-projection/1.0` drift requires re-running CP02 controls |
| G04-DEP-10 | BOUNDED | single-host SQLite durability; multi-host not claimed |
| G04-DEP-11 | OPEN | G03's boundary control forbids importing `services/g03/projection.py` outside G03 → G04 reads durable rows through `G03Store` and pins a stage crosswalk against G03's own projection; proposed G03 consumer entry point recorded, **not applied** |

**Excluded by scope:** physical actuation, external delivery activation, scheduling/capture/
inference logic, any change to G01/G02/G03/F01–F05/A6 or P7 producers, G05/G06/TERM1/gates, and any
merge, deployment or protected-ref modification.

## 5. Paths touched

`services/g04/**`, `tests/g04/**`, `docs/M3/central_integration/evidence/g04/**` — only. No
protected producer file was edited; the smallest proposed G01 delta is recorded above instead of
applied.
