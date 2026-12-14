# F01 V3 exact wire reference — 0.1.0-dev.1

Development reference; STRUCTURAL != AUTHORIZED != DURABLE != PHYSICAL.
CONTRACT_MANIFEST.json pins every validator/schema. schemas/f01/v3 is exact copy.
The executable validator extracts below define ALL fields/types/ranges and conditional
variants without a competing hand-maintained schema. Full exact examples are in vectors.

## Envelope
Exactly {session_id, content, sha256}; no extras. session_id is outside the content
hash; different allowed sessions can have identical content digest. Preserve original
raw UTF8 bytes independently (raw SHA256 != canonical content SHA256). Never emit a
content-only alternate. F01 sha256 = lowercase SHA256(RFC8785.dumps(content)).
The digest is not a signature or identity credential. JCS sorts by UTF16 code units,
normalizes numbers, and does NOT normalize Unicode. Escape spelling, whitespace and
key order may change raw evidence without changing canonical content. Recompute through
approved RFC8785, never naive sorted json.dumps.

Content exactly: protocol_version,mode,environment,node_id,boot_id,direction,stream,
sequence,event_id,kind,binding_revision,sent_at,body. V3 explicit f01-msg/3.0.
mode simulation|physical is structural only, not physical authorization; environment
is token and must match configured trusted Deployment. Identifiers ASCII token max128.
sequence/binding_revision nonnegative integer <=2^53-1; bool is not integer.
No issuer/recipient/profile field is permitted unless already part of the pinned schema;
node target+direction is not authenticated issuer identity. Profile is server-side.

## Raw boundary
Strict UTF8, <=65536bytes; duplicate keys at every nesting level refused before JCS.
Reject lone Unicode surrogates, NaN/Infinity, overflow/nonzero-underflow to binary64,
integer lexical or rounded values outside interoperable safe range. No generic JSON
parse/reserialize may erase duplicate evidence before validate_message.
Timestamp explicit offset required with1–6 fractional digits optional; Z/+00:00 and
known nonzero offsets accepted if valid/UTC-representable; -00:00 unknown offset refused.
Clock/freshness/session/replay not decided by F01.

## Kind routing and applicability
telemetry,heartbeat: up to backend ingress; main telemetry and either-node heartbeat.
command: down to main; internal pump_run/pump_stop/window_state map to wire run/stop/set_state.
ack,result: up from main to F03 receipt correlation, SC03 outcome qualification pending.
capture_request/image_receipt: down to camera; capture_status/image_upload: up from camera.
All four camera kinds remain G03 structural metadata, NOT durable JPEG admission/storage.
operation_evidence: up main pump operation delivery claims, SC04 consuming integration OPEN.
For every kind stream must equal kind. No kind's structural success proves consumer admission.

## Exact body/type rules (verbatim immutable BASE function definitions)
These extracts define accepted fields, types, conditional evidence and all bounds.
_object means required+optional fields ONLY; unknown fields rejected. _body_v3
falls through _body_v2 to _body for other kinds. Schema refs and exact blobs are
in CONTRACT_MANIFEST.json. These functions are documentation, not a replacement
validator. See source for imported libraries/dataclasses; conformance imports original.

```python
def _identifier(value: Any, name: str) -> str:
    if not isinstance(value, str) or not _TOKEN.fullmatch(value):
        raise ContractRejected(f"{name}: invalid identifier")
    return value
```

```python
def _text(value: Any, name: str, limit: int) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ContractRejected(f"{name}: nonempty string required (maximum {limit})")
    return value
```

```python
def _integer(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= MAX_SAFE_INTEGER:
        raise ContractRejected(f"{name}: integer out of range")
    return value
```

