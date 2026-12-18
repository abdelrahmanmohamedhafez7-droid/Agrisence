# S10-CP01 — device admission must be verifier-attested, not labelled

Central's objection was exact: `AuthenticatedPrincipalContext.assertion_source` is a
string a transport owner sets, and `admit_authenticated_principal()` accepted the
context on `is_network_authenticated()` alone. A label is not a mechanism.

## Correction

Admission now re-enters the accepted F04 boundary: `derive_f02_principal(context,
environment='broker')`. That imposes four conditions the label alone cannot satisfy:

1. an attestation verifier is **installed in this process** (not merely importable);
2. the context carries a verifier-issued attestation id;
3. the attestation is **unredeemed** — single use, so a replay of a valid context is
   refused;
4. the environment is `broker`, never `sim`.

Only then are the G01/F03 checks applied: live authority holds that device id, the
credential equals the one the ownership binding was granted against, the binding
revision is current, and a declared scope must equal the authoritative binding.

## Executed

| control | result |
|---|---|
| hand-built context claiming `broker_authenticated_channel` (no attestation) | **refused** — "verifier-attested" |
| real challenge → `TransportEvidence` → `verify()` → attested context | **admitted**, `domain="device"`, authoritative farm/plot, attestation id recorded |
| replay of the same attested context | **refused** (single-use) |
| attested principal with no ownership binding | **refused** |
| attested principal, rotated credential | **refused** |
| attested principal, declared farm ≠ binding | **refused** |
| simulated transport context | **refused** (`is_network_authenticated() is False`) |
| identifier-only ingestion on all five device/internal routes, with or without the adapter secret | **refused 403** |

## Stated limitation

The attestation is produced by the accepted F04 verifier from `TransportEvidence`
supplied by the harness: the challenge/nonce, enrollment mapping and one-time
redemption are real, but the **live Mosquitto/TLS leg was not executed** — no broker
binary and no Paho client exist in this allocation, and installing one is prohibited.
So the positive proves the *verification and admission* boundary, not that a real
broker connection carried the message. That distinction is not blurred anywhere in
this checkpoint.
