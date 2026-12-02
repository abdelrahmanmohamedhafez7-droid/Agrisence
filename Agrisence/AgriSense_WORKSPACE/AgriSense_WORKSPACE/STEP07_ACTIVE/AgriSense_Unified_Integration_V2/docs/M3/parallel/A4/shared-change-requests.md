# A4 Shared Change Requests

Status as of the A4-06 delivery: **NONE genuine.**

## Criteria (what would qualify)

A shared change request exists only when ALL of the following hold:

1. The change touches an **accepted shared contract or shared dependency**
   (`contracts/f01/**`, shared REST/device schemas, `iot/*` accepted modules,
   `component_registry.json`, `config/workflow_graph.json`, protected components or
   registries, or any file in the 25 recorded shared-dependency fingerprints of
   `interface-inventory.json`).
2. The A4 lane has **concrete, source-grounded evidence** that the current accepted
   form is incompatible with a real integration need observed at the frozen baseline
   `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d` (not a hypothetical future-stage need).
3. The proposal is written as a **request** (proposed diff, rationale, compatibility
   analysis, test obligations) — never as an implementation. Accepted-contract changes
   are proposed only; the central integrator implements/reviews one versioned change
   at a time (handoff §5 central integration protocol).

## Why NONE at this checkpoint

- All F01 v1/v2/v3 references, JCS vectors, accepted B1/B2/B3.1 primitives and the
  61 R12 routes were consumed **as-is**; no incompatibility was found that an accepted
  artifact could not already express.
- Gaps observed during preparation (e.g., F01 has no cross-message ordering
  enforcement; no durable ingestion; no alert routes) are **future-stage scope**
  (B4/F02-C/F03/M3-G04 — see `future-design/`), not defects in accepted contracts.
  They are recorded as PLANNED capabilities in `interface-inventory.json`, not as
  change requests.
- The R11→R12 contract corrections (bounded literal-boolean/numeric handling,
  `api/unified_workflow.py` bool-coercion observations) were already reviewed and
  accepted upstream at R12/R13 history; A4 re-verified the recorded state and raised
  no new correction.
- The GUI prototype required no backend contract change: it renders fixtures through
  the existing inventory/fixture surface only.

## How a future request would be filed

Append a numbered entry here (SCR-001, …) with: affected artifact + recorded blob
digest, exact proposal, rationale with baseline evidence, compatibility analysis,
test obligations, and the lane/SHA requesting it. Then notify the central coordinator
through the owner. Until then, any consumer of A4 artifacts must treat all proposed
surfaces as PLANNED and every fixture as FIXTURE_ONLY.

PHYSICAL_ACTUATION=NOT_AUTHORIZED; MERGE=NOT_AUTHORIZED.
