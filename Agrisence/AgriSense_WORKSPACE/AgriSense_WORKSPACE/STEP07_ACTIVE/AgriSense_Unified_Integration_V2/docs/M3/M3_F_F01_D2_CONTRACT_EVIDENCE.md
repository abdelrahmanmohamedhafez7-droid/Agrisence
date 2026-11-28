# M3-F F01-D2 — Command, result and camera contract evidence

**Scope:** pure structural proposal for independent review; not contract freeze. Starting HEAD `95e07d3207db38a6ef2d558547f56d442864ccbd`. Extends the existing [F01-D1](M3_F_F01_D1_CONTRACT_EVIDENCE.md) raw-JSON, strict-parser, RFC 8785 digest and deployment-envelope validator; [F01-B](M3_F_F01_B_COMMUNICATION_CONTRACT_DESIGN.md) and [F01-C](M3_F_F01_C_SECURITY_PERSISTENCE_ADR.md) remain bounded proposals. No dependency, broker, database, transport, authentication, image storage or physical actuation change.

## Structural choices and limits

The common wrapper remains `{session_id, content, sha256}`. `content.boot_id` and `content.node_id` are explicitly the **target node and boot** for downlink; for uplink they are asserted source node/boot. The same `binding_revision`, deployment, event, sequence, version and digest rules apply. Each supported `stream` equals its `kind`; direction is `down` for `command`, `capture_request`, `image_receipt`, and `up` for `ack`, `result`, `capture_status`, `image_upload`. These are protocol stream labels, not an implemented MQTT topic or HTTPS endpoint. The wrapper's session ID is outside the content digest as in D1/B; neither digest nor any claim authenticates a principal or active session.

| Kind | Strict body fields and meaning |
| --- | --- |
| `command` | `command_id`, `operation_id`, nonnegative safe-integer `operation_version`, `resource_type`, `resource_key`, `intent`, `expires_at`. Intent is bounded text, not authority or an executable action. |
| `ack` | `command_id`, `command_sha256`, `status` (`received`/`rejected`): receipt claim, not execution. |
| `result` | `command_id`, `command_sha256`, `resource_type`, `resource_key`, `outcome` (`completed`/`failed`/`unknown`), `observed_at`, evidence `{source, quality}`. Even `completed` is a device claim; independent evidence and domain authority must establish any confirmation. |
| `capture_request` / `capture_status` | `capture_id` plus expiry / status (`capturing`, `captured`, `failed`, `unknown`). Capture status is not image upload or inference. |
| `image_upload` | `capture_id`, `media_type` (`image/jpeg`), positive safe-integer `byte_length`, lowercase `bytes_sha256`. These are claims about bytes, not byte validation. |
| `image_receipt` | Same image metadata plus `receipt_id` and `status: durable`; the label is a claim, not proof that bytes or a receipt were stored. |

All IDs use D1's constrained token grammar; missing/extra fields, invalid hash spelling, wrong type/kind/direction/stream, unsupported versions and deployment mismatch reject. The command's original digest means the SHA-256 of the full JCS-canonical command **content**, not the session wrapper. The optional pure correlation functions compare validated claim fields for same deployment, node, boot and binding revision, command ID/content digest/resource, or capture/image metadata as appropriate. They do not check authentication, active sessions, freshness, replay, authorization, device state, actual image bytes or durable storage. A different session ID can be structurally compared after a same-boot reconnect, but only a future authenticated session/reconciliation authority can permit it.

For command/result resources the parser accepts canonical existing pump `v1:[farm,plot]` or explicit-window `vent_v1:[farm,plot,"a"|"b"]` identities, rejects mismatched type/key, noncanonical scope or encoding, and never maps the two-element legacy vent lane to A or B. Null scopes remain structurally representable where the existing domain permits them; only a server-side authority can decide whether any scope is assigned or authorized. Mode/environment qualifies every reference. A/B are independent; structural comparison is not resource ownership, physical position or water accounting.

All accepted time strings are checked for safe UTC conversion, including year-one/year-9999 overflow; original strings are retained so content digest semantics remain unchanged. This intentionally tightens D1's earlier acceptance of timestamps that cannot be normalized to UTC, as required by D2. No wall clock or expiry/freshness check is performed. Other D1 behavior and telemetry v1 are unchanged. Limits such as identifier grammar, timestamp precision, status/outcome vocabulary, command intent, resource representation, JPEG-only media, image size limits, receipt fields and version negotiation are proposals for owner/reviewer approval before freeze. Capture/device associations, secure time and physical feedback remain unverified.

## Validation and runtime

Existing isolated Python 3.12.12, pytest 9.2.0 and previously verified `rfc8785==0.1.4` were reused; no package install or dependency edit. PyPI wheel SHA-256 remains `520d690b448ecf0703691c76e1a34a24ddcd4fc5bc41d589cb7c58ec651bcd48`; D1 evidence records provenance and license. Synthetic fixtures include three distinct pump/window A/B commands, correlated ACK/result, and capture/status/upload/receipt; image bytes are not supplied or claimed to be a real JPEG. Negative fixtures have recomputed valid envelope digests to demonstrate structural, version and cross-mode rejection independently of digest mismatch.

Before correction, `/home/user/.cache/agrisence-f01/runtime/venv/bin/python -m pytest tests/test_f01_d2_contracts.py -q -p no:cacheprovider` with the environment below returned **2 failed, exit 1**: both boundary timestamps were structurally accepted but overflowed on UTC conversion. The shared `_timestamp` now validates UTC representability and both regressions remain in the final suite; D1 sent and observed timestamps and D2 expiry/result timestamps use the same check.

From backend root, `export LD_LIBRARY_PATH=/home/user/.cache/agrisence-f01/runtime/local/lib PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.`:

| Exact command | Result |
| --- | --- |
| `/home/user/.cache/agrisence-f01/runtime/venv/bin/python -m pytest tests/test_f01_d2_contracts.py -q -p no:cacheprovider` | 80 passed, exit 0. |
| `/home/user/.cache/agrisence-f01/runtime/venv/bin/python -m pytest tests/test_f01_d1_contracts.py -q -p no:cacheprovider` | 71 passed, exit 0. |
| `/home/user/.cache/agrisence-f01/runtime/venv/bin/python -m pytest tests/test_patch_iot_base.py -q -p no:cacheprovider` | 11 passed, 1 warning, exit 0. Starlette warns `httpx` with `testclient` is deprecated in this runtime. |

No full regression, physical-device test, ML reconstruction, dispatcher or persistence test was run. The original dirty workspace, frozen plan, inventories, domain behavior and scientific artifacts remain protected. Authenticated broker identity propagation, session/replay history, command expiry and reconciliation, independent result evidence, image receipt durability, local safety, firmware and commissioning remain open. `M3-B-RUNTIME-EXCEPTION-001` and deployment reproducibility remain open.
