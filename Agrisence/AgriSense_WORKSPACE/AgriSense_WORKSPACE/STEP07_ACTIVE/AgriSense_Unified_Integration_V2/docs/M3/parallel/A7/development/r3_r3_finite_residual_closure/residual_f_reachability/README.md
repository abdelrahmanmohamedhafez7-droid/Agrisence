# Residual F — reachability and in-namespace activity

Finite residual closure, A7-CP01-R3-R3. Residual F names two defects in the accepted R3-R2 evidence
at `development/r3_r2_targeted_final_runner_closure/bounded_readiness/a7cp01-run.7JZe7yyS/`.

Both were confirmed present in the accepted artifact before anything was changed.

## The two defects

### F1 — "unreachable" was recorded as "denied"

`outside_reachability.probes` held four addresses — `192.0.2.1`, `198.51.100.1`, `203.0.113.1`
(TEST-NET-1/2/3) and `198.18.0.1` (RFC 2544 benchmarking) — every one on port 9, every one returning
`OSError: [Errno 101] Network is unreachable`.

`Errno 101` means *no route exists*. The same result is obtained from any context, including one with
full external network access. It is a statement about the addresses, which nobody owns; it is not a
statement about the isolation boundary. The artifact drew the stronger conclusion from the weaker
measurement.

The source comment already said a denial must be "recorded as an observed failed connection, not
inferred from a missing route" — but the probe targets made that impossible to honour, because an
unroutable address cannot produce any other kind of failure.

### F2 — an empty list was recorded as a bound

`in_namespace_listener` recorded `listeners: []`, `owned_pids: []`, `listener_count: 0`. An empty list
is the *absence of a measurement*. It is equally consistent with "nothing is listening" and with
"nothing was looked for". Nothing in the record distinguished the two, and the stage derived success
from it.

## The corrections

### F1 — an owned resource, availability first

`ns_worker.probe_owned_outside_resource()` replaces the probe list. It starts a TCP listener on the
host loopback — a resource the executor owns, not an address borrowed from a documentation range —
establishes that it is **available** by connecting to it from the owning context (outside the
namespace), and only then attempts the same endpoint from inside the measured namespace.

The conjunction is the evidence:

```
available from owner  AND  refused from inside  ->  ok
```

Either half alone is recorded as insufficient, and `ok` is false. `documentation_addresses_used_as_evidence`
is pinned to `false` on every record. The four unroutable addresses survive only as
`UNROUTABLE_DOCUMENTATION_PROBES`, asserted never to be the evidence source.

`classify_connection_outcome()` makes the distinction explicit and finite:

| Situation | Classification | Citable as denial |
|---|---|---|
| owned, shown available, refused from inside | `DENIED` | yes |
| owned, never shown available, failed | `NOT_ESTABLISHED` | no |
| not owned, `Errno 101` | `UNREACHABLE_NO_ROUTE` | no |
| not owned, other failure | `NOT_ESTABLISHED` | no |
| not owned, succeeded | `UNEXPECTEDLY_REACHED` | no |
| no attempt made | `NOT_ESTABLISHED` | no |

### F2 — a live connection to a subject-reported address

`ns_worker.probe_in_namespace_loopback_lifetime()` spawns a subject *inside* the namespace. The subject
binds an ephemeral loopback port, writes the address it actually bound together with its own namespace
identity, and holds the listener open. The harness then connects to that address from inside the same
namespace while the subject is still alive.

The address is never asserted by the harness: it is read back from the subject. If the subject reports
no address, the result is `NOT_ESTABLISHED` with the reason, not an empty success.

`r3_cli.classify_in_namespace_activity()` requires `live_connection_observed is True` **and**
`address_source == "reported by the subject from inside the namespace"`. A named listener with no
connection is still `NOT_ESTABLISHED`.

`_find_owned_listener()` and the `in_namespace_listener` payload field are removed; a control asserts
they cannot reappear.

## A third defect, found while correcting the second

Registering the lifetime probe in the command allowlist exposed a latent bug in
`_expand()`: it applied `str.format()` to the pattern. A pinned program text that contains braces —
any dict literal, f-string or slice — made `str.format` interpret the braces as fields, so the worker
died with `WORKER_ERROR: KeyError: "'port'"`, naming the first brace-delimited word inside the program
rather than anything wrong with the request.

