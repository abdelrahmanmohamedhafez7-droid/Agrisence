# D60-R3 Successor Handoff Input Inventory (§14)

- **Decision ID:** `F05_D60_R3_EXACT_RUNTIME_REBIND_01`
- **Authorization:** `EXACT_D60R2_REPLACEMENT_RUNTIME_ONLY`
- **Checkpoint:** `F05_IOT_INTEGRATION_GATE` (`F04_ACCEPTED=TRUE`, `F05_ACCEPTED=FALSE`, `CENTRAL_PROMOTION=DEFERRED`)
- **Branch:** `arena/803721a2-agrisence`

## 1. Qualified Runtime & Transport Inputs

| Artifact / Prefix | Identity / SHA-256 | Notes |
|---|---|---|
| P1 Runtime (`C13`) | `776c08005688841cf93d44dd8f023c27db8e0e01abf171eac6e1743ff35564ec` | `/home/user/p1-runtime-d60r2`, entry `f2b79f4580686f2c9b71614b335bb06bd35d9e1f`, `1,052` manifest hashes + `7` evidence hashes verified (`d60r2-p1-r7f-export/`) |
| P1 Broker & Plugin | `/home/user/p1-broker-d60r2` | `mosquitto 2.0.23` + `f04_broker_auth_plugin.so` + `paho-mqtt 2.1.0` |
| Exact A06 Binding | `tests/f04_a06_binding.py` (`4225d78de9d9923b31e642c5a776fc3d0ac876a0c172b43b139512b931b085f0`) | `10/10` PASSED (`junit-d60r3-a06-rebind.xml`) |
| Production Subjects | `iot/f04_domain_reconciliation.py` (`386de343...`), `services/persistence.py` (`379dfaaf...`) | Unmodified during D60-R3 |

## 2. Preserved Flutter & Embedded Handoff Packages

| Handoff Input Path | SHA-256 | Role / Status |
|---|---|---|
| `docs_disease/FLUTTER_HANDOFF.md` | `f930f8d7cfa704ccb7dcadd54b4390a0e42e61be136bdbbe22c245d50d778346` | Preserved Flutter UI/disease API contract handoff |
| `docs/M3/M3_A_EMBEDDED_CONTROL_ARCHITECTURE.md` | `0025c64a4427826a00f2a9fee86cece6f679337eeb2ca8f754128fdfef22749a` | Embedded architecture baseline |
| `docs/M3/M3_F_F01_E2_B_CONTRACT_HANDOFF_EVIDENCE.md` | `5b57da17ea0d80865d2c28f3a36a65913da5a3c2538e60f8f5e3dab9b6d2bff8` | Embedded F01 E2B contract handoff |
| `docs/M3/central_integration/evidence/cp01-a/CP01-B-HANDOFF.md` | `6c91c16170e188721c8dd2a4ffa8cd67fc00553515bc8ac8d1dcc11ef6b15a8c` | CP01-B central integration handoff |
| `docs/M3/central_integration/evidence/cp01-a/s3-proof-handoff.json` | `007ce8b4c3b41317f7a5ae8dae146fb10b38ae8de90122438374123853c91b38` | S3 proof handoff manifest |
| `tests/fixtures/f01_e2r1/positive.json` | `116edfbb4aa10d2082e6faf486c20b68cd4aea55565a1cf6a0b9b1e82d12ce48` | `17` canonical protocol vector groups verified offline |
| `16_D60_F05_EMBEDDED_PROTOCOL_SUPPLEMENT.md` | `04314a150ce681ea0b96c24a1dc7afa730f7eddc21d3f374e6990a6c71473f80` | Preserved authoritative embedded protocol supplement |
| `24_D60_R3_EMBEDDED_PROTOCOL_CONFORMANCE_RECEIPT.md` | See `git rev-parse HEAD` | Additive D60-R3 conformance receipt |

## 3. D60-R3 Qualification Receipts (All Committed & Verified)

- `18_D60_R2_P1_RUNTIME_RECOVERY.md`
- `19_D60_FINAL_REGRESSION_PROGRESS.json` (`49/49` batches, `9,427` unique nodes)
- `20_D60_R3_EXACT_A06_REBIND.md` + `junit-d60r3-a06-rebind.xml` (`10/10`)
- `21_D60_R3_F05_INTEGRATED_CAMPAIGN.md` + `junit-d60r3-f05-integrated-campaign.xml` (`4/4`, preserving `junit-d60r3-f05-integrated-campaign-initial-failure.xml`)
- `22_D60_R3_COLLECTED_NODE_MANIFEST.json` (`321` files, `9,427` nodes)
- `23_D60_R3_NONPASS_ADJUDICATION_AND_REAL_MODELS.md` + `junit-d60r3-f02-db-isolation-plugin.xml` (`8/8`) + `junit-d60r3-test-persistence-retest.xml` (`6/6`) + `junit-d60r2-m3-real-models.xml` (`34/34`)
- `24_D60_R3_EMBEDDED_PROTOCOL_CONFORMANCE_RECEIPT.md`
- `25_D60_R3_FINAL_F05_QUALIFICATION_CANDIDATE.json` (preserving `17_D60_FINAL_F05_QUALIFICATION_CANDIDATE.json`)

## 4. Open Items & Preserved Governance Gates for Successor

- `F05_ACCEPTED=FALSE` (self-acceptance prohibited; Central review required)
- `CENTRAL_PROMOTION=DEFERRED`
- `TARGET_LANGUAGE_INTEROPERABILITY=PENDING`
- `PHYSICAL_DEVICE_QUALIFICATION=PENDING`
- `BOUNDED_SOFTWARE_SIMULATION_NO_PHYSICAL_HARDWARE`
- Preserved gates: `A6_INT_01`, `B23`, `A5_R1_Q02`, `OWNER_ACCOUNTING_COST_RESIDUAL`, `P1_TO_P8=8_OF_8_BOUNDED`, `P5`, `C4_2_NIGHT_POLICY`, `RT02`, `A2`, `A4`, `A7`.
- Untracked pre-existing `data/agrisense_state.sqlite3` (`2125d894...`, `0` rows across `21` tables) preserved untouched outside Git per §6.
