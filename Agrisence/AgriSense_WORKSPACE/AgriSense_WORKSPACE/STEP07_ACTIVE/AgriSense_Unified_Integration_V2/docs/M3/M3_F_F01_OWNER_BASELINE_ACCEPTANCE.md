# M3-F F01 — Owner acceptance record (append-only)

**Record:** F01-Gate-A owner acceptance, supplied explicitly in the F02-A instruction. This is a new record; the historical [acceptance candidate](M3_F_F01_BASELINE_ACCEPTANCE_CANDIDATE.md) and [Master Engineering Plan V3](AGRISENSE_MASTER_ENGINEERING_PLAN_V3.md) are not modified. Candidate commit **`8ddc0bb0122284fa7e4028e897dcb2fa98207e07`**, candidate file SHA-256 `f2837de3bf4a7210eb3b84439b999b382e2b5fb364a950a39cee9265598b48a0`; reviewed F01 structural source commit **`c62143c31065d1681044a0f199c89961b2fbad4c`**. The independent reviewer verified candidate/ancestry/single-document scope and recommended bounded Gate A acceptance.

## Explicit owner disposition

The owner accepts **Gate A as the offline structural contract baseline for isolated simulation development**, approves `f01-msg/3.0` as the reference protocol for new isolated simulation, preserves F01 v1/v2 and separate legacy telemetry compatibility, accepts REST mock v2 as the **proposed** user-facing projection reference, and approves the candidate's `operation_evidence` stream design **within its bounded design scope**. Topic use, security, authorization and transport are not implemented by that approval. V2's existing stop-result limitation is retained and is not silently repaired or promoted.

The owner approves the candidate's **staged interpretation** of Master Engineering Plan V3: actual target-language interoperability remains mandatory and explicitly tracked in M4-A/M4-B and applicable integration/release gates; the offline baseline does not declare C/C++, ESP32 or Dart/Flutter compatible. The original plan remains byte-identical. This scoped interpretation does not waive any target, security, physical commissioning or release evidence. The owner authorizes **F02-A design only**, not implementation.

## Remaining gates and non-authorizations

- Gate B backend simulation requires independent review and separate owner authorization for F02-B and subsequent checkpoints. No F02 runtime work is authorized by this record.
- Gate C desktop C/C++ strict parsing/JCS/SHA, actual ESP32 toolchain and Dart/Flutter verification are **NOT_VERIFIED**; Python and Node reference results are not substitutes. See [R1 evidence](M3_F_F01_E2_R1_FINAL_CONTRACT_EVIDENCE.md).
- Gate D authenticated identities/credentials, trusted principal propagation, secure version selection/no downgrade, session/boot/replay persistence, command expiry and deduplication, calibrated independent feedback, local safety/interlocks, storage durability, deployment and commissioning remain unimplemented/unverified.
- Mosquitto remains gated on independently verified publisher-principal propagation or a reviewed equivalent. SQLite is the local simulation direction; PostgreSQL remains a future candidate, not an approved production migration. No physical credentials, thresholds, hosting, retention or commissioning decision is implied.
- `M3-B-RUNTIME-EXCEPTION-001` and deployment reproducibility remain open. Full production contract freeze, physical operation, F02-B/F02-C, F02 integration, merge and F02-A implementation remain unauthorized.

This acceptance applies to the bounded evidence and decisions identified above, not an assertion that physical devices, client applications or production services satisfy the contract.
