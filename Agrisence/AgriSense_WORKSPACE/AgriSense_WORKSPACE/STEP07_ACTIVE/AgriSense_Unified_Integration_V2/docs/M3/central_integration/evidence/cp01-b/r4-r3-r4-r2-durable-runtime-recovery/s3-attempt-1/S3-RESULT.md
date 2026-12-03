# Complete S3 — actual result (attempt 1)

Executed through the qualified A3-composed path on candidate
`518c1076781818f833819475bbf4d6997795d6d3` with fresh measured authority
(nonce `21ae663f3efc439c9f3174f14cf9366a`).

## Actual counts (measured, not forced)

```
collected 3795 items
12 failed, 3783 passed, 34 warnings in 95.54s
A3_WRAPPER_FINAL=FAIL   child_status=1
```

The historical population is **3,795** and the run collected exactly **3,795**.
Historical comparison is preserved separately: the original run was
3,778 passed / 17 failed. This run is 3,783 passed / 12 failed.

## Mandatory postconditions — all PASS

`post_state=PASS`, `gate=PASS`, launch suppression `SUPPRESSED_OK`,
tripwire `EMPTY`, app attestation `matches: true`, `.pth` verified
`2638ce9e…`. The failure is test-level, not isolation-level.

## The 12 failures, by exact cause

### Cause A — 10 nodes: `SnapshotRejected: sandbox must be a private owned directory below /tmp`

| Suite | Node |
|---|---|
| r5 | `test_rejected_managed_binding_never_becomes_irrigation_or_accounting` [policy_pin, source_binding, farm_scope] |
| r4 | `test_managed_flow_to_actual_s3_boundaries_and_trusted_accounting` |
| r4 | `test_managed_counter_rejections_leave_accounting_unchanged` [quality, unconfirmed_wrap, interval, boot] |
| r4 | `test_managed_switch_diagnostic_cannot_become_tank_level` |
| r10_water | `test_water_two_float_reference_cannot_be_promoted_to_single_switch_or_percentage` |

Cause: `iot/f02_b1_preflight._private_sandbox` requires the sandbox path to be
**strictly below `/tmp`** and owner-private. The tests build their sandbox under
pytest's `tmp_path`, which the wrapper places at
`<a3-root>/tmp/pytest-<id>/…` — outside `/tmp`. Measured:

```
<attempt>/a3-runtime/tmp : /tmp in parents=False  mode=0o700  private=True
/tmp/a3-tmp              : /tmp in parents=True   mode=0o700  private=True
```

So this is run-environment substrate, not a production defect: the source,
the guard and the assertions are unchanged and the directories are correctly
private. It was not repaired by editing `iot/f02_b1_preflight.py`, which is
production code and out of scope.

### Cause B — 2 nodes: G01/G02 global gate reports source identity digest mismatch

`test_g01_g02_global_gate_is_conditional_and_accepts_complete_inputs` and
`test_g01_g02_global_gate_rejects_identity_and_source_inventory_mutations`
assert that the historical `strict-completion-audit.py` gate reports no
issues; it reports `source identity digest mismatch` for r16, r17 and r25.
Those are exactly the canonical proof sources this checkpoint was authorized to
adopt (F01/F03). The historical audit pins their original digests, so an
authorized adoption necessarily surfaces here. Reconciling it requires editing
the historical strict audit's pinned identities, which Central explicitly
forbids (`Preserve strict-completion-audit.py unchanged`).

## Disposition

Stopped at the exact failure population, per the checkpoint instruction not to
enter an unbounded repair loop. Full integrated regression was **not** started:
it is authorized only after complete S3 and its semantic gate pass.
