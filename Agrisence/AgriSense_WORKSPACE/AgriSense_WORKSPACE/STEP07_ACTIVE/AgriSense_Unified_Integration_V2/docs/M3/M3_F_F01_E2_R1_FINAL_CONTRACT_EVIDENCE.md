# M3-F F01-E2-R1 — Contract corrections and freeze-readiness evidence

**Disposition:** implemented for independent review, not frozen. Starting HEAD `1bc50712a871a39993a712d3a5373c20108b8e58`; accepted E2-A `ea89f9284bb9ea6f6174ab796aebf42ed17cd9a7`, E1 `bae5475b52f5198fe73478d15881d0e10610cdd3`, and D2 `604ee8ccefcdbfbcd8f9810ecd8fd7cc9e119388` are ancestors. E2-B is accepted as bounded offline delivery. [E1](M3_F_F01_E1_CONTRACT_FINALIZATION_DECISIONS.md), [E2-A](M3_F_F01_E2_A_CONTRACT_IMPLEMENTATION_EVIDENCE.md), [E2-B](M3_F_F01_E2_B_CONTRACT_HANDOFF_EVIDENCE.md), [F01-A](M3_F_F01_A_DEVICE_IDENTITY_DESIGN.md), [F01-B](M3_F_F01_B_COMMUNICATION_CONTRACT_DESIGN.md), and [F01-C](M3_F_F01_C_SECURITY_PERSISTENCE_ADR.md) remain historical evidence. No live protocol, endpoint, auth, persistence, physical actuation or domain-service behavior was introduced.

## Review findings, before and after

| Finding | Before / reproduction | R1 change and evidence |
| --- | --- | --- |
| F01-E2-B-R01 | A v2 completed pump stop claim without positive flow/volume was reproduced as `pump result evidence: missing or unknown fields`; v2 had no run/stop discriminator. The service's `stop` transition enters `awaiting_confirmation`, subject to runtime/source fault; the later `confirm` requires positive delivery/flow and authoritative checks. | Explicitly selected v3 adds separate run/stop state claims and `operation_evidence`; no v1/v2 reinterpretation. See `test_v3_vectors`, `test_vector_correlations`, `test_scenario_unique_and_correlated`, and `test_operation_does_not_need_invented_stop_command`. |
| F01-E2-B-R02 | E2-B tests imported `jsonschema` without a dedicated tracked test-dependency specification; the prior venv install was ephemeral. | `requirements-contract-tests.txt` pins pytest 9.2.0, rfc8785 0.1.4, jsonschema 4.25.1 and openapi-spec-validator 0.7.2. A new isolated venv installed it, `pip check` passed and 601 contract tests passed. Transitive packages are not hash locked; this is not production deployment reproducibility. |
| F01-E2-B-R03 | Reproduced `StateProjection` with `status=confirmed` and `independently_confirmed=null` being accepted by REST v1 schema. | A **new** offline REST mock v2 rejects that contradiction, uses resource-appropriate states and separate pump delivery confirmation, adds telemetry identity/provenance and receipt verification time. Historical REST v1 bytes remain unchanged. Fixtures identify operations and request/response schemas; contradiction tests cover confirmation, receipt, delivery and resource types. |

## Version compatibility and selection

| Interface/version | Structural behavior | Selection and limits |
| --- | --- | --- |
| Legacy `iot/contracts.py` telemetry `1.0` | Existing implementation, unchanged | Separate legacy interface, not F01 envelope. |
| `f01-msg/1.0` | Accepted D1/D2 generic command/result semantics, nullable historical scopes | Default for existing callers; accepted schema/fixtures unchanged; offline compatibility, no physical control. |
| `f01-msg/2.0` | E2-A typed commands, completed pump result with positive delivery and flow, window evidence, camera cap | Explicit selection only; accepted validator behavior and schema/fixture/vector hashes unchanged. The stop-result limitation remains in v2; never relabel to v3. |
| `f01-msg/3.0` | V2 telemetry/heartbeat, typed commands, ACK, windows, camera and common bounds; new result discriminator and operation evidence below | Explicit `expected_protocol_version='f01-msg/3.0'`; separate schema/fixtures/vector set. No negotiation or automatic upgrade/downgrade. |

