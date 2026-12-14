# MQTT/TLS transport profile — immutable BASE host reference

This is the Mosquitto/Paho feasibility profile, not an approved deployed endpoint or
ESP32 library qualification. Actual host adapter is deliberately loopback-only.
Topic examples and principal/consumer boundaries: TOPIC_IDENTITY_AND_MESSAGE_MATRIX.json.

BASE BrokerConfig uses literal
MQTT_VERSION_5="mqtt5" or MQTT_VERSION_3_1_1="mqtt311" for MQTT5 or3.1.1. MQTT5 supports Message Expiry and
Session Expiry;3.1.1 has neither, so must not be represented as equivalent. Development
default session_expiry_s=300, clean_start=false; these are source defaults not approved
production timing. Broker session-present, not requested Clean Start alone, proves resume.
3.1.1 clean_session is a different API; do not pass MQTT5 properties to it.

Subscription/publish defaults use QoS1; duplicate delivery is possible. Retain=false for
commands and fresh evidence; retained/unattributable messages are refused on trusted
admission. Granted subscription QoS is not proof ACLs permit traffic. SC01 live command
wire/broker-observed validation remains blocked even if PUBLISH returns success.

Only remaining legitimate command lifetime may be sent as MQTT5 Message Expiry, bounded
by authorized command expires_at and actual trusted send time; transport does not renew
an expired command. Device checks application expiry independently. No constant retry
or duration here grants domain authority. Unknown transmission/possibly_sent is not a
clean refusal and is not retry eligible merely because no ACK was seen.

TLS minimum1.2, preferred1.3; pinned CA verification, hostname verification required,
mutual TLS unique per-device certificate/key, separate gateway identity, anonymous/plaintext
fallback disallowed. No shared device certificate. No production subject mapping, hostname,
port or key is provided. Broker authenticated publisher → server-owned EnrollmentMapping
credential revision → message-bound single-use verification → Gateway boundary; client_id,
payload identity and caller user properties never replace that chain.

Broker-only trusted forwarding f04/trusted/ wraps exact application bytes (base64) and
source topic with broker-origin authenticated publisher. Device writes to forwarding
prefix are denied by ACL. Do NOT have firmware construct/publish that wrapper. Gateway
requires trusted configuration and cannot silently fall back to subscriber TLS identity;
application digest is over F01 content, not the forwarding envelope. Required ACLs/plugin
and enrollment deployment are external owner responsibilities, not implemented here.

MQTT_PUBACK = broker accepted PUBLISH (not necessarily delivered).
DEVICE_ACK = structurally correlated received/rejected claim.
DEVICE_RESULT = reported outcome/state claim.
DURABLE_BACKEND_RECEIPT = receipt owner admitted/persisted correlation.
DOMAIN_RECONCILIATION = domain owner applied authorized lifecycle transition.
PHYSICAL_CONFIRMATION = independently qualified calibrated physical evidence, NOT any above.

Firmware library must actually support strict TLS CA/hostname verification, unique key
storage, explicit MQTT version, QoS1, nonretained publish, MQTT5 Clean Start/expiry properties
and safe reconnect/backpressure. No such library/toolchain has been compiled/tested here.
Revoke/rotate through server authority; reconnect alone cannot clear revocation.

## Observed adapter qualification, not a repaired guarantee
f04_mqtt_adapter.MqttTransport.dispatch lines678–693 refuses an expiry-bearing frame
on MQTT3.1.1, but on MQTT5 catches property-construction exceptions and falls back
to properties=None. This BASE behavior is NOT proof expiry was placed on wire.
Broker-observed expiry and no-property-fallback handling remain external live
qualification requirements; firmware must not infer a preserved TTL from dispatch
return alone. No shared fix was made. Missing PUBACK yields indeterminate transmission.
F02 managed ingest described here is simulation-scoped; its registries/session
primitives are not a deployed physical enrollment/provisioning service.
