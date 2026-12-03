# A7-CP01 R2 — end-to-end residual policy closure

Status: `R2_IMPLEMENTED_AND_EXECUTED / R2_FINAL_CLOSURE=NOT_SELF_AUTHORIZED`.
R1 remains closed; this document does not reopen it. R3/R4 were not started.

This record is prospective and self-contained. Evidence lives in
`development/r2_end_to_end_residual_policy/`; the executed candidate is
`a5e26bbab77b85239baec0049af5759d0f5b05fa` (tree `b67a7f69003b9ec043bd58bcdce764af98d42f91`,
parent `323b1fa4a43ae75840d432174a9eb750cfcd56b8`), on branch
`arena/2992a1da-agrisense`, from base `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d`
(`parallel/a7-secure-transport`).

## 1. What R2 actually implements

Two design gaps were left open by R1 and are now closed by code, not by prose:

1. **Route applicability itself.** `harness/a7h/r2_policy.py` derives, per canonical vector, whether
   the vector can cross the *selected* route (`envelope_supported_tls`: server-authenticated TLS,
   synthetic password principal, no mTLS) and at which source-owned stage it must terminate.
   It is derived from the accepted F01 authorities and the synthetic registry — it reads no
   expectation from the vectors it classifies. `DERIVED_F01_OUTCOME` is computed from the pinned
   validator, and the run asserts zero discrepancies against the source-declared outcome.
2. **Retained inbound delivery.** `harness/a7h/trusted_context.py` gained
   `ST_TRANSPORT_RETAIN = trusted_context.transport_policy_retain`. A retained inbound device
   message is refused **before** any freshness or session reasoning, because no accepted contract
   or registry authority defines a retained *upstream* class. This is a synthetic decision point
   (`B_TRANSPORT_RETAIN`) that Central must confirm or replace; it is deliberately not presented as
   a production retention policy, and it is never treated as a freshness decision.

Nothing else in the accepted ladder changed: stage order is still
principal → lifecycle → topic binding → raw parse → F01 → identity claim → session → boot →
binding revision → stream capability (then retain, then application policy).

## 2. R2-A — applicability matrix and coverage reconciliation

Derived population, all from `contracts/f01/vectors/v2/vectors.json` plus the v3 schema:

| quantity | value |
|---|---|
| canonical vectors (all versions) | 54 |
| at selected version `f01-msg/3.0` | 51 |
| v3 accept-expected / reject-expected | 32 / 19 |
| applicable on the selected route | **36** |
| not applicable on the selected route | **15** |

Of the 36 applicable: 20 are admitted by the boundary and 16 are refused by later source-derived
policy. Applicability by stage:

| expected boundary stage | vectors |
|---|---|
| `trusted_context.accepted` | 20 |
| `trusted_context.f01_validation` | 12 |
| `trusted_context.stream_capability` | 3 |
| `trusted_context.session_binding` | 1 |

Six applicable vectors carry message-level freshness data with no server-side freshness authority
(`telemetry`, `heartbeat`, `utc_min`, `utc_max`, `negative_zero`,
`unicode_exponent_safe_integer`); the route therefore validates and admits them without inventing a
clock policy — `NO_FRESHNESS_AUTHORITY` is recorded in every control that touches them.

The 15 non-applicable vectors are not forced through an inbound telemetry route. Twelve name
down-stream streams (`command*`, `capture_request`, `image_receipt*`, `null_scope`,
`noncanonical_scope`) and the server-owned ACL grants a device principal **no write** on them;
three (`duplicate_keys`, `underflow`, `malformed`) have no parsable content and can only be
observed at raw parsing. Full per-vector table:
`development/r2_end_to_end_residual_policy/candidate_a5e26bba_execution/r2a_vector_applicability_matrix.csv`
and the reconciliation with observed outcomes in `R2A_RECONCILIATION.md`.

## 3. R2-B — positive/negative controls on the actual selected route

Control `A7-R2-B:live` publishes **each of the 36 applicable canonical vectors byte-for-byte
unmodified** through the real route: TLS 1.3 listener, `verify_mode=CERT_REQUIRED`,
`check_hostname=True`, server certificate only (no client certificate — this is not mTLS),
synthetic password principal. For every vector:

* the delivered envelope's `raw_sha256` equals the canonical vector digest (bytes unchanged in
  transit, no wire-byte edits);
* the observed decision stage equals the derived stage and the admitted/refused result equals the
  derived application outcome;
* the trusted principal is the broker-authenticated one, never a payload claim or client id.

The ten required evidence items are all present per vector: canonical digest, wire length,
selected protocol version, canonical direction/stream, required transport route, expected topic,
expected synthetic principal, required tenant/node context, required boot/session/binding context,
derived F01 outcome, expected broker authentication and authorization outcome, expected boundary
stage, expected application outcome, applicability, non-applicability reason, freshness authority,
executed control id, and observed outcome.

Negative direction controls are in `A7-R2-A`: all 12 ACL-denied classes are refused by the broker
with PUBACK **0x87 (135, not authorized)** and never reach the boundary, and the three
unparsable vectors are refused at `raw_json_parse` after delivery.