All versions use raw bounded strict JSON, JCS `content` SHA-256 (outer `session_id` excluded) and trusted expected deployment comparison. Cross-version correlation rejects. Exact selected version must ultimately be authenticated, not trusted from payload alone. The diagnostic `unsupported expected protocol_version for message` for selecting v3 against an older payload preserves the existing rejection assertion while rejecting the mismatch; diagnostic text is not a user-facing enumeration API.

## R01 v3 command-result and operation evidence definitions

The source of domain semantics is [`services/pump_simulation.py`](../../services/pump_simulation.py), particularly `ALLOWED_TRANSITIONS`, stop/runtime handling and `_validate_confirm_evidence`: simulation `start` records a running event, `stop` records a stop and normally advances to awaiting confirmation (fault/timeout may fail), and operation confirmation is a later transition. V3 run `completed` means the **reported start/running effect**, not finished irrigation. Stop `completed` is a **reported stopped effect**, not verified physical stop. There is no contradiction with domain behavior: a wire state claim is not a service transition, and no bridge is implemented.

All result bodies contain exactly `command_id`, `command_sha256`, `resource_type`, canonical scoped `resource_key`, `outcome`, `observed_at`, `result_kind`, `evidence`. Closed `result_kind` is `pump_run`, `pump_stop`, or `window_set_state`; resource type must agree. For completed pump results, evidence is exactly `source` (nonempty ≤128), `quality` (`ok|good|fault|stale|unknown`), `reported_state`, `evidence_timestamp`, `provenance` (`synthetic_fixture|unverified`), and optional boolean `synthetic`. A synthetic fixture requires `synthetic=true`. `pump_run` requires `reported_state=running`; `pump_stop` requires `stopped`; neither accepts delivered volume or flow. All outcomes other than `completed` have exactly `{source,quality}` and cannot carry fabricated state or measurements. Completed window result retains v2 `reported_state`, `reported_quality`, timestamp and provenance semantics, independent A/B scopes; failed/unknown window evidence remains generic. An ACK remains only a receipt/rejection claim.

`correlate_command_claims` compares validated message version, deployment, node, boot, binding revision, command ID and exact content digest, result resource, and v3 discriminator versus the correlated command's exact intent (`run`, `stop`, `set_state`). Different outer sessions may correlate with stable content digest; no session authenticity, replay state, trusted freshness, actual effect or authorization follows. A valid result with a mismatched intent is explicitly rejected even when ID/digest/resource were rewritten to match the other command. A syntactically completed claim can contain `quality=unknown|fault`; it is still only a claim, never confirmation.

**Separate v3 message:** `kind=operation_evidence`, `stream=operation_evidence`, `direction=up`, shared envelope with deployment/node/boot/binding/session/sequence/event/time and digest. Closed body exactly `{operation_id, operation_version, resource_type, resource_key, observed_at, evidence}`: identifier, positive safe-integer version, `resource_type=pump`, non-null canonical farm/plot pump key, representable explicit-offset observed time. The closed evidence is `{source, quality, delivered_ml, flow_ml_per_min, evidence_timestamp, calibration_provenance}` plus optional `synthetic` and `execution_duration_s`: positive finite delivered volume and flow, nonnegative finite duration, existing protocol quality vocabulary, `synthetic_fixture|unverified` calibration provenance, and `synthetic=true` for synthetic fixture. The schema and validator **do not** require `quality=ok` structurally; the existing authoritative simulation service independently requires `ok`, and physical evidence requires separate review. A valid candidate is not proof of water delivery.

