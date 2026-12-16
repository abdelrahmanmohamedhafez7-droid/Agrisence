# D60-R5 Final Successor Handoff Input Inventory

- **Directive:** `DIRECTIVE 60-R5` (`DECISION_ID=F05_D60_R5_FINAL_BLOCKER_CLOSURE_01`, `CHECKPOINT=F05_IOT_INTEGRATION_GATE`)
- **Branch:** `arena/803721a2-agrisence`
- **Status Flags:** `F04_PRIOR_ACCEPTANCE=PRESERVED`, `F05_ACCEPTED=FALSE`, `CENTRAL_PROMOTION=DEFERRED`, `SUCCESSOR_ACTIVATION=NOT_YET`

| Artifact / Asset | Identity / SHA-256 / Blob | Description & Location |
| --- | --- | --- |
| Entry Baseline (`CP05`) | `78d239631654f010f4ddd250fd37ec19942fdb62` | Entry tree `6de1a8e3e43187486b62855f75c2cbc37c0a97b6` |
| D60-R5 `CP01` Commit | `d4c3393cab4674fc661c9bb9269dfe9287ea0a25` | Source + A5 + `HW01`–`HW14` published before runtime qualification |
| `iot/f03_clock.py` (Post-Fix) | `blob=25f3c3287ee68ae7aa8456799a14dfd142c815e6` (`sha256=20b09a5b...`) | Replaced lexical `<= ?` with 1-row check, `compare_instants`, CAS `IS ?`, `rowcount == 1`, post-state verify |
| `tests/test_f04_reuse_predicates.py` (Post-Fix) | `blob=0cdb2c2852a9a0053b106b81f7e8c5633f511884` (`sha256=2b293dbe...`) | Historical CP02/D1/OE/D55 pins verbatim + bounded D60-R4 `iot/f03_contracts.py` (`7276cc8e...` -> `2bec8ce4...`) + drift discriminator |
| `tests/test_f03_d60_r5_high_water_controls.py` | `blob=8e043050fc944ecd54d0c1aae992c2b933fcbd5b` (`sha256=1fc14ddb...`) | Deterministic real-SQLite `HW01`–`HW14` controls (`21/21` pass) |
| `iot/f03_contracts.py` | `blob=2bec8ce4bc837b0aeeb58df3c9e477825e42a2b3` (`sha256=68599714...`) | Unchanged since D60-R4; covered by `A5_D60_R4_AMENDED_PINS` |
| `services/pump_simulation.py` | `blob=c6fa63cf42435d188d53bb60ebf0f8a396b9c804` (`sha256=594a9914...`) | Unchanged since D60-R4 |
| `iot/f01_contracts.py` (Frozen) | `blob=33b3d6330de56f6df14e97790a25e30c21a0f45f` (`sha256=2798037d...`) | Byte-unchanged; `552/552` conformance noninterfered |
| `iot/f02_ingest.py`, `iot/f02_sessions.py`, `iot/f02c_read.py` | `8d42790c...`, `bcead1bf...`, `bd49046c...` | Byte-unchanged; `F02-C fee52a1a` verified `68/68` |
| `iot/f04_domain_reconciliation.py`, `services/persistence.py` | `239c048a...`, `2a8e6fbb...` | Byte-unchanged |
| Surviving P1 Runtime (`C13`) | `1d3207178a95280b40c31096c029d9d68eb3dd9364a0b302509d5b66e659d2a0` | `/home/user/p1-{runtime,broker,evidence}-d60r4a` (`10/10` A06 `junit-d60r5-a06-10of10.xml`) |
| `37_D60_R5_CLOCK_HIGH_WATER_BASELINE.md` | Packet doc (`CP01`) | Pre-fix `9/21` & `2/10` baseline failure evidence |
| `38_D60_R5_CLOCK_AND_A5_CLOSURE.md` | Packet doc (`CP01`) | Production `f03_clock.py` & A5 pin closure |
| `39_D60_R5_IMPACT_REQUALIFICATION_AND_NONPASS_RECONCILIATION.md` | Packet doc (Final) | Fresh D60-R5 impact runs (`1,632` pass, `0` skips), noninterference, P5 & 20-nonpass reconciliation |
| `40_D60_R5_FINAL_F05_QUALIFICATION_CANDIDATE.json` | Packet JSON (Final) | Machine-readable final F05 candidate packet (`f05_accepted=false`) |
| `41_D60_R5_SUCCESSOR_HANDOFF_INPUT_INVENTORY.md` | Packet doc (Final) | This handoff inventory |

## Protected References & Workspace Verification

- `/home/user/Agrisence`: untouched at `a3d19838a21d3171170545d561fcf727a41a894f`.
- `main`: `d80f903eb4d980c8e21d64447c31fc904f860a86` (untouched).
- `arena/b7904c38-agrisence`: `3649cc69e16ecd49d80ca08a0bf806738a1f888f` (untouched).
- `parallel/p1-runtime-recovery`: `ad830a796473485dc0ca9c15db4dd8ba842e5fb4` (untouched).
- Preserved P5 shared obligations: `A6_INT_01`, `B23`, `A5_R1_Q02`, `OWNER_ACCOUNTING_COST_RESIDUAL`, `P1_TO_P8=8_OF_8_BOUNDED`, `P5_ACTUAL_IMPORT=PENDING`, `R25_GLOBAL_INVENTORY=OPEN`, `C4_2_NIGHT_POLICY=OPEN`, `RT02`, `A2`, `A4`, `A7`.