A successful PUBACK is **not** application acceptance and is not reported as such: the ACL-denied
classes return PUBACK 135 while `published=True`, and every admission claim in the evidence comes
from the boundary journal, not from the publish result.

## 4. R2-C — protocol version policy

| case | observed |
|---|---|
| valid `f01-msg/3.0` | accepted (`trusted_context.accepted`) |
| missing version | refused, `f01_validation` |
| `f01-msg/9.0` | refused, `f01_validation`, "unsupported expected protocol_version" |
| downgrade `f01-msg/2.0` | refused, `f01_validation` — no silent downgrade |
| `" f01-msg/3.0"` (contradictory/whitespace) | refused, `f01_validation` |
| valid later *message* of the selected version | accepted |

A later *protocol* version is a different question and is recorded as
`UNRESOLVED_POLICY_REQUIREMENT`: no accepted forward-version authority exists, so the route does
not invent one. See
`candidate_a5e26bba_execution/R2C_VERSION_EVIDENCE.json`.

## 5. R2-D — boot, session, binding, principal, lifecycle

Identity (`A7-R2-D:identity`): valid current context is admitted; missing identity is refused at
`f01_validation`; a node claim contradicting the authenticated principal is refused at
`identity_claim` for both a cross-tenant claim and a same-tenant peer claim; a cross-tenant *route*
is refused by the broker (PUBACK 135); an authenticated but unmapped principal is refused by the
broker with PUBACK 135 and provably never reaches the boundary (asserted with bytes unique to that
case, so an earlier delivery cannot mask a leak); a revoked principal is refused at
`credential_lifecycle`. The authenticated principal is authoritative; no credential store, session
service or replay ledger was created.

Lifecycle and reconnect (`A7-R2-D:lifecycle`): stale `binding_revision`, superseded `session_id`
and superseded `boot_id` are each refused at their own stage; after the server-owned revision
advances, a message carrying the previous revision is stale and a message carrying the current one
is admitted on the same route; canonical `ack`/`result` bytes are re-admitted only on their own
stream topics (a payload stream that does not match the source topic stream is refused at
`stream_capability`); an MQTT reconnect re-authenticates the transport but does **not** authorize a
superseded application session; an authorized rotation is admitted and the previous session becomes
superseded.

Two accepted-route properties were discovered by these controls and are recorded as observations,
not defects:

* the receiver's explicit control-channel `reconnect` re-establishes the MQTT session **without
  restoring its subscription**, so a naive "reconnect then expect delivery" assertion fails. The
  controls now resubscribe explicitly and record that as its own observed fact
  (`subscription_restored_after_reconnect`, `resubscribed_after_reconnect`).
* because the adapter consumes each device message and republishes it into the trusted namespace,
  PUBACK for a publish with no subscriber on the *original* topic is reason **16**, not 0; delivery
  to the boundary journal is the only liveness evidence accepted here.

## 6. R2-E — stale, retained and expiry

* A retained inbound device message is refused at `trusted_context.transport_policy_retain`
  (adverse to the sender, correct for the route). The subscriber-visible retain flag is `false`
  because the adapter rebuilds the envelope, while the broker-derived envelope flag
  `broker_retain` is `true`; both are recorded, and the refusal is anchored on the broker-derived
  flag.
* A retained message carrying a superseded session is refused at `session_binding` — application
  policy decides, not retention.
* **Adverse observation, preserved as adverse:** a late subscriber did *not* receive a newly
  retained prohibited message within the bound, because that publish was itself refused. The
  earlier retained value was still redelivered to the late subscriber (journal record, stage
  `session_binding`, `broker_derived_retain=true`). The comparison key
  `matched_prohibited_retained` is a misnomer in the executed candidate: it compares the late
  subscriber's bytes against the *superseded-session* retained publish (case 3), not against the
  prohibited retained publish (case 2). The measurement is unaffected and is reported here as it
  actually compared; the key name is queued for renaming in the next candidate and is deliberately
  **not** edited post-execution, so the executed and published candidate stay identical. Retained
  storage on this route therefore cannot be used as evidence of policy acceptance, and
  "broker-expired absence" could not be separated from refusal — recorded as
  `ever_delivered_to_boundary=false` with an explicit observation string rather than a PASS claim.
* An inert down-stream command write by a device principal is refused by the ACL (PUBACK 135); no
  actuation path exists.

## 7. R2-F — accepted neighbours

Only directly affected neighbours were re-run, as accepted regressions:
`test_13_supported_tls.py` (9 controls, including prelaunch refusal, receiver mutation/reuse
refusal, unexpected-listener stop, argv enforcement, bounded nonzero exit) and
`test_12_supported_profile.py` (3 controls). They pass unchanged against the same candidate; the
earlier R1 dispositions are not restated or reinterpreted.

## 8. Execution, isolation and runtime identity (three separate digest domains)

* Candidate committed **before** execution; worktree clean before and after; `repo_pre.txt` ==
  `repo_post.txt` byte-identical (same commit/tree/parent, `repo_status_lines=0`).
