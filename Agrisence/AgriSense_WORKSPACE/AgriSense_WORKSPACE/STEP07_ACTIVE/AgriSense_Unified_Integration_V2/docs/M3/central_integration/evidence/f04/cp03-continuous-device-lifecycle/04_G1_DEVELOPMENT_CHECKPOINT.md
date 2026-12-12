# F04 CP03 — G1 Development Checkpoint

```
DEVELOPMENT_CHECKPOINT=G1
PHASE_COMPLETED=false
CENTRAL_ENGINEERING_ACCEPTED=false
FULL_RUNTIME_QUALIFICATION_PENDING=true
G2_G8_REMAINING=true
```

**This is a development preservation checkpoint, not engineering acceptance.**

---

## 1. What this checkpoint contains

The G1 trust-consumer integration, and nothing else. Stages G2–G8 are not implemented:
`iot/f04_runtime.py`, `iot/f04_simulator.py`, `iot/f04_main_node.py`,
`iot/f04_camera_node.py`, `iot/f04_device_safety.py`, `iot/f04_scenarios.py` do not exist.

## 2. Exact delta against the published CP02 entry

Base: `a349807e1f85bc34b624d0bf5b34d6dfa5cd2010` (verified ancestor of this checkpoint).

**11 paths.**

| Path | Change |
|---|---|
| `iot/f04_broker_verifier.py` | attestation message binding, enforced at redemption |
| `iot/f04_gateway.py` | broker environment admitted under a network-transport requirement |
| `iot/f04_mqtt_adapter.py` | `require_trusted_forwarding`; startup guard; digest over application bytes |
| `iot/f04_principal.py` | `derive_f02_principal(delivery=...)` threads the delivery to redemption |
| `tests/test_f04_trust_consumption.py` | **new**, 10 controls |
| `docs/…/cp03-continuous-device-lifecycle/` | 5 evidence files + JUnit |

**Correction to the previously reported delta.** The earlier report listed five modules
including `iot/f04_transport.py`. That file is **unchanged**: an abandoned approach briefly added
a field to the frozen `AuthenticatedPrincipalContext`, and the file was restored to its published
bytes. The delta is four modules plus one test module plus evidence.

## 3. Runtime attribution — corrected

The previous report claimed the runtime was reconstructed to the qualified identities. That claim
was **too strong**, and Central is right to correct it. What was actually measured:

| Predicate | Canonical requirement | Actually achieved | Status |
|---|---|---|---|
| `python --version` | 3.12.12 | 3.12.12 | **MATCH** |
| `sqlite3.sqlite_version` | 3.50.4 | 3.50.4 | **MATCH** |
| `ssl.OPENSSL_VERSION` | 3.0.20 | 3.0.20 | **MATCH** |
| `zlib.ZLIB_VERSION` | 1.3.1 | 1.3.1 | **MATCH** |
| `pip freeze --all` | 123 entries, sha256 `75d305cf99…` | **not reproduced** | **FAIL** |
| PTH digest | `2638ce9e…` | **not verified** | **FAIL** |
| GLVND | 1.6.0 | **absent** | **FAIL** |
| Build-tools freeze | `60a5bf7f…` | **not verified** | **FAIL** |
| pytest | 9.2.0 | **8.4.2** | **MISMATCH** |
| pandas | 2.2.3 | **removed** (needs `_ctypes`) | **MISSING** |
| `_ctypes` | present | **absent** | **FAIL** |

The accepted control `test_f03_cp03_entry.py::test_A06_runtime_identity_is_the_qualified_one`
checks only the four version strings. It **passes**, and it was previously presented as
establishing qualification. It does not: it is one of several canonical predicates, and the
package/GLVND/PTH/build-tools predicates were never measured at all.

**Therefore every test result in this checkpoint is labelled:**

```
SUPPLEMENTARY_RECONSTRUCTED_RUNTIME
```

The interpreter is a genuine CPython 3.12.12 built against OpenSSL 3.0.20, SQLite 3.50.4 and
zlib 1.3.1 — which is why the version-identity control passes and why the four populations below
are meaningful evidence about the *code*. It is **not** the accepted A3 package population, and
nothing here should be read as final runtime qualification.

## 4. Test results, with actual environment attribution

Environment: `SUPPLEMENTARY_RECONSTRUCTED_RUNTIME` — CPython 3.12.12 (source build),
pytest 8.4.2, paho 2.1.0 in a separate broker venv, Mosquitto 2.0.23 (source build).

All runs performed by the same bash invocation against the same tree; each population below was
executed in the same overall invocation against this checkpoint's tree.

| Population | Nodes | Result |
|---|---|---|
| F04 isolated | 153 | 153 passed |
| F04 broker (53 carried + 10 new) | **63** | 63 passed |
| F03 | 225 | 225 passed |
| F01 | 382 | 382 passed |
| F02 assigned-store | 53 | 53 passed |
| **Total** | **876** | **0 failed, 0 errored, 0 skipped** |

Default repository database absent after every run; no surviving mosquitto processes.

These were re-executed on this lineage after the lineage correction — they are not carried
results.

## 5. Mutation evidence

| Mutant | Change | Result |
|---|---|---|
| `M-A3-1` | `if attestation.payload_sha256:` → `if False:` — binding recorded, never enforced | **KILLED** — A3, A3b |
| `M-A2-1` | unsatisfiable-forwarding guard → no-op, restoring the silent fallback | **KILLED** — A2 |
| `M-A4-1` | network-transport requirement for the broker environment removed | **survived initially → KILLED by `test_A4c`** after the gap was closed |

Each mutant was applied to a copy of the tree and the imported module path was verified
(`/tmp/mA3/iot/f04_broker_verifier.py` etc.) so the mutant was genuinely the code under test.
`M-A4-1` surviving was a real finding about this suite, not a detail that was quietly patched:
the guard existed but nothing pinned it, and the control was written to name it.

## 6. Protected-source preservation

Verified byte-identical to the published entry:

`iot/f01_contracts.py`, `iot/f02_ingest.py`, `iot/f02_b23_executor.py`,
`iot/f02_b23_validation.py`, `iot/f03_connected.py`, `iot/f03_schema.py`, `iot/f03_wire.py`,
`api/app.py`, `tests/conftest.py`, `rules/common.py`, `services/vent_controller.py`.

A7 untouched: refs `e6238be9`/`f0ec82ad`, plugin blob `5f28c654…`.

Secret scan over the whole delta: no private keys, certificates, credentials, tokens, databases
or bundles. No `.pem`/`.key`/`.crt`/`.sqlite*` path is added or modified.

## 7. What is not claimed

- Not CP03 acceptance. Not F04 acceptance. Not F05.
- Not full A3 runtime qualification — see §3.
- No production deployment or physical hardware readiness; no physical actuation.
- No CP04 work. No merge. No A7 reopening. No new remote branch. No PR.
- No historical A6 closure; no connection-population conservation.
- A broker PUBACK remains neither acknowledgement nor domain completion.

## 8. Next operations

G2 (continuous runtime) → G3 (main node) → G4 (pump, windows) → G5 (camera) → G6 (reconnect and
recovery) → G7 (applicable A5/A6, regression, causal controls) → G8 (final acceptance).

Final acceptance requires the **complete canonical runtime qualification**, not the reconstructed
one used here.
