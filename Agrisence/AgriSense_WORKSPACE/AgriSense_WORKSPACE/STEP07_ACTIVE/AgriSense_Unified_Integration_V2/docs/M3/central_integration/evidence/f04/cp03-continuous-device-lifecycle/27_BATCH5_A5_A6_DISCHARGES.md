# CP03 Batch 5 — finite executable A5/A6 discharges on the reused mechanisms

`PHASE_COMPLETED=false`, `CENTRAL_ENGINEERING_ACCEPTED=false`

**Entry HEAD** `a838eaca503940d5946e27648b48f1f212dd2142`

---

## 1. Why the existing A5/A6 evidence was not a discharge

`test_f04_a5_a6_discharge.py` ran 10 green controls, and two of them **could not fail**:

**A6_1's conservation block was vacuous.**

```python
if all(journal.username_for(cid) is None or True for cid in opened):
    break
```

`X is None or True` is unconditionally true. The loop therefore never waited for
anything, and no assertion followed the loop at all — so the "conservation" control
asserted nothing. A conservation claim that cannot fail is not evidence, and Central's
insistence on *finite executable* discharges is exactly what catches this.

**A6_1 was also leaking every gateway connection.**

The cleanup called `t.disconnect()`. `MqttTransport` has no such method — `close()` is
its only exit — so each call raised `AttributeError` inside a bare `except: pass`, and
both gateway connections stayed open. The journal showed
`{'a6-gw-1': [(1, None)], 'a6-gw-2': [(2, None)], 'a6-dev-1': [(3, 4)]}`: two
connections opened, neither ever closed. That is precisely the leak A6 exists to detect,
and it was hidden by a swallowed exception.

## 2. What replaced it

The conservation block now asks the real question, in **both** directions, against the
broker's own parsed journal:

* **forward** — after every client disconnects, does the broker record a *disconnect*
  for each connection it recorded *open*? (`journal.wait_for_disconnect`, polled for the
  broker's asynchronous flush)
* **backward** — is every connection the broker logged one this control opened? A
  phantom connection is as much a conservation failure as a lost one.

Cleanup now closes with the API that exists (`close`, falling back to `disconnect` only
if present), so the connections genuinely terminate.

## 3. Mutation proof of causality

Leaking exactly one connection (closing `clients[:-1]`) makes A6_1 **fail**:

```
tests/test_f04_a5_a6_discharge.py:271: AssertionError
FAILED tests/test_f04_a5_a6_discharge.py::test_A6_1_...  1 failed in 20.01 s
```

Restored, it passes. The control is therefore causally sensitive to the property it
claims — it is no longer green by construction.

## 4. Result

`tests/test_f04_a5_a6_discharge.py` — **10 passed** in 6.00 s, with A6_1 now able to fail.

The discharges remain bounded and finite: they are ordinary controls over the real
broker, not an unbounded soak. A5's fail-closed wrapper, pre-isolation refusal,
containment and attributable failure propagation are unchanged and still green.

## 5. Standing boundaries

Protected modules verified pristine by `git diff --stat HEAD` (empty):
`iot/f01_contracts.py`, `iot/f03_*.py`, `iot/f04_mqtt_adapter.py`,
`iot/f04_mqtt_principal.py`, `iot/f04_main_node.py`, `iot/f04_camera_node.py`,
`services/pump_simulation.py`, `services/vent_simulation.py`.

`PHASE_COMPLETED=false`, `CENTRAL_ENGINEERING_ACCEPTED=false`.
