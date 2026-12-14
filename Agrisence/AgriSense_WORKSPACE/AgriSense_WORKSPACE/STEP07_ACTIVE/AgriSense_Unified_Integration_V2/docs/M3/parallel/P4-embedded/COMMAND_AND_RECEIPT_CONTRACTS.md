# Command/receipt development contract — 0.1.0-dev.1
Source: immutable BASE f03_contracts.INTENTS, f03_wire.INTENT_TO_WIRE and
f01_contracts._body_v2/_body_v3/correlate_*; pinned in CONTRACT_MANIFEST.
Accepted CP01 B/C evidence remains controlling; no backend patch is included.

| Internal F03 intent | F01 wire resource/intent | parameters exactly |
|---|---|---|
| pump_run | pump / run | authorized_runtime_s finite >0 |
| pump_stop | pump / stop | empty object |
| window_state | window / set_state | desired_state open or closed |

Pump key v1:["farm","plot"]; window key vent_v1:["farm","plot","a"] or b.
Explicit scope required for V3 command/result/operation evidence. farm/plot normalized
lowercase, nonblank, trimmed; compact ensure_ascii=False JSON encoding, NOT JCS for
resource key string. No pump_a/b, pulse-count, servo degree or implicit window alias.
No wire timing constant grants actual actuator duration; runtime from domain authority.

Complete command body includes command_id,operation_id,operation_version (>0, not only1),
resource_type,resource_key,intent,parameters,expires_at. Full transmitted bytes contain
session_id/content/sha256; persist exact issued canonical content digest separately from
internal F03 submission digest. ACK references command_id+command_sha256 and status
received|rejected. Result also binds resource, outcome completed|failed|unknown,
result_kind pump_run|pump_stop|window_set_state,observed_at,evidence conditional variant.
Matching target checks deployment,node,boot,binding revision,protocol; session equality
is not part of F01 _matching_target. Receipt/session authorization remains backend-owned.

Completed pump_run/pump_stop result reports running/stopped respectively; it is NOT
water volume. Operation evidence has operation_id,operation_version,resource,observed_at,
evidence containing delivered_ml,flow_ml_per_min,evidence_timestamp,calibration_provenance
and permitted synthetic/execution_duration_s. F01 correlation requires same operation
and run resource; evidence version need NOT equal issuance snapshot. Trusted lifecycle
must decide current version, authorized stop and conservation independently.
Completed window result reports state+reported_quality+provenance, not physical feedback.
Device-reported good/ok is not independently qualified execution, even if bridge maps it.

Duplicate receipts/conflicting receipts are decided by durable inbox/ledger, not parser;
never mutate original raw bytes to make conflict disappear. SENT/PUBACK not device ACK.
Unknown or possibly_sent needs reconciliation, not blind retry/new physical attempt.

## Fail-closed shared dependencies (unchanged Central record)
SC01=OPEN_COMPLETE_OUTBOUND_WRAPPER. Firmware reference uses full V3 wrapper only.
Live outbound acceptance pending General Central fix and broker-observed validation.
SC02=OPEN_OPERATION_VERSION_PROJECTION. Non-v1 structure is exercised; no claim actual
complete issuance path preserves all versions. Never force operation_version=1.
SC03=OPEN_OUTCOME_AND_EVIDENCE_QUALIFICATION. Success/quality claims are not physical
confirmation, calibrated volume or independent final evidence.
SC04=OPEN_OPERATION_EVIDENCE_INTEGRATION. Operation water evidence separate from pump
state result; structural operation_evidence has no accepted connected consuming integration.
No shared fixes, live interoperability approval or firmware freeze here.

## Exact claim-correlation predicates (BASE)
These compare claims only, not authorization or lifecycle.

```python
def _matching_target(left: ValidatedMessage, right: ValidatedMessage) -> None:
    if not isinstance(left, ValidatedMessage) or not isinstance(right, ValidatedMessage):
        raise ContractRejected("validated messages required")
    if left.protocol_version != right.protocol_version:
        raise ContractRejected("correlation protocol version mismatch")
    if (left.deployment, left.node_id, left.boot_id, left.binding_revision) != (
            right.deployment, right.node_id, right.boot_id, right.binding_revision):
        raise ContractRejected("deployment, target boot or binding mismatch")
```

```python
def correlate_command_claims(command: ValidatedMessage, response: ValidatedMessage) -> None:
    """Compare correlation claims only; this proves no authorization or execution."""
    _matching_target(command, response)
    if command.kind != "command" or not isinstance(command.body, Command):
        raise ContractRejected("command required")
    if response.kind not in ("ack", "result") or not isinstance(response.body, (CommandAck, CommandResult)):
        raise ContractRejected("command acknowledgment or result required")
    if (response.body.command_id != command.body.command_id or
            not hmac.compare_digest(response.body.command_sha256, command.content_sha256)):
        raise ContractRejected("command ID or content digest mismatch")
    if isinstance(response.body, CommandResult) and response.body.resource != command.body.resource:
        raise ContractRejected("result resource mismatch")
    if isinstance(response.body, CommandResultV3):
        expected = {("pump", "run"): "pump_run", ("pump", "stop"): "pump_stop",
                    ("window", "set_state"): "window_set_state"}.get((command.body.resource.resource_type, command.body.intent))
        if response.body.result_kind != expected:
            raise ContractRejected("result_kind/command intent mismatch")
```

```python
def correlate_operation_evidence_with_run(command: ValidatedMessage, candidate: ValidatedMessage) -> None:
    """Compare operation and run claims only; never establishes lifecycle or delivery."""
    _matching_target(command, candidate)
    if command.kind != "command" or not isinstance(command.body, CommandV2) or command.body.intent != "run" or command.body.resource.resource_type != "pump":
        raise ContractRejected("pump run command required")
    if candidate.kind != "operation_evidence" or not isinstance(candidate.body, OperationDeliveryEvidence):
        raise ContractRejected("operation evidence required")
    if candidate.body.operation_id != command.body.operation_id or candidate.body.resource != command.body.resource:
        raise ContractRejected("operation identity or resource mismatch")
```

```python
def correlate_capture_claims(request: ValidatedMessage, response: ValidatedMessage) -> None:
    """Compare capture claims; does not verify a capture or authorize an upload."""
    _matching_target(request, response)
    if request.kind != "capture_request" or not isinstance(request.body, CaptureRequest):
        raise ContractRejected("capture request required")
    if response.kind not in ("capture_status", "image_upload") or not isinstance(response.body, (CaptureStatus, ImageUpload)):
        raise ContractRejected("capture status or image upload required")
    if request.body.capture_id != response.body.capture_id:
        raise ContractRejected("capture ID mismatch")
```

```python
def correlate_image_claims(upload: ValidatedMessage, receipt: ValidatedMessage) -> None:
    """Compare metadata claims only; never proves byte content or durability."""
    _matching_target(upload, receipt)
    if upload.kind != "image_upload" or not isinstance(upload.body, ImageUpload):
        raise ContractRejected("image upload required")
    if receipt.kind != "image_receipt" or not isinstance(receipt.body, ImageReceipt):
        raise ContractRejected("image receipt required")
    if (upload.body.capture_id, upload.body.media_type, upload.body.byte_length, upload.body.bytes_sha256) != (
            receipt.body.capture_id, receipt.body.media_type, receipt.body.byte_length, receipt.body.bytes_sha256):
        raise ContractRejected("image receipt metadata mismatch")
```
