# F02-C CP01 — coordination packet

CHECKPOINT=F02_C_CP01_DESIGN_AND_CONTRACT_REVIEW

B4_FINAL_ACCEPTANCE_RECORD=ACCEPTED_AND_RECORDED — see ../f02-b4/cp01-central-final-acceptance/
B4_SOURCE_FREEZE_VERIFICATION=PASS — git blobs, not filesystem hashes
  iot/f02_ingest.py       8d42790ced6b202bf4705d02aaa2d951c66239d1
  iot/f02_b23_executor.py 0e5c803facfc721f442f9ce03438d8a3cf6f5197
B4_HISTORICAL_EVIDENCE_CONSERVATION=PRESERVED — R1–R6 directories untouched (no commits
  touch them; verified by path ownership of every changed file)

ENTRY_HEAD=16fce6c1f32d179175bfce4a14b14b22e91a6900
ENTRY_TREE=edd0323ce665beeaf35138fbcc47877e90f076c4
ACTUAL_REMOTE_ENTRY_HEAD=16fce6c1f32d179175bfce4a14b14b22e91a6900 (git ls-remote)
ENTRY_RECOVERY_METHOD=NONE_REQUIRED — worktree present and clean at the exact identity

RUNTIME_SURVIVAL=SURVIVED_BOTH — /home/user/agrisence-a3/runtime and
  /home/user/.cache/agrisence-r3/runtime, each 123 entries / 75d305cf…
RUNTIME_RECOVERY_REQUIRED_FOR_DESIGN=NO — no reconstruction performed

AUTHORITATIVE_MASTER_PLAN_REFERENCES=
  docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md §6.3 (controlling)
  §4.1 (stable contracts), §6.4/§6.5 (F03/F04 boundaries), §6.7 (G01/G02 ownership)
  §12 D2/D8 (hosting undecided, thresholds unapproved)
  docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V3.md (present, 258 lines, no F02-C override)

D01_ACTUAL_SOURCE_INVENTORY=02-AUTHORITY-AND-SOURCE-INVENTORY.md — 18 sections, every
  row classified EXISTS_AND_ACCEPTED / EXISTS_BUT_NOT_APPLICABLE /
  REQUIRES_NEW_IMPLEMENTATION / REQUIRES_POLICY_DECISION / DEFERRED_TO_DOWNSTREAM_MILESTONE
D01_EXISTING_REUSABLE_COMPONENTS=
  _load_authority() authority chain (iot/f02_ingest.py:227)
  DurableReceipt / IngestOutcome / iot_ingest_attempt dispositions
  received_at_utc + _CLOCK seam (iot/f02_ingest.py:138)
  immutability + append-only triggers (iot/f02_schema.py:212)
  iot_one_active_boot / iot_one_active_session
  weather freshness decision shape (services/weather_provider.py:400)
  Sessions.validate_replay / replay_state (iot/f02_sessions.py:46,203)

D02_LIVENESS_CONTRACT=02-LIVENESS-AND-FRESHNESS-CONTRACT.md §4 — ONLINE/DEGRADED/OFFLINE/
  UNKNOWN derived ONLY from accepted server receipt age; device-claimed
  iot_heartbeat.status is explicitly not the projection
D02_CHANNEL_FRESHNESS_CONTRACT=§5 — FRESH/STALE/UNAVAILABLE/UNKNOWN per channel; eligibility
  predicate reuses the accepted B4 normalization contract
D02_STATE_TRANSITION_TABLE=§4 and §5 — two complete ordered-condition tables, no terminal
  states, projection is a pure function of (evidence, now, policy)

D03_TRUSTED_CLOCK_POLICY=03-TIME-AND-ORDERING-POLICY.md §2 — liveness from received_at_utc
  only; observed_at_utc orders within a channel and never establishes liveness; _iso()
  already refuses naive/non-UTC instants; no external clock guarantee assumed
D03_DETERMINISTIC_ORDERING_POLICY=§3 — five-key total order
  (received_at_utc, observed_at_utc, boot_id, sequence, channel_id) DESC/DESC/DESC/DESC/ASC,
  total because iot_observation PK is (EV, channel_id)
D03_DUPLICATE_AND_LATE_DATA_DISPOSITION=§4 — duplicate cannot refresh (no event row is
  written, so no new received_at_utc exists); late data ordered by the total order;
  future/regressing device time is display-only and never clamped

D04_DURABLE_PROJECTION_DESIGN=04-DURABLE-PROJECTION-AND-RECOVERY.md §3 — two tables
  f02c_node_liveness / f02c_channel_freshness + f02c_evaluation_cycle
D04_RECOVERY_DESIGN=§6 — pure recompute; no cursor, no replay, no reconciliation;
  crash before or after COMMIT both leave a consistent projection