`correlate_operation_evidence_with_run` can compare a v3 run command's protocol/deployment/node/boot/binding, operation ID and pump resource to a candidate; it does not compare issuance operation version to later candidate version (those are different lifecycle snapshots), check a stop, or establish authority. The candidate has no invented stop-command ID. Before future authoritative acceptance, trusted state must independently resolve current operation ID/version, tenant/scope/grant and actual command history, verify run identity/digest and authorized lifecycle, recorded start **and stop**, explicit `quality=ok`, timestamp ordering/clock, permitted calibration provenance, immutable authorized dose, flow/rate/runtime/policy constraints and independently appropriate evidence. Local safety stops may exist without a server stop command: use authoritative recorded local-stop evidence and reconcile it under a separately approved design, never fabricate a command; missing/uncertain stop history must remain unconfirmed/unknown or fail per the service, not auto-confirm. Neither this helper nor a structural `operation_evidence` advances a domain state. Physical actuator feedback, local interlocks and calibrated measurement must be independently established.

## Schema / validator / vector / mock traceability

| Topic | Validator/schema | Fixtures and verification |
| --- | --- | --- |
| Envelope, versions, JCS, parser and scope | `validate_message`, `_resource`, `_matching_target`; `contracts/f01/v3/message.schema.json` Draft 2020-12 `$defs` | `tests/fixtures/f01_e2r1/positive.json`; `contracts/f01/vectors/v2/vectors.json`; `test_v3_vectors`, correlation/target/version/scope tests; existing D1/D2/E2-A/E2-B assertions retained. |
| Pump run/stop and window | `_body_v3`, `PumpStateEvidence`, `CommandResultV3`, `correlate_command_claims`; v3 result `oneOf` | Completed running/stopped, wrong states, failed/unknown without measurements, opposite-intent valid envelopes, both windows, all five correlation vector pairs. |
| Delivery candidate | `OperationDeliveryEvidence`, `_v2_result_evidence` reused, `_body_v3`; v3 `operation_evidence` | Positive candidate, invalid volume/flow/quality/provenance/synthetic/timestamp, version/scope/identity tests, no invented stop. |
| Inherited boundaries | `_body_v2` reused for non-result v3; existing parser, UTC/JCS and camera cap | 0/1/15,728,640/15,728,641 upload and receipt vectors; UTC extremes, every fixture kind overflow, safe integer, Unicode/exponent/negative zero, telemetry duplicate, resource A/B, heartbeat and command errors; v1/v2 suites unchanged. |
| REST | `contracts/f01/rest/v2/openapi.json` and fixtures; mock only | Each fixture points to real mock path/method/request or response and exact `$ref`; positive and contradictory-state negatives in R1 tests. v1 REST artifacts preserved. |

Schemas are structural parsed-value projections, **not** full validators. They cannot enforce raw document ≤65,536 bytes, duplicate keys, UTF-8/scalars, integer token versus float, binary64 under/overflow/safe integer rounding, canonical embedded scope, unique channel IDs, UTC conversion, content SHA/JCS, trusted expected deployment, authenticated version selection or cross-message correlation. Schema regex and whitespace behavior may vary. The inherited E2-B known-difference tests remain in force; no schema-valid claim implies complete validator acceptance or authority. The result schema identifies a v3 discriminator, but only the Python correlation helper checks it against a referenced command.

## Artifact and fixture SHA-256 manifest

Paths are relative to the active backend root. Historical v1/v2 schemas, vectors, REST v1 and D1/D2/E2-A fixtures were verified unchanged from the starting commit.

