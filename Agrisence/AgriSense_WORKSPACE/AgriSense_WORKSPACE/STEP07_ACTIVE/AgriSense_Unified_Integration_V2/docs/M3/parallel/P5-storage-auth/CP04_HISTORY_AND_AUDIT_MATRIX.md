# CP04 History, Audit and Pagination Matrix

**Checkpoint:** `P5_CP04_BACKUP_RESTORE_HISTORY_AND_AUDIT` (Directive 04 §17, P5-T11)
**Classification:** `PROPOSED_BOUNDED_CANDIDATE` / `NOT_PRODUCTION_AUTHENTICATION`
**Interface version:** `p5-cp04-interface/0.1.0`
**Policies:** `HISTORY_POLICY = immutable_uid_scoped_provenance_history_paginated_and_revalidated`; `PAGINATION_POLICY = untrusted_bounded_limit_offset_bound_to_resolved_scope_no_snapshot_export_claim`

Executed in `cp04_history.run_history_controls()` (8 controls, all pass) over
disposable `p5-cp02-*` /tmp fixtures, extending the corrected CP02 candidate
history seam (`cp02_authorization.op_history`, `_run_read`, `_authorize`,
`_resolve_membership`, `_resolve_hierarchy`).

## 1. §17 requirement → control matrix

| §17 item | Control | Key observed result |
|---|---|---|
| current valid membership controls historical access | `current_membership_controls_history` | allowed, total ≥ 1, audit matches decision |
| revoked membership refusal | same | `DENY_MEMBERSHIP_REVOKED`, value None, audit matches, domain unchanged |
| cross-tenant historical IDOR | `cross_tenant_history_denied_no_disclosure` | `DENY_NESTED_MISMATCH`, value None, no disclosure |
| overlapping local identifiers | same | own `rec-6` isolated in tenant B, events `['created']` |
| deleted-resource history survival | `deleted_history_survives_and_uid_reuse_isolated` | after delete rows `['created','deleted']`; immutable update/delete blocked |
| record identifier reuse | same | new immutable `ruid-rec-3-reused`, reuse events `['created']`; original uid history preserved `['created','deleted']` |
| immutable original record UID | same | history keyed by `record_uid`, not `record_id` |
| original actor and tenant provenance | `actor_and_tenant_provenance_preserved` | latest actor `alice`, domain `human_fixture`, tenant `p5-ta`, correlation id preserved |
| forged actor / authority field | same | `DENY_REQUEST_AUTHORITY_FIELD`, value None, audit matches |
| role downgrade | `role_downgrade_keeps_history_read_refuses_write` | owner→viewer: update `DENY_ROLE_LACKS_PERMISSION`, history read still allowed |
| historical access after isolated backup/restore | `history_after_isolated_backup_restore` | pre/post events identical `['created','updated']`; restored read allowed; revoked refused `DENY_MEMBERSHIP_REVOKED`; candidate state complete; authority activation `PENDING_AUTHORITATIVE_RECONCILIATION` |
| consistent paginated history | `pagination_consistent_and_revalidated` | page sizes `[2,2,0]`, totals `[4,4,4]`, combined ids sorted unique, count ≥4 |
| deterministic ordering + stable tie-breakers | same | `history_id` ordering ascending, combined ids sorted/unique |
| malformed pagination request | same | `limit=0` and non-int → `DENY_MALFORMED_REQUEST` |
| cross-scope pagination request | same | smuggled `tenant_id` → `DENY_PAGINATION_SCOPE` |
| stale offset | same | offset 50 → empty items, total still 4 |
| authorization revalidation on EVERY page | same | page 1 allowed; revoke `m-alice`; page 2 → `DENY_MEMBERSHIP_REVOKED`, value None |
| new events arriving between pages | same | page 1 stable after a new event; total grows by 1; new `updated` event lands at the last page; **no snapshot-consistent multi-page export is claimed** |
| denied operation leaves protected history unchanged; single audit row equals final decision | `denied_history_read_leaves_domain_unchanged_single_audit` | denied `DENY_MEMBERSHIP_ABSENT`, value None, domain digest unchanged, exactly one audit row, audit matches denied & allowed decisions |

## 2. Pagination contract

- `limit` ∈ `[1, 100]`, `offset` ≥ 0, both `int`; a scope/tenant key smuggled
  into pagination is `DENY_PAGINATION_SCOPE`; malformed → `DENY_MALFORMED_REQUEST`.
- A pagination cursor/offset is **untrusted input**, never proof of permission;
  pagination is bound to the resolved scope inside the scope-filtered query.
- Authorization is revalidated on **every** page (a revocation between pages
  refuses the next page). No snapshot-consistent multi-page export is claimed:
  append-only history ordered by `history_id` places new events at the end and
  increases `total`; earlier pages stay stable.

## 3. History identity and immutability

- History rows are keyed by the immutable `record_uid` and stamped with the
  original scope at event time; a reused `record_id` can never expose the
  previous instance's history.
- Immutable `c02_record_history` (and `c02_auth_audit`) triggers block update
  and delete (`RAISE(ABORT)`); deleted-resource history survives.

## 4. Provenance and audit coupling

- Actor/tenant provenance is taken from the trusted resolved principal
  (`FixturePrincipalProvider`), never a caller claim; a caller-supplied actor is
  refused (`DENY_REQUEST_AUTHORITY_FIELD`).
- Denied reads never mutate protected domain history; the single audit row
  appended for an operation equals the final decision (outcome + reason_class +
  action).

## 5. Non-claims

- Not production authentication or a production history/audit API.
- Paginated history is not a snapshot-consistent multi-page export.
- History controls run on bounded synthetic CP02 fixtures only.
