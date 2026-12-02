# A4-05 Future-Design Work Packages (`future-design/`)

Status: PLANNED · design/test plans only · **NO_DOWNSTREAM_IMPLEMENTATION** — no executable production change is made by this directory. Baseline: `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d`.

Twelve downstream work packages, each with the same 14 sections, prepared from the A4 handoff §A4-05 table and V4 §4.2/§6/§8 (source-grounded; every citation hash-verified at build time by `conformance/tools/build_future_design.py`).

| WP | Package | Execution gate (handoff) |
|---|---|---|
| WP-01 | [B4 — Trusted in-process f01-msg/3.0 telemetry/heartbeat atomic ingestion](./WP-01-b4-trusted-v3-ingestion.md) | Execution gate (handoff): 'S5 accepted, owner authorizes B4'. |
| WP-02 | [F02-C — Independent durable freshness/recovery status](./WP-02-f02-c-durable-freshness-recovery.md) | Execution gate (handoff): 'B4 accepted'. |
| WP-03 | [F03 — Command ledger, transactional outbox, reconciliation](./WP-03-f03-command-ledger-outbox.md) | Execution gate (handoff): 'F02 accepted and command design reviewed'. |
| WP-04 | [F04 — Secure continuous transport (MQTT candidate) integration](./WP-04-f04-secure-transport.md) | Execution gate (handoff): 'F03 and transport review'. |
| WP-05 | [F05 — IoT integration acceptance gate](./WP-05-f05-iot-integration-acceptance.md) | Execution gate: after F04 and at the F05 integrated gate. |
| WP-06 | [M3-G01 — Users/roles/membership, tenant auth & authorization](./WP-06-m3-g01-tenant-auth.md) | Execution gate (handoff): 'accepted dependencies and design approval'. |
| WP-07 | [M3-G02 — Durable autonomous scheduler/workers](./WP-07-m3-g02-autonomous-scheduler.md) | Execution gate (handoff): after actual durable contracts are fixed. |
| WP-08 | [M3-G03 — Camera capture scheduling, durable storage, inference jobs](./WP-08-m3-g03-camera-inference-jobs.md) | Execution gate (handoff): after actual secure transport + reviewed storage. |
| WP-09 | [M3-G04 — Faults, incidents, alerts, notification delivery](./WP-09-m3-g04-faults-alerts.md) | Execution gate (handoff): after actual durable status and provider review. |
| WP-10 | [M3-G05 — Component lifecycle hardening (MOD-01..12 executable acceptance)](./WP-10-m3-g05-lifecycle-mod01-12.md) | Execution gate (handoff): after actual component/graph/profile/adapter integration. |
| WP-11 | [M3-G06 — Six-journey integrated acceptance (J1–J6)](./WP-11-m3-g06-six-journey-acceptance.md) | Execution gate (handoff): all corresponding prior gates. |
| WP-12 | [M5 — Release/deployment readiness (Gate SW boundary, staging, handoff)](./WP-12-m5-release-readiness.md) | Execution gate: V4 §8.2 software portion (5.01 reproducible clean install + artifact hashes + full tests; 5.02 approved deployment + auth/TLS/ACL + secrets/provisioning + backup/restore + worker monitoring; 5.03 J1–J6 + simulated IoT + faults + replacement/rollback + GUI/REST contract tests; 5.04 runbook/evidence matrix; 5.05 exact candidate manifest + independent review + owner readiness decision). |

## The 14 sections (identical in every package)

1. Purpose and scope
2. Source paths and symbols to reuse
3. Current code/assets at the R12 baseline
4. Accepted predecessors and evidence
5. Prerequisites and execution gate
6. Boundaries and prohibitions
7. Open decisions (owner/coordinator)
8. Candidate data and contract changes (proposals only)
9. Test obligations
10. Evidence and definition of done
11. Dependencies on other lanes/workstreams
12. Risks and failure modes
13. Distinctions from similarly named or related work
14. Status vocabulary and non-commitment

## Naming distinction (required by the handoff)

`M3-G01`..`M3-G06` in this directory are the **V4 §6.7 M3 milestone gates** (G01 tenant auth, G02 autonomous scheduler, G03 camera/inference, G04 faults/alerts, G05 lifecycle MOD-01–12, G06 six-journey acceptance). They are **distinct from any 'G01'/'G02' labels used inside A1 lane's S3 acceptance records** — those are A1-internal work-item numbers with no M3-gate meaning. A4 consumes no A1 moving head and asserts nothing about A1's internal numbering. See WP-06 §13 and WP-07 §13 for the per-package distinction notes.

## Regeneration and check

```bash
python3 conformance/tools/build_future_design.py <a4_dir> <backend_root>        # rebuild (deterministic)
python3 conformance/tools/build_future_design.py <a4_dir> <backend_root> --check # verify committed files
```