| File | SHA-256 |
| --- | --- |
| `iot/f01_contracts.py` | `2798037d7aad2626723f629da272a2e69f1ff33de180b95a8661a8f9b0a58452` |
| `requirements-contract-tests.txt` | `cf622f25b2dea68e0fb3f87714b90acd9e977da7ea3c7aefb2fdbd2f3137dd4e` |
| `contracts/f01/v1/message.schema.json` | `1883f433b5b75c661b3055b7e9da48c607016983b4b1cea9cad6e6f39c816459` |
| `contracts/f01/v2/message.schema.json` | `646509361d236a0af0c7c3cbc8c9bd9fc1e99f1588e483b65e91542db0173d38` |
| `contracts/f01/v3/message.schema.json` | `5d3e43e992079c5cd21411bbde31c409578a9abb8a2e184677330332a9ba4648` |
| `contracts/f01/vectors/v1/vectors.json` | `87e2ec13e77540db923811fa4f317386ba095dcab40825dea9a0d07ad5c60c2f` |
| `contracts/f01/vectors/v2/vectors.json` | `2574c4c2128c9a9427952db2538d91d8b5d438e3acfd7f95547439284e215848` |
| `contracts/f01/vectors/v1/verify-node.cjs`, `contracts/f01/vectors/v2/verify-node.cjs` | each `c9eebde25f1934b243ede531087a5651715a7357cf4b0451af9ec6caf09f793d` |
| `contracts/f01/rest/v1/openapi.json` | `370684d957ff734c0ce472a30cd8e715ae14551fa9892541e18fc2fffeee8b12` |
| `contracts/f01/rest/v1/fixtures.json` | `3a3fb1882a188352fe7c1cab2bf480e714dddef37b98a1f952025d3f0ddb3f6c` |
| `contracts/f01/rest/v2/openapi.json` | `9a4d1f3fd1472a1667180135cb31e558939a0210237ae3fecbf1e872e4cfbcf2` |
| `contracts/f01/rest/v2/fixtures.json` | `655705bd7d88f2253df80ee7e2650935e8a7c74bc6a312e9d39ad38e11ebe48d` |
| `tests/fixtures/f01_d1/heartbeat.json` | `f3d0a7b157d99e8d25dcaba6f4c116fdea021453d8957ca2d01e859fc88440ec` |
| `tests/fixtures/f01_d1/telemetry.json` | `9fe2c6b3770c3b618d9d8241d2eee2e42eceb689381fd9b074db88da19e0b9c5` |
| `tests/fixtures/f01_d2/negative.json` | `6730da014be71e858827876927ae656ca4b747b095c19a690a15a556588d4b45` |
| `tests/fixtures/f01_d2/positive.json` | `0ce3aa0fa9e9f70631b64065acca4d7c30bf29a1bcbfe291531c2eafacf47681` |
| `tests/fixtures/f01_e2a/positive.json` | `aa28b4835e3dd3034391ba851fc69d33c132b2901281189649d2cc3eee6d14e3` |
| `tests/fixtures/f01_e2r1/positive.json` | `116edfbb4aa10d2082e6faf486c20b68cd4aea55565a1cf6a0b9b1e82d12ce48` |
| `tests/test_f01_e2r1_contracts.py` | `fe8e01a9ab41374d0c41e5ab5ea8bf1ee0dc63433f33f824f5516d816a824b5f` |

## REST mock v2 semantics

The mock remains a proposed offline OpenAPI 3.1 projection, no live API, credentials, authorization implementation or unrestricted device envelope control. `PumpState` uses requested/authorized `run|stop`, reported `running|stopped|unknown`, independently confirmed `running|stopped`; `WindowState` uses requested/authorized `open|closed`, reported `open|closed|unknown`, independently confirmed `open|closed`. Status `confirmed` requires an independent confirmation field; similarly requested/authorized/reported statuses require their corresponding value. Pump `delivery_status=confirmed` separately requires positive `delivered_ml_confirmed`, while other delivery statuses require null. A stopped actuator confirmation is not delivered-volume confirmation. Telemetry includes channel ID, source, provenance, observed/received timestamps and quality. Receipt `durable_claimed` is distinct from `durability_verified`; verified requires a receipt ID and `durability_verified_at`, plus captured/received status. Inference remains a distinct status. These fields are mock projections and provide no proof of independent verification or storage; the real authorization and persistence pipeline is not implemented. 404 uses a non-enumerating error for absent/unauthorized resources; 401 is separate for missing auth. Existing simulation/disease routes are not these proposed routes.

## Interoperability and target-team handoff

