# S09-CP04 — qualification

## Native (qualified interpreter + separate client path)

```
PYTHONPATH=/home/user/p1s04-broker/client/lib/python3.12/site-packages \
PYTHONDONTWRITEBYTECODE=1 /home/user/p1s04-runtime/venv/bin/python -B -m pytest tests/g01/ -q
236 passed
```

`runtime files newer than the C13 closeout: 0` — the payload is unchanged, so the
C13 fingerprint `c4405921…` still holds. A06 was not rerun (no identity impact).

## Host

```
pytest tests/g01/ <10 adapted suites> -q    # order A → 397 passed
pytest <same suites reversed> -q            # order B → 397 passed
```

397 unique identities, 0 failures, 0 errors, 0 skips (was 381 → +16: 14 device
authenticity controls, 10 cross-domain controls net of the 8 removed S08 device
controls, 8 backup adapter, plus new storage controls).

## What this does and does not qualify

Qualified here: identifier-only refusal on every device/internal HTTP route; the
transport-principal admission boundary's refusals; grant authorization ordering;
WAL-safe snapshots and journaled rollback across a four-domain inventory; the G01
backup adapter's snapshot, restore and refusal matrix.

**Not qualified**: any positive device authentication (no broker-authenticated
carrier executed — see S09-CP01), A6_INT_01, A5_R1_Q02, and the nonpass classes C,
E and F in the historical suites. No aggregate green claim is made and no broad
unqualified campaign was re-run.
