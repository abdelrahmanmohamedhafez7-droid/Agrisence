# GC_OWNER_G01_ARCHITECTURE_APPROVAL_01 — owner approval record

Checkpoint: `GC_S03` / CP01. This record replaces the S02 statement that all ten
G01 architecture decisions were "owner pending". They are not pending: the owner
approved the direction.

Four distinct states are used from here on and are never collapsed:

| state | meaning |
|---|---|
| `OWNER_DIRECTION_APPROVED` | the owner approved the architectural direction |
| `DETAILED_CONTRACT_IMPLEMENTED` | the detailed contract exists in source on this host |
| `LOCAL_QUALIFICATION_PENDING` | host-local qualification of that contract is not yet complete |
| `PRODUCTION_OPERATION_APPROVAL_PENDING` | operating it in production is not authorized |

## Approved direction (D01–D10)

| id | decision | state |
|---|---|---|
| D01 | SQLite is retained as the storage engine | `OWNER_DIRECTION_APPROVED` |
| D02 | Local-first operation; no mandatory cloud dependency | `OWNER_DIRECTION_APPROVED` |
| D03 | Server-side revocable sessions; secure password handling | `OWNER_DIRECTION_APPROVED` + `DETAILED_CONTRACT_IMPLEMENTED` |
| D04 | Separate human and device credential domains | `OWNER_DIRECTION_APPROVED` + `DETAILED_CONTRACT_IMPLEMENTED` |
| D05 | Supervised, admin-authorized enrollment and revocation | `OWNER_DIRECTION_APPROVED` + `DETAILED_CONTRACT_IMPLEMENTED` |
| D06 | Identity derived from verified server-side context, never caller-supplied | `OWNER_DIRECTION_APPROVED` + `DETAILED_CONTRACT_IMPLEMENTED` |
| D07 | Owner / Operator / Viewer with a deny-by-default matrix | `OWNER_DIRECTION_APPROVED` + `DETAILED_CONTRACT_IMPLEMENTED` |
| D08 | Preserve history; no deletion | `OWNER_DIRECTION_APPROVED` + `DETAILED_CONTRACT_IMPLEMENTED` |
| D09 | SQLite Online Backup + verified isolated restore | `OWNER_DIRECTION_APPROVED` + `DETAILED_CONTRACT_IMPLEMENTED` (reuses the conserved P5 primitives) |
| D10 | Additive versioned migration with rollback and conservation | `OWNER_DIRECTION_APPROVED` + `DETAILED_CONTRACT_IMPLEMENTED` |

## Still genuinely open

* `LOCAL_QUALIFICATION_PENDING` — D09 RPO/RTO figures and the M5 deployment
  topology are not established; no restore has been qualified natively.
* `PRODUCTION_OPERATION_APPROVAL_PENDING` — nothing in this checkpoint
  authorizes production operation, authority activation or physical actuation.

`G01_AUTHORITY_ACTIVATED=FALSE`. `PHYSICAL_ENABLEMENT=FALSE`. No owner decision
was inferred by this agent; the direction above is recorded, not extended.
