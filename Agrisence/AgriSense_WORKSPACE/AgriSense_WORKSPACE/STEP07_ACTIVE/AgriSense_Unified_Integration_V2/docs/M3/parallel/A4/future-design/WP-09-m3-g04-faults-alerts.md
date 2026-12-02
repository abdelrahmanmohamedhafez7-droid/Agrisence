# WP-09 — M3-G04 — Faults, incidents, alerts, notification delivery

Status: PLANNED (future work package; design/test plan only) · Lane: A4 (preparation) · Baseline: `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d` (`parallel/integration-preparation`).

> This is a downstream work package prepared by the A4 integration lane. It performs NO executable production change (NO_DOWNSTREAM_IMPLEMENTATION). Execution happens only at its named gate with owner/coordinator authorization. Contract status vocabulary: `IMPLEMENTED_AT_R12` / `REFERENCE_OFFLINE_ONLY` / `PLANNED` / `BLOCKED` / `FIXTURE_ONLY` (implementation vs evidence status always kept separate).

## 1. Purpose and scope

M3-G04 prepares the downstream stage named by V4 and the A4 handoff §A4-05 table. Scope of THIS package: an exact, source-grounded crosswalk (current assets, prerequisites, open decisions, candidate data/contracts, test obligations, DoD) so the future stage executes without re-discovery or re-design. Handoff-doc §A4-05 table text transcribed at A4-05 execution time (the uploaded handoff document lives outside the repository); quotations below are the lane's recorded copy.

## 2. Source paths and symbols to reuse — source paths and symbols to reuse

All paths are relative to the backend root at the frozen baseline; hashes computed at build time (a missing citation fails the build):

| Path | Role | sha256 @ baseline | Bytes |
|---|---|---|---|
| `rules/rule4_dynamic.py` | R12's only alert-adjacent signal: result 'alert' flag (line 67-77 area) | `50a24cd1af93b495da066fcc133f31f8acd23ee328840ef794729a5f871802d2` | 21100 |
| `api/app.py` | R12 posture: NO alert routes exist (A4-01 evidence: zero alert endpoints) | `aae28c6dd1b0b028f24971cb5832bde28fd6c13b9c7b722c297eb4ad72686ce2` | 120591 |
| `docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md` | V4 §6.7 G04 row (LED/buzzer/FCM semantics) | `61d2ec028e679c510829ae94fa23d1e3908950b1aa62ece0f74900b754b1309d` | 71112 |
| `docs/M3/parallel/A4/gui-prototype/README.md` | A4-04 alerts view: G04 PLANNED stated explicitly (fixture-only placeholder surface) | `33873716777011f80c02e55360ac2350b0518dc6770d18db2342630df969c6fd` | 7730 |
| `iot/f02_schema.py` | disposition vocabulary an incidents ledger would align with | `527def199f1aa4b752b7955be7fe8842f213b80b3e322f847a70320047ef97c3` | 28547 |

## 3. Current code/assets at the R12 baseline

R12 has NO alerting surface: zero alert routes in the A4-01 inventory; the only alert-adjacent signal is Rule4's result 'alert' boolean. Notification delivery is PLANNED (M3-G04). The A4-04 GUI alerts view exists as a fixture-only placeholder that says exactly this.

## 4. Accepted predecessors and evidence

Named prerequisite (handoff gate): 'actual durable status and provider review' — F02-C durable status plus a reviewed notification provider decision.

## 5. Prerequisites and execution gate

Execution gate (handoff): after actual durable status and provider review. V4 G04 acceptance: low tank/no flow/unknown vent/offline/invalid reading/camera/model/disease failures covered; no alert storm; recovery requires evidence; provider failure visible. LED: red fault/unsafe, green only required-healthy/fresh, yellow 2s nonblocking AFTER durable upload receipt (not inference); buzzer critical/mute-not-resolution. Real external push only if configured and tested.

## 6. Boundaries and prohibitions

No provider integration, no FCM registration, no LED/buzzer firmware behavior in A4. No physical device behavior claims. Alert content must not fabricate measurements or diagnoses. FCM/provider choice stays conditional on owner review (handoff open decision).

## 7. Open decisions (owner/coordinator)

Owner decisions outstanding (handoff): retention/FCM/provider; notification delivery channels; severity taxonomy sign-off. Coordinator: dedup/ack/mute semantics review.

## 8. Candidate data and contract changes (proposals only)

Candidate (proposal only): central faults/incidents model (severity, dedup, ack vs resolve), notification outbox with delivery retries, conditional FCM integration with registration/revocation, LED/buzzer INTENT records (execution belongs to firmware/M4-C, never here).

## 9. Test obligations

Handoff G04 'Outputs now' (transcribed): faults/incidents/dedup/ack/mute/resolve/notification outbox, FCM conditional, LED/buzzer design/test cases. Concretely: alert-storm suppression tests; ack-vs-resolve state tests; recovery-without-evidence rejection; provider-failure visibility; dedup across sources; LED color-decision table tests (yellow gated on durable receipt, never on inference); buzzer critical/mute semantics; outbox retry ordering.

## 10. Evidence and definition of done

DoD: every s9 case specified; no alert storm under injected fault floods; provider failures visible not silent; LED/buzzer intents provably non-actuating in software; evidence on integration SHA.

## 11. Dependencies on other lanes/workstreams

F02-C: durable status feeds fault detection; G03: camera/model failure events; F03: command failure events; external push provider (owner decision); firmware team consumes intents only after M4-C review.

## 12. Risks and failure modes

Alert storms drowning operators (mitigation: dedup/suppression tests); false recovery (mitigation: evidence-required resolution); provider lock-in (mitigation: outbox abstraction); intent-to-actuation confusion (mitigation: intents stay records; Gate D unchanged).

## 13. Distinctions from similarly named or related work

G04 != the Rule4 'alert' boolean (an in-result flag, not an incident system); G04 != GUI alerts view (A4-04 placeholder states PLANNED); G04 != F02-C (status vs incident lifecycle).

## 14. Status vocabulary and non-commitment

Package status: PLANNED. Evidence status of THIS document: source-grounded crosswalk at `d57dfd05`; no execution evidence exists or is claimed. Preparation artifacts (A4-01 inventory, A4-02/A4-03 packages, A4-04 GUI fixtures) are REFERENCE_OFFLINE_ONLY / FIXTURE_ONLY inputs, never acceptance evidence for this package. Nothing here commits any lane, gate, owner or timeline; the central coordinator and owner decide execution. PHYSICAL_ACTUATION=NOT_AUTHORIZED; MERGE=NOT_AUTHORIZED.
