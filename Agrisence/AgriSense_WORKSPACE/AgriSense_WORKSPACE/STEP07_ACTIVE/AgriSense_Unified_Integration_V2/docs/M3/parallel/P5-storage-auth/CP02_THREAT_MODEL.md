# CP02 Threat Model (bounded candidate)

**Classification:** `PROPOSED_BOUNDED_CANDIDATE` / `NOT_PRODUCTION_AUTHENTICATION`.
Threats are scoped to the CP02 authorization/membership candidate over the
disposable fixture. Mitigations are bounded synthetic controls; residual gaps are
recorded, not closed.

## Trust assumptions

- **Same-process trust.** A Python dataclass constructor is not a security
  boundary. CP02 assumes the embedding process supplies a trusted principal
  provider and does not defend against malicious same-process code.
- **Caller claims are not evidence.** `user_id/tenant_id/farm_id/plot_id/
  crop_session_id/device_id/role/permission/actor/scope` are claims validated
  against stored state on every decision.
- **No cached permission.** Authoritative membership/role/grant/ancestry is
  re-read inside the decision (and inside the write transaction for mutations).
- **Fixture expiry only.** Expiry is a positive-integer fixture tick window, not
  a token lifetime; no wall clock is read.

## Threat table

| ID | Threat | Mitigation (control) | Residual gap |
|---|---|---|---|
| TH-01 | Unauthenticated access | Missing/unknown/malformed/expired/revoked/inactive context + disabled account → default deny (t02_*). | No production authentication mechanism (owner-pending A6-D03). |
| TH-02 | Cross-tenant object read/update/delete/download | Membership resolved (user,tenant,farm,plot[,crop]) with tenant predicate; cross-tenant negatives with unchanged domain (t03_*). Causal M1 proves the tenant predicate is load-bearing. | No API/DB row-level security; legacy store has no tenant boundary. |
| TH-03 | Cross-tenant list leakage | `op_list/paginate/export` filter by resolved ancestry only; negative cases refuse before reading (t03_*_list/export). | — (candidate scope) |
| TH-04 | Nested farm/plot/crop/device mismatch | Ancestry resolved tenant→farm→plot→crop/device/record from stored state; mismatch → `DENY_NESTED_MISMATCH` (t04_*). | No crop-session entity in shared source. |
| TH-05 | Scope substitution / other-tenant membership reuse | Scope-not-covered → `DENY_SCOPE_SUBSTITUTION`; resolved-existence leak avoided in public denial. | — (candidate) |
| TH-06 | Role escalation via request field | `role/permission/actor/user_id/scope` claims refused (`DENY_REQUEST_AUTHORITY_FIELD`, t02/t06). | Provisional role vocabulary, not approved policy. |
| TH-07 | Stale authorization / revocation during operation | Decision+mutation in one `BEGIN IMMEDIATE`; revocation linearized at commit; before- and in-flight-ordering controls (T05). Causal M2 proves revocation is load-bearing. | No cross-process coordinator; SQLite single-writer only. |
| TH-08 | Forged actor | Actor is the resolved principal's `user_id`; caller actor claim refused (t06). | Same-process only (no auth protocol). |
| TH-09 | Device/human confusion | Device-domain session refused as human (`DENY_PRINCIPAL_DOMAIN_WRONG`); human device access requires active grant. Causal M3 proves domain check is load-bearing. | No production device principal change (F02/F03 untouched). |
| TH-10 | Unscoped fallback | Every operation requires an explicit scope claim; no default/unscoped path; missing record/scope → malformed (`DENY_MALFORMED_REQUEST`). | — (candidate) |
| TH-11 | Existence disclosure | Public denial is one of 3 strings; existing-vs-nonexistent byte-identical (`control_non_disclosure`). | — (candidate) |
| TH-12 | Stale permission cache | No cache; state re-read per decision (and in write txn). | — (candidate) |
| TH-13 | Refused request mutates state | Denial paths raise/return before any domain write; `domain_unchanged` asserted per denial; update/delete rollback. | — (candidate) |
| TH-14 | Audit tampering / missing audit | One immutable audit row per decision; update/delete refused by trigger; completeness asserted. | Audit is fixture-local; unified human audit across systems is A6-G15. |
| TH-15 | Ambiguous scope grants excess | Two overlapping active memberships → `DENY_AMBIGUOUS_SCOPE`. | — (candidate) |
| TH-16 | Pagination scope widening | Extra scope keys in pagination → `DENY_PAGINATION_SCOPE`; limit/offset bounds validated. | — (candidate) |
| TH-17 | Authority unavailable → fail open | Missing/unsupported provider → `DENY_AUTHORITY_UNAVAILABLE` / `DENY_PRINCIPAL_PROVIDER_UNSUPPORTED`; unexpected provider exception → fail closed. | — (candidate) |
| TH-18 | Silent production activation | `UnsupportedTrustedProvider` refuses; `resolve_principal` refuses any production-auth provider; classification is not-production. | production provider not implemented (by design). |

