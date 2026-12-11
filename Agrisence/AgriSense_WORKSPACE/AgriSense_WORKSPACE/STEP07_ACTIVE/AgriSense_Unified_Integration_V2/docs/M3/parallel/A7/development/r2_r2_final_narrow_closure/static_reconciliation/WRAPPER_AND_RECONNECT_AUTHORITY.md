# Wrapper authority and publisher-reconnect qualification (assignment §12)

Both corrections here are documentation corrections backed by source inspection, not by a single
example message.

## 1. Wrapper-version authority — derived from the accepted schema and validator

The previous checkpoint inspected one telemetry message's wrapper keys. That established what *that*
message looked like; it did not establish the complete accepted wrapper restriction. The actual
authority is now read from source:

```
schema   contracts/f01/v3/message.schema.json
validator iot/f01_contracts.py
```

| Property | Actual source-derived value |
|---|---|
| Applicable schema version | `f01-msg/3.0` (`SELECTED_PROTOCOL_VERSION`) |
| Wrapper properties (schema) | `["content", "session_id", "sha256"]` |
| Wrapper `required` (schema) | `["content", "session_id", "sha256"]` — all three, always |
| `additionalProperties` (schema) | `false` |
| Validator wrapper rule | `_object(parse_strict_json(raw), "wrapper", {"session_id", "content", "sha256"})` |
| Additional-field handling | `_object` rejects any key outside the required/optional sets with `"<name>: missing or unknown fields"` |
| Permitted wrapper fields | exactly the three; there is no optional wrapper field at all |
| Separate wrapper-version field | **does not exist** |
| Where the version actually lives | `content.protocol_version`, a content field with a `const`, not a wrapper field |

### Disposition of the wrapper/content version contradiction

```
WRAPPER_VERSION_CONTRADICTION_DISPOSITION = NOT_APPLICABLE_BY_SOURCE_STRUCTURE
```

Reasoning, stated as a source fact rather than a preference:

* A "wrapper version versus content version" contradiction requires two version declarations to
  compare. The accepted wrapper has no version field, and `additionalProperties: false` plus the
  validator's `_object` check mean a wrapper version field **cannot be added** without being rejected
  as an unknown field.
* Therefore the contradiction cannot be constructed from accepted source without inventing a field,
  which is prohibited. This is a structural non-applicability, not a policy convenience.
* The *reachable* version authority is content-level and is enforced strictly: the validator requires
  `content.protocol_version` to equal the explicitly selected expected version, and on mismatch
  raises `"unsupported expected protocol_version for message"` (v3 selection) or
  `"unsupported or mismatched protocol_version"`. There is no negotiation path.

Preserved, unchanged, from the accepted policy set:

```
SELECTED_PROTOCOL_VERSION      = f01-msg/3.0
UNAUTHORIZED_PROTOCOL_VERSIONS = REFUSED
SILENT_VERSION_DOWNGRADE       = PROHIBITED
FORWARD_VERSION_AUTHORITY      = NOT_ESTABLISHED
```

Source-derived evidence for the refusal path (not re-executed here, cited from the accepted
validator): the three `legacy_v2_*` / `v2_not_v3` canonical vectors are rejected with
`"unsupported expected protocol_version for message"`, which is exactly the v3-selection refusal.

## 2. Publisher reconnect — correcting the documentation, not the result

The accepted originating-device reconnect experiment stands as a bounded result. What does **not**
stand is any implication that persistent MQTT broker session continuation was measured.

Actual cause: the connection helper used its default clean-start behaviour.

```
helpers.connect_device(...)   clean_start: bool = True     <-- default used by the accepted control
```

With `clean_start=True`, the broker discards any prior session state, so the reconnect necessarily
begins a fresh MQTT session. The published control also did not record MQTT `Session Present` or a
session-expiry interval, so no observation in that evidence can support a claim about session
continuation. Nothing in it should be read as one.

Corrected qualification:

```
ORIGINATING_DEVICE_RECONNECT=PREVIOUSLY_ACCEPTED_BOUNDED
APPLICATION_SESSION_AUTHORITY_AFTER_RECONNECT=PREVIOUSLY_ACCEPTED_BOUNDED
MQTT_BROKER_SESSION_CONTINUATION=NOT_ESTABLISHED
```

What the accepted experiment *does* establish, and what remains true:

* the publisher's TLS and broker-authenticated principal are re-established on reconnect;
* the application accepts the current server-owned context before and after the reconnect;
* a superseded application session stays refused on both sides of the reconnect;
* an authorized synthetic session transition changes what is admitted, and the previous session is
  then refused.

The critical separation, restated: **transport reconnection carries no application authority.** A
fresh MQTT session that is admitted is admitted because of server-owned boot/session/binding state,
not because the transport reconnected.

No additional persistent-session experiment is authorized or performed for this closure. The
accepted experiment is not repeated.