```python
def _timestamp(value: Any, name: str) -> str:
    if not isinstance(value, str) or not _TIMESTAMP.fullmatch(value):
        raise ContractRejected(f"{name}: timestamp with explicit offset required")
    # RFC 3339 -00:00 means unknown local offset, not an asserted UTC instant.
    if value.endswith("-00:00"):
        raise ContractRejected(f"{name}: unknown timezone offset")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.utcoffset() is None:
            raise ValueError("missing offset")
        # An aware datetime at year 1/9999 can overflow when converted to UTC.
        parsed.astimezone(timezone.utc)
    except (ValueError, OverflowError) as exc:
        raise ContractRejected(f"{name}: invalid or UTC-unrepresentable timestamp") from exc
    return value
```

```python
def _object(value: Any, name: str, required: set[str], optional: set[str] = frozenset()) -> dict:
    if not isinstance(value, dict) or not required <= value.keys() or value.keys() - required - optional:
        raise ContractRejected(f"{name}: missing or unknown fields")
    return value
```

```python
def _body(kind: str, value: Any) -> tuple[Measurement, ...] | Heartbeat | Command | CommandAck | CommandResult | CaptureRequest | CaptureStatus | ImageUpload | ImageReceipt:
    if kind not in ("telemetry", "heartbeat"):
        return _extended_body(kind, value)
    if kind == "heartbeat":
        body = _object(value, "heartbeat body", {"status"}, {"firmware_version"})
        status = _text(body["status"], "status", 64)
        firmware = _text(body["firmware_version"], "firmware_version", 128) if "firmware_version" in body else None
        return Heartbeat(status, firmware)
    body = _object(value, "telemetry body", {"readings"})
    readings = body["readings"]
    if not isinstance(readings, list) or not 1 <= len(readings) <= 64:
        raise ContractRejected("readings: expected 1 to 64 measurements")
    samples = []
    channel_ids = set()
    for raw in readings:
        sample = _object(raw, "measurement", {"channel_id", "value", "unit", "quality", "observed_at", "provenance"})
        channel = _identifier(sample["channel_id"], "channel_id")
        if channel in channel_ids:
            raise ContractRejected("duplicate channel_id")
        channel_ids.add(channel)
        number = sample["value"]
        if isinstance(number, bool) or not isinstance(number, (int, float)) or not math.isfinite(number):
            raise ContractRejected("value: finite numeric measurement required")
        quality = sample["quality"]
        if not isinstance(quality, str) or quality not in ("ok", "good", "fault", "stale", "unknown"):
            raise ContractRejected("unrecognized quality")
        samples.append(Measurement(channel, number, _text(sample["unit"], "unit", 40), quality,
                                   _timestamp(sample["observed_at"], "observed_at"),
                                   _text(sample["provenance"], "provenance", 128)))
    return tuple(samples)
```

```python
def _choice(value: Any, name: str, allowed: tuple[str, ...]) -> str:
    if not isinstance(value, str) or value not in allowed:
        raise ContractRejected(f"{name}: unsupported value")
    return value
```

```python
def _sha256(value: Any, name: str) -> str:
    if not isinstance(value, str) or not _DIGEST.fullmatch(value):
        raise ContractRejected(f"{name}: lowercase SHA-256 required")
    return value
```

```python
def _resource(kind: Any, key: Any, *, require_scope: bool = False) -> Resource:
    resource_type = _choice(kind, "resource_type", ("pump", "window"))
    prefix = "v1:" if resource_type == "pump" else "vent_v1:"
    if not isinstance(key, str) or len(key) > 4096 or not key.startswith(prefix):
        raise ContractRejected("resource_key: mismatched type or invalid key")
    parts = parse_strict_json(key[len(prefix):])
    if not isinstance(parts, list) or len(parts) != (2 if resource_type == "pump" else 3):
        raise ContractRejected("resource_key: invalid resource scope")
    for scope in parts[:2]:
        if scope is None and require_scope:
            raise ContractRejected("resource_key: explicit farm and plot required")
        if scope is not None and (not isinstance(scope, str) or not scope.strip() or scope != scope.strip().lower()):
            raise ContractRejected("resource_key: noncanonical farm or plot")
    if resource_type == "window" and parts[2] not in ("a", "b"):
        raise ContractRejected("resource_key: explicit window a or b required")
    # Existing domain keys use compact ensure_ascii=False JSON, not JCS.
    if key != prefix + json.dumps(parts, ensure_ascii=False, separators=(",", ":")):
        raise ContractRejected("resource_key: noncanonical encoding")
    return Resource(resource_type, key)
```