## Directive 03 correction revisions (only affected claims)

The following claims were revised after the independently observed CP02
defects (C02-R1..R4) and the §8 audit/history review. Supporting evidence:
`evidence/CP02-correction/`, `CP02_TARGETED_CORRECTION_REPORT.md`.

| ID | Revised claim |
|---|---|
| TH-04 | **Effective ancestry** now derives from the actual stored record row. The optional `crop_session_id` claim can only narrow or must match; omitting it never skips the governing crop-session lifecycle check (`DENY_RESOURCE_INACTIVE` identically with/without the claim). `history` is a documented historical read: a CLOSED crop session remains readable for immutable history while current membership is active (`HISTORY_CLOSED_CROP_POLICY`); a revoked membership still denies. Causal M5 proves this check is load-bearing. |
| TH-07 | Extends to **reads**: `_run_read()` opens a read-snapshot pre-check (`BEGIN`, no audit) then a finalizing `BEGIN IMMEDIATE` (the read linearization point) that re-runs the full decision, selects the protected data and appends the single final audit row before COMMIT. A revocation committed before the finalizing lock is respected (DENY, no data); a revocation attempted during it commits after the read. The pre-check decision is never reused as a permit; the target `record_uid` is pinned against target replacement. Causal M6 proves the finalization re-verify is load-bearing. |
| TH-13 | Refused operations (including malformed pagination/update value) never carry an ALLOW final audit; the persisted audit row always equals the returned decision (`audit_matches_decision`). §8A: the protected mutation and its mandatory success audit commit inside ONE `BEGIN IMMEDIATE`; an injected audit-write failure rolls the mutation back (no committed mutation without provenance). Causal M7 proves atomicity is load-bearing. |
| TH-14 | Audit truthfulness is strengthened: exactly ONE truthful final decision audit per completed request; the invalid-pagination/invalid-update paths no longer append a stale ALLOW. Causal M4 proves the truthful-audit path is load-bearing. |
| TH-08 | Historical rows written by `op_update`/`op_delete` now carry the ACTUAL trusted synthetic actor id, `actor_domain` and the operation `correlation_id` — the constant `human_fixture:authorized` label is removed. Caller actor fields remain refused. |
| TH-03/TH-11 (history) | `c02_record_history` is keyed by the immutable `c02_record.record_uid` and stamps `tenant_id/farm_id/plot_id/crop_session_id` at event time. Deletion cannot remove history; a reused `record_id` with a new `record_uid` exposes only its own history; re-parenting is refused by trigger; pagination is applied inside the scope-filtered query and cannot widen historical scope; historical authorization uses current membership while preserving original event provenance. |

Unchanged claims: TH-01, TH-02, TH-05, TH-06, TH-09, TH-10, TH-12, TH-15, TH-16,
TH-17, TH-18 (no production authentication/role policy/credential lifetime; no
API/DB row-level security; SQLite single-writer scope).

## Deliberately out of scope

Production authentication strategy, credential issuance/lifetime, migration,
backup/restore, retention/deletion policy, cross-domain transaction coordinator,
F04 ACTIVE recovery, F02 lease epoch (`A6-D03..D10`; CP03 storage/migrations).