Historical vector artifact v1 has 54 vectors: Node `v22.22.3` with upstream cyberphone JCS `32a48195b9b20fe67b1795e39e4509f14d860b45` compared 47 canonical bytes/digests, 7 malformed raw cases not tested by JSON.parse. New vector artifact v2 has 54 vectors plus 5 correlation cases: 51 canonical byte/digest matches, 3 malformed not tested by JSON.parse. Upstream `verify-canonicalization.js` reports `All tests succeeded!`. Expected canonical bytes were produced using the independent Node reference, not only the Python implementation; Node `crypto` and Python `hashlib` independently compare SHA-256, Python `rfc8785` compares bytes. SHA covers content only; valid session changes do not change digest. Unicode/UTF-16 ordering is included in historical vectors. For malformed raw input no canonical bytes are asserted.

| Target | Actual status |
| --- | --- |
| CPython 3.12.12 | Offline structural/schema/mock tests **verified**, not production/runtime deployment. |
| Node v22.22.3 desktop | Reference JCS bytes and SHA-256 verified for representable vectors only; `JSON.parse` loses duplicate keys, rounds unsafe integers, permits lone surrogates and mishandles binary64 overflow/underflow for F01 purposes. It is not a strict F01 parser or evidence for other languages. |
| Desktop C/C++ | **NOT_VERIFIED**. GCC/g++ 12.2.0 present, but no verified available C++ JCS/strict parser; cmake and system OpenSSL headers absent. No large toolchain installed merely to pass. |
| ESP32 | **NOT_VERIFIED**. `xtensa-esp32-elf-g++`, `idf.py`, `arduino-cli`, `platformio` absent; no device tested. Desktop C++ would not prove target behavior. |
| Dart/Flutter | **NOT_VERIFIED**. `dart` and `flutter` absent; no compatibility claim from fixtures. |

Teams should obtain reviewed language-specific RFC 8785/SHA implementations, test **both** vector directories as exact UTF-8/hex bytes, check every expected reject and category before parsing can erase ambiguity, and run correlation cases across versions, resources and sessions. Record actual target/compiler/runtime/library versions, bytes/digests, parser differences, integer/Unicode handling, bounds, negative cases and exact outputs; run firmware tests on target toolchains separately from desktop. Fail closed on unsupported version, JCS, secure clock or ambiguous input. Reference comparison reproduction from backend root (the reference clone is a distinct external repository, not an AgriSense branch):

```bash
git clone https://github.com/cyberphone/json-canonicalization.git /path/to/jcs-reference
git -C /path/to/jcs-reference checkout 32a48195b9b20fe67b1795e39e4509f14d860b45
node /path/to/jcs-reference/node-es6/verify-canonicalization.js
node contracts/f01/vectors/v1/verify-node.cjs /path/to/jcs-reference/node-es6/canonicalize.js
node contracts/f01/vectors/v2/verify-node.cjs /path/to/jcs-reference/node-es6/canonicalize.js
```

## Reproduction, dependencies and exact verification

Test-only base: Linux x86_64 isolated CPython 3.12.12 (GCC 12.2.0), OpenSSL 3.0.17, SQLite 3.50.4, zlib 1.3.1. The initial R01/R03 probes used the existing isolated venv and returned the rejection and `True` described above; no service was altered. For a clean contract-only environment, from backend root:

```bash
export LD_LIBRARY_PATH=/home/user/.cache/agrisence-f01/runtime/local/lib
/home/user/.cache/agrisence-f01/runtime/python312/bin/python3.12 -m venv /home/user/.cache/agrisence-f01/r1-contract-venv
/home/user/.cache/agrisence-f01/r1-contract-venv/bin/python -m pip install -r requirements-contract-tests.txt
/home/user/.cache/agrisence-f01/r1-contract-venv/bin/python -m pip check
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.
/home/user/.cache/agrisence-f01/r1-contract-venv/bin/python -m pytest tests/test_f01_d1_contracts.py tests/test_f01_d2_contracts.py tests/test_f01_e2a_contracts.py tests/test_f01_e2b_artifacts.py tests/test_f01_e2r1_contracts.py -q -p no:cacheprovider
/home/user/.cache/agrisence-f01/r1-contract-venv/bin/python -m openapi_spec_validator contracts/f01/rest/v2/openapi.json
```