```python
def _image_fields(body: dict) -> tuple[str, str, int, str]:
    capture = _identifier(body["capture_id"], "capture_id")
    media = _choice(body["media_type"], "media_type", ("image/jpeg",))
    length = _integer(body["byte_length"], "byte_length")
    if length == 0:
        raise ContractRejected("byte_length: image must not be empty")
    digest = _sha256(body["bytes_sha256"], "bytes_sha256")
    return capture, media, length, digest
```

```python
def _extended_body(kind: str, value: Any) -> Command | CommandAck | CommandResult | CaptureRequest | CaptureStatus | ImageUpload | ImageReceipt:
    if kind == "command":
        b = _object(value, "command body", {"command_id", "operation_id", "operation_version", "resource_type", "resource_key", "intent", "expires_at"})
        return Command(_identifier(b["command_id"], "command_id"), _identifier(b["operation_id"], "operation_id"),
                       _integer(b["operation_version"], "operation_version"), _resource(b["resource_type"], b["resource_key"]),
                       _text(b["intent"], "intent", 128), _timestamp(b["expires_at"], "expires_at"))
    if kind == "ack":
        b = _object(value, "ack body", {"command_id", "command_sha256", "status"})
        return CommandAck(_identifier(b["command_id"], "command_id"), _sha256(b["command_sha256"], "command_sha256"),
                          _choice(b["status"], "status", ("received", "rejected")))
    if kind == "result":
        b = _object(value, "result body", {"command_id", "command_sha256", "resource_type", "resource_key", "outcome", "observed_at", "evidence"})
        evidence = _object(b["evidence"], "result evidence", {"source", "quality"})
        return CommandResult(_identifier(b["command_id"], "command_id"), _sha256(b["command_sha256"], "command_sha256"),
                             _resource(b["resource_type"], b["resource_key"]), _choice(b["outcome"], "outcome", ("completed", "failed", "unknown")),
                             _timestamp(b["observed_at"], "observed_at"), ResultEvidence(_text(evidence["source"], "source", 128),
                             _choice(evidence["quality"], "quality", ("ok", "good", "fault", "stale", "unknown"))))
    if kind == "capture_request":
        b = _object(value, "capture_request body", {"capture_id", "expires_at"})
        return CaptureRequest(_identifier(b["capture_id"], "capture_id"), _timestamp(b["expires_at"], "expires_at"))
    if kind == "capture_status":
        b = _object(value, "capture_status body", {"capture_id", "status"})
        return CaptureStatus(_identifier(b["capture_id"], "capture_id"), _choice(b["status"], "status", ("capturing", "captured", "failed", "unknown")))
    if kind == "image_upload":
        b = _object(value, "image_upload body", {"capture_id", "media_type", "byte_length", "bytes_sha256"})
        return ImageUpload(*_image_fields(b))
    if kind == "image_receipt":
        b = _object(value, "image_receipt body", {"capture_id", "receipt_id", "media_type", "byte_length", "bytes_sha256", "status"})
        capture, media, length, digest = _image_fields(b)
        return ImageReceipt(capture, _identifier(b["receipt_id"], "receipt_id"), media, length, digest,
                            _choice(b["status"], "status", ("durable",)))
    raise ContractRejected("unsupported kind")
```

```python
def _finite_measure(value: Any, name: str, *, positive: bool = False) -> int | float:
    if (isinstance(value, bool) or not isinstance(value, (int, float)) or
            not math.isfinite(value) or value < 0 or (positive and value == 0)):
        raise ContractRejected(f"{name}: finite {'positive' if positive else 'nonnegative'} number required")
    return value
```

