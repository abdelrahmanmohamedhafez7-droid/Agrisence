# F04 CP03 — Tool-Limit Checkpoint (Gates G0–G1 complete)

**STATUS = INCOMPLETE_TOOL_LIMIT_CHECKPOINT**

This is not a completion claim. CP03 Stages B–F are **not implemented**. This record exists so a
continuation can resume without repeating G0 or G1.

---

## What is actually complete

| Gate | Scope | Status |
|---|---|---|
| **G0** | Entry verification, environment recovery | **COMPLETE** — 866 historical nodes reproduced |
| **G1** | Stage A: final trust consumer integration (A1–A4) | **COMPLETE** — 10 new controls, 3 mutants |
| G2 | Continuous runtime (`f04_runtime`) | **PASSED** — 6 controls, published `783c843b` |
| G3 | Main-node simulation (`f04_main_node`) | **PASSED** — 9 controls, 7/7 mutants killed, published `1adec25d` |
| G4 | Pump + two independent windows (`f04_device_safety`) | **NOT STARTED** |
| G5 | Camera stub (`f04_camera_node`) | **NOT STARTED** |
| G6 | Reconnect / restart / recovery | **NOT STARTED** |
| G7 | Applicable A5/A6 + regression acceptance | **NOT STARTED** (populations run, predicates not disposed) |
| G8 | Publication + independent readback | **BLOCKED** — mandatory CP03 predicates unmet |

## Exact identities

| | Value |
|---|---|
| Entry HEAD | `a349807e1f85bc34b624d0bf5b34d6dfa5cd2010` (verified) |
| Entry tree | `4ac042a84a45fcc65e9eabbd3070c1fd8a7c9b4d` (verified) |
| Entry parent | `2f0e6c543f5029f4babca06616f025952e358271` (verified) |
| Remote Central HEAD | `a349807e…` — **unchanged at CP03 start** |
| Local branch | `arena/803721a2-agrisence` |

**Tested candidate** (all populations ran here): commit `b6c243fe`, parent `a349807e`.
The later commit is evidence-only and is reported at delivery, not here — a file cannot state
the hash of the commit containing it. `03_LINEAGE_CORRECTION.md` records why the first attempt
was on the wrong base.

## Environment (G0)

| Identity | Required | Recovered |
|---|---|---|
| CPython | 3.12.12 | 3.12.12 |
| SQLite | 3.50.4 | 3.50.4 |
| OpenSSL | 3.0.20 | 3.0.20 |
| zlib | 1.3.1 | 1.3.1 |
| Mosquitto | 2.0.23 | 2.0.23 |
| Paho MQTT | 2.1.0 | 2.1.0 |

Canonical runtime path `/home/user/agrisence-a3/runtime` with `venv/bin/python` and
`sqlite-install/lib`, verified by the accepted control
`test_f03_cp03_entry.py::test_A06_runtime_identity_is_the_qualified_one`, which **passes** rather
than skipping.

Broker dependency layout preserved as separate: paho lives only in `/home/user/f04-broker-venv`.

## Populations at this checkpoint

| Set | Nodes | Result |
|---|---|---|
| F04 isolated | 153 | 153 passed |
| F04 broker (53 carried + 10 new Stage A) | **63** | 63 passed |
| F03 | 225 | 225 passed |
| F01 | 382 | 382 passed |
| F02 assigned-store | 53 | 53 passed |
| **Total** | **876** | **0 failed, 0 skipped** |

Default repository database absent after every run; no surviving mosquitto processes.

## Nodes newly added

| Module | Nodes | Purpose |
|---|---|---|
| `tests/test_f04_trust_consumption.py` | **10** | A1 real plugin→F02 chain; A2 startup refusal; A2b legacy lane untouched; A3/A3b message binding; A4 stranger refused; A4b label without attestation; A4c broker env needs network transport; A4d misconfiguration representable |

Historical populations are preserved: the new nodes are additions inside a new module, so
153/53/225/382/53 remain intact and the 63 is 53 + 10.

## Mutants

| Mutant | Result |
|---|---|
| `M-A3-1` binding recorded but not enforced | **KILLED** (A3, A3b) |
| `M-A2-1` silent fallback restored | **KILLED** (A2) |
| `M-A4-1` network-transport requirement dropped | **survived → KILLED by A4c** after the gap was closed |

## Changed paths relative to entry