This had been invisible because `NAMESPACE_PROBE_PROGRAM` happens to contain no braces. It would have
broken the first program that needed one — the kind of failure that reads as a caller error and is
actually a harness bug.

`_expand()` now substitutes the three known tokens (`{python}`, `{run_dir}`, `{harness}`) literally
and leaves every other character untouched, so braces in program text are inert. The worker's generic
exception handler also now returns a `traceback`, because a bare exception message loses the line.

## Controls

Two drivers, both exit 0.

**`harness/a7h/r3_r3_f_controls.py` → `f_static_controls.json` — 9/9**

Shape of the correction, plus replay of the accepted rows through the new classifiers.

| Control | Observed |
|---|---|
| F1-DENIAL_TARGET_IS_AN_OWNED_RESOURCE | `127.0.0.1:<ephemeral>`; not in the four banned ranges |
| F1-AVAILABILITY_ESTABLISHED_BEFORE_DENIAL | availability `true`; denial `NOT_ESTABLISHED` without a worker; `ok` false |
| F1-UNREACHABLE_IS_NOT_DENIED | reached `192.0.2.1:9` from this sandbox → `UNEXPECTEDLY_REACHED`, not denial |
| F1-OLD_PROBE_SHAPE_IS_REJECTED | accepted row → `UNREACHABLE_NO_ROUTE`, `may_be_cited_as_denial: false` |
| F2-EMPTY_LISTENER_IS_NOT_A_BOUND | accepted row → `NOT_ESTABLISHED`, `is_a_bound: false` |
| F2-MEASURED_CONNECTION_IS_REQUIRED | measured → `MEASURED`; listener without connection → `NOT_ESTABLISHED` |
| F2-STAGE_NEVER_REPORTS_EMPTY_SUCCESS | `_find_owned_listener` / `in_namespace_listener` absent |
| F3-ACCEPTED_EVIDENCE_CARRIES_BOTH_DEFECTS | 4 probes, all `101`; `listener_count: 0`; defects F1 + F2 |
| F3-CORRECTION_IMPORTABLE | four callables and three constants present |

**`harness/a7h/r3_r3_f_live_controls.py` → `f_live_controls.json` — 4/4**

The measurements themselves, taken in a live private namespace (`unshare -Urnp --fork`), which this
sandbox can create.

| Control | Observed |
|---|---|
| F1-OWNED_RESOURCE_DENIED_FROM_INSIDE | available from owner `true`; refused from inside `ConnectionRefusedError: [Errno 111]`; `DENIED` |
| F2-IN_NAMESPACE_LOOPBACK_MEASURED | `127.0.0.1:41003`, subject namespace `net:[4026532087]` = measured namespace; `MEASURED` |
| F2-PAIR_IS_INTERNALLY_CONSISTENT | outside port 33275 ≠ inside port 41003, same namespace |
| F2-OLD_SHAPE_FAILS_IN_THE_SAME_ENVIRONMENT | accepted shape → `NOT_ESTABLISHED` where the measured pair → `MEASURED` |

The `Errno 111` versus `Errno 101` contrast is the whole correction in one number: `111` is a live
resource refusing a connection across the isolation boundary; `101` is an address that never existed
as a reachable destination.

Cleanup: `stop()` reported `terminated: [3]`, `unreaped: []`, `worker_exit: 0`.

## Not established

- **The full runner was not re-executed.** `r3_cli`'s isolation stage now emits the corrected payload,
  but the end-to-end runner still cannot run: `rfc8785` is missing from this environment, so
  `F01Authorities()` cannot load and matrix/temporal artifacts cannot be regenerated. The stage was
  corrected and its functions driven directly; the artifact it would write was not produced.
- **The accepted artifact was not overwritten.** `namespace_reachability.json` under
  `a7cp01-run.7JZe7yyS/` still holds both defects. That is deliberate: it is the record of what was
  accepted, and the correction is a separate, reviewable claim.
- **No claim is made about external network reachability.** The corrected control measures the
  boundary, not the internet. What is now shown is that an owned resource reachable from outside is
  refused from inside.
