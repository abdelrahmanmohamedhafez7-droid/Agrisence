# CP02 Implementation Record

**Checkpoint:** `P5_CP02_AUTHORIZATION_AND_MEMBERSHIP_CORE`
**Classification:** `PROPOSED_BOUNDED_CANDIDATE` / `NOT_PRODUCTION_AUTHENTICATION` / `NOT_SHARED_API_IMPLEMENTATION`
**Tested executable:** `97954ad38b77f19abf336ec458cab128b3e49405` (tree `04ae72d0dee1ddc5ee4dc98b57995f4e00c83a56`)

## Commits (execution branch, entry head `b4d1a0c6`)

| Order | Commit | Tree | Content |
|---|---|---|---|
| 1 | `d94ad1c4` | `9c87976b` | CP01 correction increment (docs-only) + authority files |
| 2 | `97258d9d` | `74ff7b17` | CP01 causal predicate hardening (executable) |
| 3 | `532eec92` | `c8022434` | CP02 candidate modules/tests/runner (executable) |
| 4 | `97954ad3` | `04ae72d0` | causal subject copy avoids shared F04 conftest (`--noconftest`) — **tested executable** |

Later docs-only commits (packet + evidence) leave the executable subtree
byte-identical to `97954ad3`.

## Modules and interfaces

| Module | Public surface | Notes |
|---|---|---|
| `cp02_interface.py` | constants, `ROLE_PERMISSIONS`, `ACTION_PERMISSION`, `DENIAL_TAXONOMY`, `public_denial`, `ResolvedPrincipal`, `TrustedPrincipalProvider`, `RequestClaims`, `Decision`, `AuditContext`, `PrincipalResolutionRefused`, `INTERFACE_VERSION='p5-cp02-interface/0.1.0'` | stdlib only; importable leaf for a consumer. |
| `cp02_fixture_db.py` | `create_fixture`, `open_connection`, `domain_digest`, `audit_digest`, `audit_count`, `dispose_fixture_root`, CTX_* refs | disposable SQLite; WAL + FK; immutable history + audit triggers. |
| `cp02_principal.py` | `FixturePrincipalProvider`, `UnsupportedTrustedProvider`, `resolve_principal` | trusted principal seam (fixture only). |
| `cp02_authorization.py` | `evaluate_decision`, `op_list/detail/nested_lookup/download/export/history/paginate/update/delete` | core decision + ops; transaction-owned mutations. |
| `cp02_revocation.py` | 6 revocation/concurrency controls + `revoke_membership_on_connection` etc. | barriers + separate connections; no sleep race. |
| `cp02_audit.py` | 3 audit controls | completeness/immutability + non-disclosure + refused-mutation. |
| `cp02_cases.py` | `CASES`, `ALL_CASE_NAMES` (75), `run_case_full` | t01..t07 + aux. |
| `cp02_a6_adoption.py` | `A6_INT_01_PREDICATES`, `APPLICABILITY_MATRIX`, `reconcile`, `run_enforcement_controls`, `reconcile_actual_cp02_case_records` | A6_INT_01 stays open. |
| `cp02_causal.py` | `MUTANTS` (3), `run_mutant`, `run_campaign` | disposable copies; never committed. |
| `run_cp02.py` | CLI | writes result JSON. |

## Invariants (enforced by tests)

1. **Default deny** — missing principal, unknown/unsupported action, malformed
   claim, ambiguity, revoked/inactive/absent membership or grant, inactive
   resource, missing/unsupported provider all deny.
2. **Claims ≠ evidence** — authority-ish request fields refused; `user_id` taken
   from stored principal.
3. **No cached permission** — state re-read per decision and inside the write
   transaction.
4. **Refusals never mutate domain state** — domain digest unchanged per denial;
   update/delete roll back on any failure.
5. **One immutable audit row per decision** — trigger-refused update/delete.
6. **Non-disclosing public denial** — 3 strings only; existing vs nonexistent
   identical.
7. **Principal domain boundary** — device session refused as human.
8. **Revocation linearization** — commit-ordered; deterministic controls.

## Same-process trust assumptions (explicit)

- A dataclass constructor is not a security boundary; callers in the same
  process can forge `RequestClaims`/`ResolvedPrincipal`.
- Authorization correctness depends on the embedding process injecting a
  trusted provider; CP02 itself offers no cryptographic or process boundary.
- The fixture provider is deliberately non-confusable with real authentication
  (`fixture_only`, `is_production_authentication=False`, provenance
  `cp02_fixture_auth_session`).

## Guarantees NOT provided

Production authentication, credential issuance/lifetime, cross-process
coordination, migration, backup/restore, full T11 historical audit across
systems, causal constraint mutations (CP03).