```
iot/f04_broker_verifier.py        Attestation binding; enforced at redemption
iot/f04_transport.py              (reverted: context stays frozen)
iot/f04_principal.py              derive_f02_principal(delivery=...)
iot/f04_mqtt_adapter.py           require_trusted_forwarding; startup guard; digest over app bytes
iot/f04_gateway.py                broker env admitted under network-transport requirement
tests/test_f04_trust_consumption.py   NEW (10 nodes)
docs/.../cp03-continuous-device-lifecycle/   NEW evidence
```

No new production modules were created. None of `f04_runtime.py`, `f04_simulator.py`,
`f04_main_node.py`, `f04_camera_node.py`, `f04_device_safety.py`, `f04_scenarios.py` exists yet.

## Protected source preservation

| Item | Verdict |
|---|---|
| `iot/f02_*`, `iot/f03_*`, `iot/f01_contracts.py` | **unchanged** |
| `rules/`, `services/` | **unchanged** |
| `api/app.py` | **unchanged** |
| Historical F01/F02/F03 tests | **unchanged** |
| `tests/conftest.py` F04-only scoping | **unchanged from CP02** |
| A7 refs `e6238be9` / `f0ec82ad`; blob `5f28c654` | **untouched** |
| Non-target remote refs | **untouched** (no push performed) |

## Why publication did not occur

CP03 conditional publication requires that **all mandatory applicable CP03 predicates pass**.
They do not:

1. No continuous runtime exists (Stage B).
2. No main-node or camera-node simulator exists (Stages C, E).
3. No pump/two-window lifecycle controls exist (Stage D).
4. No reconnect/restart recovery campaign exists (Stage F).
5. Applicable A5/A6 predicates are not disposed (G7).

Publishing a partial candidate as *accepted* is exactly what the packet forbids. The work is
preserved in local commits plus the recovery bundle instead.

## Exact resume instructions

1. Re-establish the environment using `00_ENVIRONMENT_RECOVERY_RECORD.md` §4 if it is gone.
   Order matters: cJSON → OpenSSL (`install_dev`, then consolidate `lib64` → `lib`) → zlib →
   SQLite → **build `_ffi`/libffi only if pandas is needed, which it is not** → CPython with
   `--with-openssl=<prefix> --without-ensurepip` → pip from a wheel → Mosquitto → plugin.
2. Set, for every broker run:
   `F04_MOSQUITTO=/home/user/recovery/mosquitto-2.0.23/src/mosquitto`,
   `F04_PLUGIN_DIR=/home/user/f04plugin`, `LD_LIBRARY_PATH=/home/user/recovery/prefix/lib`,
   `OPENSSL_CONF=/home/user/recovery/prefix/ssl/openssl.cnf`,
   `PYTHONPATH=$PWD:$PWD/tests:/home/user/f04-broker-venv/lib/python3.12/site-packages`,
   `TMPDIR=/tmp/a3-tmp`.
3. **Do not redo G0 or G1.** G1 is closed and mutation-verified.
4. ~~Begin **G2**~~ — done. Next is **G4**: the pump and two independent windows.
   `iot/f04_simulator.py` (deterministic scenario scheduling, coherent application clock, real
   network timeout semantics distinct from virtual scenario time).
5. Reuse `SimulationExecutor`, `ManagedSimulation`, the F03 ledger and the existing scientific
   rules. Do **not** build a second command ledger, outbox, authorization engine or rule engine.
6. Keep the `A2` invariant in every integrated runtime: `require_trusted_forwarding=True` and a
   real `trusted_prefix`. **Never** disable preflight in an integrated lane.

## Known traps, so they are not rediscovered

- Preflight requires `cwd == backend_root` **and** the registry/api/config triad.
- `Gateway` has no `close()`; the `SimulationExecutor` context manager owns shutdown.
- F02 durability must be read **after** the executor releases the sandbox, via a second
  `ManagedSimulation` lease; opening one while the executor holds it is refused.
- `AuthenticatedPrincipalContext` is **frozen**. Do not attach state to it; pass parameters.
- `trusted_broker_world` publishes forwards for both `d1` and `d2`. Subscribe to a specific topic
  when a control is about one device, or the other device's forward will mask the case.
- The inner directory is `Agrisence`, not `Agrisense`.
- The repository was restored as a **shallow** clone; `git fetch --unshallow` is required or one
  F03 control silently skips.

## Non-claims

- No CP03 acceptance. No F04 overall acceptance. No F05.
- No production deployment readiness, no physical hardware readiness, no physical actuation.
- No A7 reopening, no merge, no new remote branch, no PR.
- No historical A6 closure; no parent/child connection-population conservation.
- A broker PUBACK is neither acknowledgement nor domain completion.
