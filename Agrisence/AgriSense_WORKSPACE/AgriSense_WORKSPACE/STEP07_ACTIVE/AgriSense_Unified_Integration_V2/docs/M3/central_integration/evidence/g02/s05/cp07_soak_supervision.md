# CP07 — the integrated soak, the supervised SIGKILL restart, and the harness-leak decision

**Lane** GC-G02 · **Stage** S03 · **Checkpoint** CP07
**Branch** `arena/92fe256e-agrisence` · **Base for this checkpoint** `bee6c054` (CP06)

---

## 1. The soak: 300 s of measured time, one supervised process, every client closed

S02 measured 30.20 s. A soak that short cannot show renewal, cannot show a supervisor restart,
and cannot show that recurrence stays duplicate-free once the materializer has run for
hundreds of cycles. CP07's target is **≥ 300 s**, and the duration is measured with
`time.monotonic()` around real subprocess lifecycles — not simulated, not accelerated.

The supervisor is the test. The worker is `tests/g02/_s03_soak_child.py`, a separate OS
process whose progress is a JSON-lines file (so a killed process's last committed state is
readable without trusting stdout buffering). Two schedules are live: irrigation (`farm-a`,
1 s cadence) and the camera request (`farm-b`, 1 s cadence, whose consumer does not exist).

### The kill

The supervisor waits until the child holds a real claim, then sends **`SIGKILL`** — no
handler, no `finally`, no lease release:

```
os.kill(child.pid, signal.SIGKILL)
assert child.returncode == -signal.SIGKILL
```

A second child is then started *without* any knowledge of the first. It recovers the
interrupted work from durable evidence: the lease is expired, the declared probe decides the
effect state, and the job's final state is a truthful one. `recovered["state"] != "leased"` is
asserted, because a dead supervisor's lease must not outlive it.

### Result

```
G02_S03_SOAK elapsed_s=300.9 jobs=602 completed=301 blocked=301
              occurrences=602 handoffs=301 renewals=147
1 passed in 302.21s (0:05:02)
```

| what must hold | measured |
|---|---|
| measured elapsed time | **300.9 s** (≥ 0.95 × 300) |
| jobs / unique occurrence keys | 602 / **602** — no duplicated occurrence in any of ~600 cycles |
| receipts | exactly one per completed idempotency key; **none** for a blocked one |
| blocked family | only `camera.capture.request`, code `CAMERA_CONSUMER_UNAVAILABLE` — a missing dependency never became a success |
| completed family | only `soil.irrigation.advisory` |
| interrupted attempt | present, unacknowledged, and the job left `leased` only until the restart reconciled it |
| renewals | **147** — a slow child completed work that outlived its own 1 s lease |
| handoff events | **301**, all with distinct `event_id`, all `g02-p7-handoff/1` |
| store | still validates (`schema.SCHEMA_VERSION`) after 5 minutes |
| footprint | every artifact inside the private allocation; nothing in the parent directory |

**Renewal at soak level** deserves a word, because S02 could only prove it at worker level.
Inside the soak a second child runs a handler that deliberately sleeps 2.5 s against a 1 s
lease. The delay is *inside* the handler, so the worker's renewal thread is already running
while it sleeps; the only reason those cycles complete is that the lease was renewed. 147
renewals were observed across the run, and the parent asserts at least one *completed* cycle
under that slow handler — a renewal count with nothing completed would prove nothing.

## 2. The cross-suite harness leak — decided, not documented around

CP03 disclosed it honestly rather than silently: `tests/test_api_smoke.py` +
`tests/g02/test_g02_a6.py` + `tests/g01/test_login_and_bootstrap.py` in one process failed the
G01 harness controls, while each module passed alone. **CP07 fixes the cause.**

| finding | detail |
|---|---|
| cause | `tests/g02/_support.provision_authority()` set `AGRISENCE_G01_BOOTSTRAP_TOKEN` in the **ambient** environment and never put it back. The token is read by `bootstrap_owner` and by nothing else, so the setting was process-wide for no reason. |
| consequence | the G01 harness restores "what was there before *it* ran", so a value left by another suite is indistinguishable from a real misconfiguration; its cached `previous` values then described a world that no longer existed, and two of its honesty controls failed — correctly. |
| fix (tests only) | the token is set for the duration of the bootstrap call and restored in `finally`; the environment is left exactly as found. |
| what did **not** change | nothing in `services/`, `api/` or `scripts/`. The product did not have this defect, and the assertions were not relaxed to hide it. |

Two controls prove it, and both are in the default suite:

| control | what it proves |
|---|---|
| `test_provisioning_an_allocation_leaves_the_environment_exactly_as_it_found_it` | with no token set, none is left; with a caller's sentinel token set, the sentinel survives |
| `test_the_combination_that_used_to_leak_now_passes_in_one_process` | the exact three modules, one process, exit 0 — the failure is gone, not reordered |

## 3. Runtime identity — untouched

Measured before and after this checkpoint with the S02 measurement script (copied to this
directory, read-only):

```
entries      = 73340
fingerprint  = 2fcde1483f6fc16b88b3dbe15521e4188fe1a294ddc4ad84a95ae408d300f860   (unchanged)
broker       = 6a11eb95e7608c483f7dcb0cbec56bace32438074efbee982d179ca2c7e16449
plugin       = 9d3508b7ceab90cf8141f7c44545de1b3c00f807a7582c99a498c4e20b8cf316
```

Nothing was installed, rebuilt or patched in the runtime. Every run used
`PYTHONDONTWRITEBYTECODE=1 -p no:cacheprovider`, so the worktree stays clean and the
fingerprint cannot drift as a side effect of running controls.

## 4. Results

| Run | Result |
|---|---|
| `pytest tests/g02` (soak gated off) | **138 passed, 3 skipped** (43.29 s) — `junit-g02-cp07.xml` |
| `pytest tests/g02/test_g02_s03_soak.py` with `G02_S03_SOAK_SECONDS=300` | **1 passed, 302.21 s** — `junit-g02-soak.xml` |
| `pytest tests/g01` | **373 passed** (174.71 s) — `junit-g01-cp07.xml` |
| CP06 baseline | 136 passed / 2 skipped · 373 passed |

The third skip is the soak itself: a gated control reports `skipped`, never `passed`, so a
suite run can never be mistaken for a soak run.

## 5. Residuals

1. **The soak is single-process-per-lifecycle, on one host.** It proves durability across a
   `SIGKILL` and across hundreds of cycles; it does not prove behaviour under host loss, clock
   jumps on the host (the store's monotonic guard is exercised, but not by a real clock step),
   or multi-host contention.
2. **Distribution of failures is not adversarial.** The soak's failures come from real
   dependencies that are genuinely absent (G03 consumer) and from one deliberate slow handler.
   It does not inject faults at random.
3. **The leak decision fixes the one leak that was found.** A future harness that mutates
   ambient environment would have to be caught by its own control; the pattern this fix
   establishes is "set for the duration of the need, restore in `finally`", and
   `_support.provision_authority` now demonstrates it.
4. **`elapsed ≥ 0.95 × target` is a floor, not a guarantee of load.** A heavily loaded CI host
   would make the measured time longer, never shorter, and the control tolerates that.