```python
def _v2_result_evidence(resource_type: str, outcome: str, raw: Any) -> ResultEvidence:
    common = {"source", "quality"}
    if outcome != "completed":
        e = _object(raw, "result evidence", common)
        return ResultEvidence(_text(e["source"], "source", 128),
                              _choice(e["quality"], "quality", ("ok", "good", "fault", "stale", "unknown")))
    if resource_type == "pump":
        e = _object(raw, "pump result evidence", common | {"delivered_ml", "flow_ml_per_min", "evidence_timestamp", "calibration_provenance"},
                    {"synthetic", "execution_duration_s"})
        provenance = _choice(e["calibration_provenance"], "calibration_provenance", ("synthetic_fixture", "unverified"))
        synthetic = e.get("synthetic")
        if "synthetic" in e and not isinstance(synthetic, bool):
            raise ContractRejected("synthetic: boolean required")
        if provenance == "synthetic_fixture" and synthetic is not True:
            raise ContractRejected("synthetic_fixture requires synthetic=true")
        duration = (_finite_measure(e["execution_duration_s"], "execution_duration_s")
                    if "execution_duration_s" in e else None)
        return PumpResultEvidence(_text(e["source"], "source", 128),
                                  _choice(e["quality"], "quality", ("ok", "good", "fault", "stale", "unknown")),
                                  _finite_measure(e["delivered_ml"], "delivered_ml", positive=True),
                                  _finite_measure(e["flow_ml_per_min"], "flow_ml_per_min", positive=True),
                                  _timestamp(e["evidence_timestamp"], "evidence_timestamp"), provenance, synthetic, duration)
    e = _object(raw, "window result evidence", common | {"reported_state", "reported_quality", "evidence_timestamp", "provenance"})
    return WindowResultEvidence(_text(e["source"], "source", 128),
                                _choice(e["quality"], "quality", ("ok", "good", "fault", "stale", "unknown")),
                                _choice(e["reported_state"], "reported_state", ("open", "closed", "unknown")),
                                _choice(e["reported_quality"], "reported_quality", ("ok", "uncertain", "unknown")),
                                _timestamp(e["evidence_timestamp"], "evidence_timestamp"),
                                _choice(e["provenance"], "provenance", ("synthetic_fixture", "user_declaration", "provider_estimate", "station_observation")))
```

```python
def _body_v2(kind: str, value: Any) -> tuple[Measurement, ...] | Heartbeat | Command | CommandAck | CommandResult | CaptureRequest | CaptureStatus | ImageUpload | ImageReceipt:
    if kind == "command":
        b = _object(value, "command body", {"command_id", "operation_id", "operation_version", "resource_type", "resource_key", "intent", "parameters", "expires_at"})
        resource = _resource(b["resource_type"], b["resource_key"], require_scope=True)
        intent = _choice(b["intent"], "intent", ("run", "stop", "set_state"))
        if resource.resource_type == "pump" and intent == "run":
            params = _object(b["parameters"], "pump run parameters", {"authorized_runtime_s"})
            parsed_params = PumpRunParameters(_finite_measure(params["authorized_runtime_s"], "authorized_runtime_s", positive=True))
        elif resource.resource_type == "pump" and intent == "stop":
            _object(b["parameters"], "pump stop parameters", set())
            parsed_params = PumpStopParameters()
        elif resource.resource_type == "window" and intent == "set_state":
            params = _object(b["parameters"], "window parameters", {"desired_state"})
            parsed_params = WindowStateParameters(_choice(params["desired_state"], "desired_state", ("open", "closed")))
        else:
            raise ContractRejected("resource_type/intent mismatch")
        version = _integer(b["operation_version"], "operation_version")
        if version == 0:
            raise ContractRejected("operation_version: positive integer required")
        return CommandV2(_identifier(b["command_id"], "command_id"), _identifier(b["operation_id"], "operation_id"),
                         version, resource, intent, _timestamp(b["expires_at"], "expires_at"), parsed_params)
    if kind == "result":
        b = _object(value, "result body", {"command_id", "command_sha256", "resource_type", "resource_key", "outcome", "observed_at", "evidence"})
        resource = _resource(b["resource_type"], b["resource_key"], require_scope=True)
        outcome = _choice(b["outcome"], "outcome", ("completed", "failed", "unknown"))
        return CommandResult(_identifier(b["command_id"], "command_id"), _sha256(b["command_sha256"], "command_sha256"),
                             resource, outcome, _timestamp(b["observed_at"], "observed_at"),
                             _v2_result_evidence(resource.resource_type, outcome, b["evidence"]))
    result = _body(kind, value)
    if kind == "heartbeat":
        _choice(result.status, "heartbeat status", ("online", "degraded", "offline", "unknown"))
    if kind in ("image_upload", "image_receipt") and result.byte_length > MAX_IMAGE_BYTES_V2:
        raise ContractRejected("byte_length: exceeds v2 image limit")
    return result
```

