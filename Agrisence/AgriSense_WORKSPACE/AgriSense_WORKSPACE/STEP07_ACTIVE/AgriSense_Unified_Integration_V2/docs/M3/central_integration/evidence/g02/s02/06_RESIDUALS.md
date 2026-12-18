# GC-G02 S02 — residuals, stated rather than dressed up

Two S01 residuals are **not** closed by this cycle, one is closed only partially, and one
S02-level question is left to Central. Each entry says what is missing, why it is not a
stub or a shortcut, and what would have to be decided before it can be built.

## 1. Broader soil / nutrition / rule-evaluation handlers — NOT DELIVERED

S02 wired exactly one additional family (climate, through the accepted
`evaluate_vent_decision`) and did not add soil or nutrition handlers.

Reason: the accepted composition in `api/unified_workflow.py` is not "call a function". A
scheduled nutrition occurrence would have to be `guard_consumer_evidence("rule1", payload)`
→ `analyze_soil(rule1_payload)` → `assess_nutrition(rule1_result, structured_nutrients=…)`,
where the payload carries per-nutrient structured provenance (method, unit, dimensional
evidence) that the accepted evidence gate inspects before anything is computed. The G02
scoped read path (`services/g02/sensors.py`) exposes *projected channel readings* with
freshness and provenance — deliberately not that structured per-nutrient evidence, and it
refuses rather than promoting a bare reading to independent evidence. Building the handler
therefore requires a new **evidence-adapter contract** between the F02-C projection and the
Rule 1 consumer gate: which channels may stand as structured nutrient evidence, with what
method/dimensional provenance, and who owns the refusal when the F02-C projection carries
less than the gate requires.

That is a Central/domain-owner decision about evidence semantics, not an implementation
detail. Inventing an adapter here would create exactly the thing this project keeps
rejecting: a second, weaker definition of "eligible evidence", reachable by schedule.
Writing a handler that calls `assess_nutrition` with empty `structured_nutrients` would be a
stub wearing a real function's name — it would always return "nutrition missing" and would
be counted as delivered work.

Until the adapter contract exists, the scheduler's authority is unchanged: a
`soil.nutrition.*` family has no declared permission, so `authorize()` refuses it with
`PERMISSION_NOT_DECLARED` and the job is blocked without any effect.

Partial closure: Rule 4 advisory (`soil.irrigation.advisory`) is delivered and exercised in
the soak and in the frozen campaign; climate is delivered.

## 2. P7 alerts / notifications consumption — NOT DELIVERED

`parallel/p7-g04-alerts-notifications` is a protected **reference** at
`dbad70eb21ea8e12644b78b600b69e34ee35cf97`. It is not merged into this branch and its
interface does not exist in this clone (no `P7` import, no notification module, no alert
sink is reachable from `services/` or `iot/` — verified by search, recorded at CP00).

G02 therefore does not emit alerts, does not claim to, and does not invent a sink. A
scheduler that "publishes an alert" into a locally invented interface would be fabricating
exactly the evidence Central rejected for the camera consumer. When the P7 lane is accepted
and merged, the natural integration point already exists and is durable: the terminal
dispositions (`blocked` with its code, `failed` terminal, `EFFECT_OUTCOME_UNCERTAIN`) plus
the audit trail; no scheduler semantics would need to change.

## 3. Physical enablement — FALSE, unchanged

No physical actuation, no broker command, no node command was issued or simulated in this
cycle. The camera family's consumer is genuinely unavailable and is reported as
`CAMERA_CONSUMER_UNAVAILABLE` / `PHYSICAL_ENABLEMENT_DISABLED`; the climate and irrigation
handlers produce receipts, never commands. `PHYSICAL_ENABLEMENT=FALSE` stands.

## 4. Environment variable naming inconsistency observed (recorded, not fixed)

The API reads `AGRISENSE_G02_ROOT` (`api/app.py:2847`), while the accepted G01 reads
`AGRISENCE_G01_DB` and `AGRISENCE_G01_BOOTSTRAP_TOKEN` (`services/g01/api_scope.py:48`) —
the spelling differs by one letter (`SENSE` vs `SENCE`). Each is honoured exactly as
spelled, and every control sets both explicitly, so there is no ambiguity in behaviour —
but a reviewer will notice the asymmetry. It is recorded here rather than
renamed mid-cycle: renaming an environment variable is a deployment-interface change and
belongs to the owner of the deployment contract, not to a bounded evidence cycle.

## 5. Not started, by instruction

`G03` and `G04` are not started. Nothing in this cycle merges, deploys, actuates, or
modifies a protected reference.