* Execution inside `unshare -Urn`: distinct netns `net:[4026532085]` vs host `net:[4026531840]`,
  only `lo` present, no IPv4/IPv6 routes, no listening socket before or after, no surviving
  `mosquitto`/`a7h.boundary` process. Broker and receivers recorded `network_namespace` and
  listener ownership (`owned_by_this_broker=true`, bound `127.0.0.1`, ephemeral port). This is
  bounded evidence of a private namespace; it is **not** a claim of universal isolation, and it
  does not exclude same-UID substitution of the toolchain path on the host.
* Runtime identity at `<runtime_root>` was reconstructed **once** for R2 and reused.
  The three digest domains are kept apart and each is recorded with its own input definition:

| domain | definition | value |
|---|---|---|
| A — freeze record | `sha256` of `runtime_identity.json` bytes | `6430c9facc54b2a78304b5bc9d9c749a6d395fe3e5ad54b46e774ff44b3b9d0c` |
| B — content listing | `sha256` of sorted `sha256sum` text over every regular file in `toolchain/`, `plugin/`, `pylib/` | `8f6b6187e3c4ca2c9e6be01d6913702d2033afae1bbe256b37d0fab192cc0bf8` |
| C — source archives | plain `sha256` per archive | openssl `3ece7b957a36cdbbe4dde080d96efe099dc46287bdb586687f277e4f20444c52`, mosquitto `8edc7c2a7e71637795bb697367de08e9d7d00e21f7550adb983859428dafdf42` |

  Domain A is a record *about* a file, domain B is a *content listing*, domain C is per-archive.
  They are never added together or substituted for one another — the R1 `a063bb48…` conflation is
  not repeated here. Pre- and post-execution values are identical in every domain.
* Plugin RUNPATH resolves to the reconstructed Mosquitto build tree
  (`<runtime_root>/src/mosquitto-2.0.23/lib`); the plugin has no SONAME and is loaded as
  a module. No claim of binary equivalence to any historical build is made.
* `AUTHORITATIVE_RUNNER=DISABLED_EXIT_69` is unchanged: `harness/run_a7_cp01.sh` still refuses
  authoritative invocation. Nothing in R2 is an authoritative suite run.

## 9. Attempts, failures and corrections

`MAXIMUM_R2_RUNTIME_RECONSTRUCTIONS=1` was respected: one reconstruction, spent successfully.
The *candidate* chain was corrected repeatedly, and every failed attempt is preserved with its own
diagnostics under `development/r2_end_to_end_residual_policy/attempt_0N_failed/`:

| attempt | candidate | result | root cause |
|---|---|---|---|
| 01 | `52d6d63e` | 16 pass / 4 fail | a field did not exist on the derived row; two assertions targeted the wrong stage; the retain assertion read the subscriber flag instead of the broker-derived flag |
| 02 | `82de24f7` | 17 / 3 | same-deployment ordering (F01 `deployment mismatch` precedes the claim stage); replayed canonical bytes were sent on the wrong stream topic; a refused retained publish was not stored |
| 03 | `800644d3` | 17 / 3 | claim stage unreachable across deployments; `stream_capability` used as the observable for a topic/stream mismatch; PUBACK 16 vs 0 |
| 04 | `165607cd` | 17 / 3 | `observed`/`outcomes` naming error; explicit reconnect drops the subscription |
| 05 | `3062024e` | 18 / 2 | `deployment={...}` is not a schema field; reconnect/subscription again |
| 06 | `7e4240ab` | 19 / 1 | unmapped principal is refused by the ACL before the boundary |
| 07 | `6fdcd876` | 19 / 1 | absence assertion reused bytes that had already been delivered |
| 08 | `323b1fa4` | 19 / 1 | digest-only journal matching returned an older record for identical bytes |
| **09** | **`a5e26bba`** | **20 / 0** | — |

None of these corrections weakened a policy expectation. Two of them added observations that
would otherwise have been silently lost (the reconnect/subscription property and the
topic/stream binding stage), and one added a permanent anti-false-positive rule: any control that
re-sends identical bytes must index the delivery occurrence.

## 10. Explicit non-claims and open items for Central

* `R2_FINAL_CLOSURE=NOT_SELF_AUTHORIZED`. This is a submitted candidate for independent review, not
  a closure.
* Not claimed: mTLS (the selected route is server-authenticated TLS plus a synthetic password
  principal); property-mode as a candidate (rejected); exactly-once semantics; production
  behaviour; physical actuation; a locked transitive dependency environment; binary equivalence to
  any historical build; universal isolation.
* `UNRESOLVED_POLICY_REQUIREMENT` — retained inbound device messages: is refusal the intended
  policy, or must retention be modelled explicitly?
* `UNRESOLVED_POLICY_REQUIREMENT` — a later protocol version has no accepted forward-version
  authority; the route currently refuses anything other than `f01-msg/3.0`.
* `UNRESOLVED_POLICY_REQUIREMENT` — freshness: six applicable vectors carry timestamps with no
  server-side clock authority. They are validated, not adjudicated.
* `NOT_RUN` — no further runtime reconstruction is available in this session; any follow-up that
  needs new live evidence must be re-authorized by Central.