```python
def _body_v3(kind: str, value: Any):
    if kind == "operation_evidence":
        b = _object(value, "operation evidence body", {"operation_id", "operation_version", "resource_type", "resource_key", "observed_at", "evidence"})
        resource = _resource(b["resource_type"], b["resource_key"], require_scope=True)
        if resource.resource_type != "pump":
            raise ContractRejected("operation evidence: pump resource required")
        version = _integer(b["operation_version"], "operation_version")
        if version == 0:
            raise ContractRejected("operation_version: positive integer required")
        return OperationDeliveryEvidence(_identifier(b["operation_id"], "operation_id"), version, resource,
                                         _timestamp(b["observed_at"], "observed_at"),
                                         _v2_result_evidence("pump", "completed", b["evidence"]))
    if kind == "result":
        b = _object(value, "result body", {"command_id", "command_sha256", "resource_type", "resource_key", "outcome", "observed_at", "evidence", "result_kind"})
        resource = _resource(b["resource_type"], b["resource_key"], require_scope=True)
        result_kind = _choice(b["result_kind"], "result_kind", ("pump_run", "pump_stop", "window_set_state"))
        if (resource.resource_type == "pump") != (result_kind in ("pump_run", "pump_stop")):
            raise ContractRejected("result_kind/resource_type mismatch")
        outcome = _choice(b["outcome"], "outcome", ("completed", "failed", "unknown"))
        if resource.resource_type == "pump" and outcome == "completed":
            e = _object(b["evidence"], "pump state evidence", {"source", "quality", "reported_state", "evidence_timestamp", "provenance"}, {"synthetic"})
            state = _choice(e["reported_state"], "reported_state", ("running", "stopped"))
            if state != ("running" if result_kind == "pump_run" else "stopped"):
                raise ContractRejected("reported_state/result_kind mismatch")
            provenance = _choice(e["provenance"], "provenance", ("synthetic_fixture", "unverified"))
            synthetic = e.get("synthetic")
            if "synthetic" in e and not isinstance(synthetic, bool):
                raise ContractRejected("synthetic: boolean required")
            if provenance == "synthetic_fixture" and synthetic is not True:
                raise ContractRejected("synthetic_fixture requires synthetic=true")
            evidence = PumpStateEvidence(_text(e["source"], "source", 128),
                                         _choice(e["quality"], "quality", ("ok", "good", "fault", "stale", "unknown")),
                                         state, _timestamp(e["evidence_timestamp"], "evidence_timestamp"), provenance, synthetic)
        else:
            evidence = _v2_result_evidence(resource.resource_type, outcome, b["evidence"])
        return CommandResultV3(_identifier(b["command_id"], "command_id"), _sha256(b["command_sha256"], "command_sha256"),
                               resource, outcome, _timestamp(b["observed_at"], "observed_at"), evidence, result_kind)
    return _body_v2(kind, value)
```
