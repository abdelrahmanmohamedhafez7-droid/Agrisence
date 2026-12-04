# A7-CP01-R3-R3 finite residual closure — coordination packet

Residuals A–F are closed and published. This packet states what each closure claims, what it does
not, and where an independent reviewer should push.

Branch `arena/2992a1da-agrisence`, HEAD `d2177da` (Residual F). Baseline `d57dfd05`.

Publication sequence, each verified against the remote before and after the push:

| Commit | Residual |
|---|---|
| `19b510f` | A — authority |
| `00f49b7` | B — semantics |
| `165f74b` | C — finalization |
| `c33f339` | D — authoritative dispatch |
| `c4b74e7` | E — matrix / reconcile / temporal fields |
| `d2177da` | F — reachability and in-namespace activity |

## A common shape

Every residual so far had the same defect: **a measurement was cited as a stronger claim than it
supported.** A missing route was cited as a denial. An empty list was cited as a bound. A range
rejection was cited as a syntax finding. A receiver topic was cited as an originating topic. A
principal was derived rather than recorded.

The corrections therefore share a form: name the weaker claim exactly, make the strong claim
impossible to assert without its own evidence, and record `NOT_ESTABLISHED` where the evidence is
absent. In each case a negative control replays the *accepted* record through the new classifier and
shows it is rejected — a regression cannot pass silently, because the old shape is a test input.

## Per-residual summary

| Residual | Directory | Controls |
|---|---|---|
| A | `residual_a_authority/` | 11 defined, 10/10 refused |
| B | `residual_b_semantics/` | 17 defined, 15/15 refused; 29/29 `raw_sha256` |
| C | `residual_c_finalization/` | 12 defined, 11/11 refused |
| D | `residual_d_authoritative_dispatch/` | 8/8; 21 modules proposed, `executed: false` |
| E | `residual_e_static_handoff/` | 8/8 field-level |
| F | `residual_f_reachability/` | static 9/9, live 4/4 |

## The one thing a reviewer should not accept at face value

**Residual F's live controls are the only place in this closure where a measurement was actually
taken in a live namespace.**

Residuals A–E were verified by driving the corrected functions and asserting on their output, because
the end-to-end runner cannot execute here: `rfc8785` is missing from this environment, so
`F01Authorities()` fails to import (`iot/f01_contracts.py:20`) and the matrix/temporal artifacts cannot
be regenerated. That is `NOT_RUN`, not passed, and it is recorded as such in each closure file.

For F, this sandbox can create a private namespace (`unshare -Urnp --fork`), so the corrected pair was
measured for real: an owned listener observed available from its owner and then refused from inside
with `Errno 111`; a subject inside the namespace observed bound and reachable on
`127.0.0.1:41003` in `net:[4026532087]`. These are measurements, not shape assertions.

## What is deliberately not done

- **The accepted R3-R2 evidence was not overwritten.** `namespace_reachability.json` under
  `a7cp01-run.7JZe7yyS/` still contains the four TEST-NET probes and `listener_count: 0`. It is the
  record of what was accepted; the correction is a separate claim that a reviewer can compare against
  it.
- **The runner was not re-executed.** No `run_summary.json` was produced, and none is claimed.
- **R4 is not authorized.** Residual D's `proposed_authoritative_invocation()` stands at 21 modules,
  `executed: false`; the `A7_R4_AUTHORIZED` precondition is unsatisfied by design.
- **No claim about external network reachability.** F measures the isolation boundary, not the
  internet. `192.0.2.1:9` turned out to be reachable from this sandbox, which is exactly why it was
  never a valid denial target.

## Where to push

1. **`Errno 111` versus `Errno 101`.** The correction rests on the distinction. `111` is a live
   resource refusing a connection across a boundary; `101` is an address that was never a reachable
   destination. If this distinction does not hold in a reviewer's environment, F1's live control is
   the one to challenge.
2. **Availability from the owner is checked in the harness process, not in a guaranteed-distinct
   network context.** The sandbox's host context and the namespace are distinct namespaces
   (`net:[4026532087]` differs from the host), but the availability check and the denial check are
   made by two different processes, not by two independently verified network stacks. A stricter
   reviewer could require the availability check to be taken from a third, explicitly identified
   context.
3. **The allowlist grew by one command.** `loopback-lifetime-probe` is pinned by program text, same as
   `namespace-probe`, and takes only a path under the run directory. A reviewer should confirm the
   path restriction is the only parameterisable part — it is: `argument_pattern: "probe-path"`.
4. **Residual E's field-level controls drive functions, not artifacts.** They prove the emitted values
   are right; they do not prove a regenerated artifact would be right, because no artifact was
   regenerated.

## Reproducing

```bash
cd <A7>/harness
python3 -m a7h.r3_r3_f_controls /tmp/f_static.json    # 9/9, exit 0
python3 -m a7h.r3_r3_f_live_controls /tmp/f_live.json # 4/4, exit 0, needs unshare -Urnp --fork
```

Both drivers resolve their paths from their own package location, not from a hardcoded depth and not
from `git rev-parse --show-toplevel` — the harness lives inside a nested checkout whose toplevel is
several directories above A7, which made a toplevel-relative path resolve nowhere.

## Status

Finite residual closure A–F is complete and published at `d2177da`. Stopping here for independent
finite closure review. No further residual is claimed, and nothing in R4 has been started.
