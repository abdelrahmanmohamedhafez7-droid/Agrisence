# GC-G02 S02 CP08 — independent A06 qualification

A06 is the mandatory runtime-identity control: every authoritative store open must be a
declared population member, and the observed population must reconcile exactly with the
declared one. It is qualified here **twice, independently**:

1. inside lane B (`tests/g01`, 373 passed) — the A6 campaigns including the G02 population;
2. natively, outside the test harness, through
   `scripts/g01/g02_s02_a06_qualification.py` on a fresh private allocation.

The second run exists so a reviewer can reproduce the qualification with one command,
without pytest, without fixtures, and without the rest of the suite:

```
D=$(mktemp -d /tmp/g02-s02-a06-XXXX); chmod 700 "$D"
PYTHONPATH=/home/user/p1s17-broker/client/lib/python3.12/site-packages:$PWD/tests \
  /home/user/p1s17-runtime/venv/bin/python -B \
  scripts/g01/g02_s02_a06_qualification.py "$D" a06_native_qualification.json
```

Exit code 0 only on an exact reconciliation; otherwise the verdict errors are printed and
the process exits 1.

## Result (`a06_native_qualification.json`)

```
campaign_id              = g02-scheduler-a6:<epoch>
verdict_ok               = true
expected_operations      = 11
observed_operations      = 11
observations             = 13
roots                    = 13
attestations             = 13
children                 = 0
failures                 = 0
declared_plan_size       = 11
declared_root_opens      = 13
job_state                = completed
job_effect_state         = EFFECT_COMMITTED
stages                   = install, schedule, materialize, claim, heartbeat, reconcile,
                           reclaim, complete, enqueue, camera, read
```

## The declared population (unchanged by S02)

| # | operation | authoritative call site |
| --- | --- | --- |
| 1 | `g02-scheduler-install` | schema installation / additive migration |
| 2 | `g02-scheduler-schedule` | schedule definition, enable/disable |
| 3 | `g02-scheduler-enqueue` | durable job enqueue |
| 4 | `g02-scheduler-claim` | claim + lease |
| 5 | `g02-scheduler-complete` | complete / fail / block / receipt |
| 6 | `g02-scheduler-heartbeat` | worker registration and health |
| 7 | `g02-scheduler-reconcile` | two-phase lease reconciliation |
| 8 | `g02-scheduler-camera` | camera capture request record |
| 9 | `g02-scheduler-read` | inspection reads |
| 10 | `g02-scheduler-materialize` | occurrence materialization |
| 11 | `g02-scheduler-effect-probe` | declared probe read at the reconciliation boundary |

13 root opens for 11 operations because reconciliation opens twice per pass (plan, then
apply) — a real sequence, counted rather than smoothed away.

`tests/g02/test_g02_a6.py::test_the_s02_population_is_additive_and_disjoint` proves the G02
population is disjoint from the accepted G01 populations (`PLAN` 11 / `ROOT_COUNT` 9 /
`CHILD_COUNT` 2, `DEVICE_READ_PLAN` 3), and
`::test_the_s02_seams_open_only_declared_operations` proves the S02 seams (two-phase
reconcile, effect probe) are inside the population and that `OPERATIONS == G02_PLAN`
exactly. `::test_an_undeclared_operation_is_refused_before_it_can_open_anything` proves an
undeclared operation never reaches the store.