D04_CONCURRENCY_AND_LEASE_POLICY=§4 — guarded idempotent upsert where a stronger state
  requires advanced evidence; NO lease recommended (D08-D8)
D04_PROPOSED_SCHEMA_DELTA=THREE new CREATE TABLE statements, additive only, behind an
  explicit installer; no ALTER, no backfill, no touch to iot_* or GreenhouseStore.
  BLOCKED on D08-D1 (host database)

D05_WORKER_LIFECYCLE_DESIGN=05-WORKER-LIFECYCLE-AND-READ-CONTRACT.md Part A — explicit
  start() from bootstrap (not import), one cycle = one BEGIN IMMEDIATE transaction,
  stop between transactions, cycle-health row, fails closed
D05_INDEPENDENT_EXECUTION_DESIGN=Part A §A.4 — reads durable tables only; no HTTP, no
  client, no frontend dependency; acceptance requires a nonempty projection with all
  clients stopped

D06_SCOPED_READ_CONTRACT=Part B — proposed GET /api/v1/iot/status/{node_id}; nested
  last_claimed_status under authority:"device_claim"; policy.thresholds_approved exposed;
  BLOCKED on D08-D6 because the backend has no tenant read principal
  (grep for api_key/Bearer/HTTPBearer/Security( in api/app.py = 0)

D07_PROPOSED_IMPLEMENTATION_PATHS=06-IMPLEMENTATION-AND-ACCEPTANCE-MATRIX.md §1 —
  iot/f02c_contracts.py, f02c_schema.py, f02c_repository.py, f02c_worker.py,
  f02c_read.py (all NEW); api/app.py one additive route (MODIFIED)
D07_FINITE_ACCEPTANCE_MATRIX=§6 — 24 rows, one distinct decision path each, no Cartesian
  expansion, deterministic clock + exact boundary rows
D07_DIRECTLY_AFFECTED_REGRESSION_POPULATION=§7 — B4 8 modules (110), schema/database
  invariants, b2 registry/session surface, v04 s2 (140). S3–S5 NOT re-run at design.

D08_EXISTING_APPROVED_POLICIES=07-CENTRAL-DECISION-TABLE.md §3 — 10 questions already
  answered by accepted authority, cited and not re-asked
D08_UNRESOLVED_CENTRAL_DECISIONS=§1 D1–D10. Two block implementation:
  D1 (host database), D6 (tenant read authority, read route only)
D08_OWNER_DECISIONS_IF_REQUIRED=
  D2/D3 threshold values are operational/agronomic — owner plus Central
  D6 read authority may belong with G01 users/roles/membership — owner scope call
  D9 external-timer vs in-process worker — owner deployment preference

SHARED_TOOLING_QUALIFICATIONS_CARRIED_FORWARD=
  1 live server execution not demonstrated by any prior acceptance
  2 isolated copy+sidecar established the observed WAL-only case ONLY — a continuous
    worker is a concurrent writer and must establish its own quiescence/coherent-snapshot
    authority; the F03 probe is NOT sufficient
  3 synthetic fixture declarations are not measured application-path observations
  4 retained-descriptor identity refusal does not generalise to every handshake case

F02_C_IMPLEMENTATION=NOT_STARTED
PRODUCTION_SOURCE_CHANGES=NONE
  (this checkpoint adds documentation only; api/app.py unmodified)

PROTECTED_REFERENCES=10/10 IDENTICAL (git ls-remote)
PR_7_STATE=UNMODIFIED
A7_PARALLEL_TRACK_UNCHANGED_BY_CENTRAL=YES — parallel/a7-secure-transport @ d57dfd05 unchanged

COMMITTED_MANIFEST_VERIFICATION=MANIFEST.json, verified from a fresh clone

PUBLISHED_HEAD=f19b802bdb8aa262437e35cb7d4f340a21f11ab5
PUBLISHED_TREE=aa927faaae5a19345a1266414aac23f0d9cef99d
ACTUAL_REMOTE_HEAD=f19b802bdb8aa262437e35cb7d4f340a21f11ab5
FINAL_WORKTREE_STATUS=clean, 0 changes

CONCRETE_DESIGN_BLOCKERS=two, both narrow and both stated above: D1 host database,
  D6 tenant read authority. Neither blocks the worker mechanism.
IMPLEMENTATION_READINESS_RECOMMENDATION=READY_FOR_BOUNDED_IMPLEMENTATION_ASSIGNMENT_ONCE_D1_AND_D6_ANSWERED
  The remaining eight decisions are injectable and do not block mechanism construction.
STATUS=F02_C_CP01_DESIGN_COMPLETE_AWAITING_CENTRAL_REVIEW