Each exited 0: install resolved, `pip check` printed `No broken requirements found.`, **601 passed** (0 warnings), and OpenAPI printed `contracts/f01/rest/v2/openapi.json: OK`. This deliberately minimal venv does not include FastAPI/application dependencies needed by `test_patch_iot_base.py`. Resolution included attrs 26.1.0, jsonschema-specifications 2025.9.1, referencing 0.36.2, rpds-py 2026.9.1, jsonschema-path 0.3.4, openapi-schema-validator 0.6.3, PyYAML 6.0.4, requests 2.34.2 and their transitive dependencies. Pins are direct test dependencies, not an offline locked wheelhouse; installation availability and hashes are not deployment guarantees.

The full requested focused suite was run in the existing separate focused venv with the same exports and `PY=/home/user/.cache/agrisence-f01/runtime/venv/bin/python`:

```bash
$PY -m pytest tests/test_f01_d1_contracts.py tests/test_f01_d2_contracts.py tests/test_f01_e2a_contracts.py tests/test_f01_e2b_artifacts.py tests/test_patch_iot_base.py tests/test_f01_e2r1_contracts.py -q -p no:cacheprovider
$PY -m openapi_spec_validator contracts/f01/rest/v1/openapi.json contracts/f01/rest/v2/openapi.json
$PY -m pip check
```

Results: **612 passed, one warning, exit 0**; both OpenAPI specs OK, exit 0; pip check clean, exit 0. The warning is the existing Starlette `httpx` TestClient deprecation. Individual suite commands were `$PY -m pytest tests/<name> -q -p no:cacheprovider`: D1 71, D2 80, E2-A 231, E2-B 83, IoT base 11 (one warning), R1 134 at the first individual run; after adding one vector and one correlation, a final individual R1 run returned **136 passed, exit 0**, matching the combined run. All individual exits 0. Earlier combined run before the last vector addition was 610 passed; no test failures, new skips or xfails. No unnecessary full repository/ML regression was run.

Actual Node commands were `node /home/user/.cache/agrisence-f01/jcs-reference/node-es6/verify-canonicalization.js`, `node contracts/f01/vectors/v1/verify-node.cjs /home/user/.cache/agrisence-f01/jcs-reference/node-es6/canonicalize.js` and the same with `vectors/v2`; all exit 0 with the outputs above. The reference repository is pinned to the specified commit. No claim is made that its JSON parser enforces F01 raw-wire constraints.

## Remaining freeze blockers and recommended next checkpoint

1. Independent review of v3 discriminator, scope/identity correlations, provisional operation-level evidence, schema gaps, mock v2 and all regression evidence; owner must explicitly accept semantics and migration/version selection. No contract freeze is authorized.
2. Actual strict parser/JCS/SHA checks on reviewed C/C++, ESP32 and Dart/Flutter implementations remain NOT_VERIFIED; report actual target results, no silent fallback.
3. Authenticated version selection, trusted principal and server-owned scope/binding, publisher identity propagation, boot/session reconciliation, durable dedup/replay and expiry enforcement require separately authorized implementations. Mosquitto remains gated; SQLite unchanged; PostgreSQL future owner decision.
4. Future domain bridge must revalidate operation history, current version, authorization, policy, time, calibrated evidence and local-stop reconciliation; no delivery or actuator state can be inferred from schema validity, ACK or device claim.
5. Actual image bytes/decode and private durable storage/receipt, inference separation, production credentials, secure time, local safety/interlocks, independent feedback, physical commissioning and simulation/physical isolation require separate approval and tests. No actuation authorized.
6. Deployment reproducibility and `M3-B-RUNTIME-EXCEPTION-001` remain open; historical complete regression is not rerun or reclassified here.

**Recommended next checkpoint:** independent R1 review, followed by explicit owner disposition on contract semantics, target-toolchain verification and remaining security/physical gates. Stop before F02, freeze or merge.
