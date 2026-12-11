# 02 — the fixture correction, stated exactly

## The authorized file

```
tests/test_f03_cp03_connected.py
old blob  89fdb136065df676f8ed61620d6fdb93f411ffc2
new blob  b253d4a0ca1926220807db961d5fb89c1db4df53
```

Exactly **one** file changed in the whole repository. Verified:

```
git status --porcelain | wc -l              -> 1
git status --porcelain -- iot services rules api config contracts | wc -l  -> 0
```

## The diff

```diff
-def _init_window(vent, window, *, state='closed', event='init'):
+def _init_window(vent, window, *, state='closed', event='init', now=None):
+    """Initialize a window lane at the instant the caller will actually work at.
+
+    The initialization is persisted as ``last_transition_at`` and the controller refuses a
+    ``last_transition_at`` that is in the future of its reference instant. Dispatching at the
+    frozen ``NOW`` therefore requires initializing at an instant at or before ``NOW`` -- deriving
+    it from the wall clock made the control depend on the current calendar date. ``now`` defaults
+    to ``NOW`` minus the interval this fixture has always used, so init and dispatch share one
+    clock while the established initialization lead -- and therefore every dwell gate the suite
+    already depends on -- is unchanged.
+    """
     vent.initialize_state(
         farm=FARM, plot=PLOT, window=window, state=state, quality='ok',
         initialization_evidence={'provenance': 'synthetic_fixture', 'synthetic': True},
         event_id=f'{event}-{window}', simulation=True, simulation_confirmed=True,
-        now=_vent_clock() - timedelta(minutes=10))
+        now=(now if now is not None else _domain_time() - timedelta(minutes=10)))
```

## Why this is the smallest correct form

1. **No new abstraction.** `_domain_time()` already exists in the file (line 59) and is the
   module's existing frozen-instant helper (`datetime.fromisoformat(NOW…)`). The correction reuses
   it rather than introducing a second clock concept.
2. **The 10-minute lead is preserved exactly.** This matters and was verified, not assumed: the
   controller applies `min_closed_dwell_s = 300 s` against
   `elapsed = reference_now − last_transition_at`. A naive "init at NOW" would make `elapsed = 0`
   and the dwell gate would refuse the control. Measured (see `../02_failure_and_diagnosis/`):
   * `init = NOW` → **REFUSED** (dwell);
   * `init = NOW − 10 min` → **AUTHORIZED**;
   so keeping the lead is what makes the initialized window a *valid* previous state rather than
   a fresh one.
3. **Callback signature preserved.** `_init_window` has 7 call sites in this file
   (lines 384, 385, 412, 444, 877, 878, 1253, 1254, 2055); all use the 3-argument positional/keyword
   form. `now` is keyword-only with a default, so **no call site changed** and no caller can be
   silently affected.
4. **`now` is genuinely useful, not decorative.** It lets a caller initialize at an explicit
   instant, which is what the night-time / boundary controls need.

## What deliberately was NOT changed

| Not changed | Evidence |
|---|---|
| Production clocks (`datetime.now` in services/rules) | `git status` shows 0 production paths changed |
| Future-timestamp rejection | causal control C4: `init = NOW + 10 min` still **REFUSED** |
| Rule 3 thresholds, daypart boundaries, policies | `config/`, `rules/` untouched |
| Dwell / anti-chatter intervals | preserved by keeping the 10-minute lead (control C5) |
| Command expiry rules | `iot/f03_*` untouched |
| Assertions or expected outcomes | the test body is byte-identical; only the helper changed |
| F01/F02/F03 production source | all six protected blobs unchanged |
| Domain or persistence services | `services/` untouched |
| Scientific profiles / model artifacts | `config/` untouched |

No `xfail`, no `skip`, no assertion weakening, no system-clock manipulation, no forced
authorization. The control still requires a **real** `recommend_open` from the actual Rule 3 path:
the gate decides, and a night-time or under-dwell instant still refuses.

## Window A / Window B semantics preserved

The control's own assertions are untouched:

```python
assert outcomes['a'].outcome == 'dispatched'
assert outcomes['b'].outcome == 'failed'
assert outcomes['b'].reason == 'TRANSPORT_REFUSED'
assert links.get(ledger.find_by_request(conn, scope(), 'req-a').command_id) is not None
```

Window A still dispatches successfully; Window B is still *deliberately left uninitialized* and
is still refused; the durable ledger/link assertions are the original ones.

## Date-independence, demonstrated

Method: the test module's own `datetime` symbol is replaced (via `mock.patch.object`) with a proxy
whose `now()` returns a pinned instant. The **system clock is untouched**, and services receive a
genuine `datetime` instance. Scratch tree is a pristine `git archive` copy, so no repository file
was used for this experiment.

| wall clock pinned to | PRE-FIX source (blob 89fdb136) | CORRECTED source (blob b253d4a0) |
|---|---|---|
| 2024-03-01T12:00Z | — | **passed** |
| 2026-12-05T12:00Z (historical pass date) | **failed** | **passed** |
| 2026-12-11T12:00Z (EP-01 failure date) | **failed** | **passed** |
| 2027-06-15T12:00Z | **failed** | **passed** |

The pre-fix control fails on **every** probed date, not only today — it fails whenever the frozen
`NOW` is not within ten minutes to ~18 hours of the real moment. The corrected control passes on
every date. That is the causal proof: the corrected test does not depend on the current calendar.

## Isolated causal controls (each with a disposable store)

| # | Control | Result |
|---|---|---|
| C1 | default init persists exactly `NOW − 10 min` | `2026-12-05T23:50:00+00:00` — matches |
| C2 | default init then dispatch at `NOW` | **AUTHORIZED**, operation `awaiting_ack` |
| C3 | explicit `now=` instant is honoured | persisted `2026-12-05T23:40:00+00:00` — matches |
| C4 | `init = NOW + 10 min` (future) | **REFUSED** — future-timestamp guard intact |
| C5 | `init = NOW` (zero lead) | **REFUSED** — `min_closed_dwell_s` intact |

## One observation reported, not fixed

The same causal probe shows the vehicle authorizes a movement at **every** hour tested
(00, 03, 06, 12, 18, 21, 23) with well-watered synthetic inputs, even though `daypart()` correctly
returns `night` outside 06–18 and the profile's night temperature target is `[16, 22] °C`. This
reproduces identically on the **pristine HEAD (`89fdb136`) tree**, so it is **pre-existing and not
introduced by this correction**. It is out of the authorized file scope and is recorded in
`../13_obligations/` rather than acted upon.

A second pre-existing documentation inconsistency: `_vent_clock()`'s docstring (line ~92) refers to
`test_B_nighttime_ventilation_is_not_forced_open`, which **does not exist anywhere in the
repository** (grep: 0 definitions). Recorded, not fixed.
