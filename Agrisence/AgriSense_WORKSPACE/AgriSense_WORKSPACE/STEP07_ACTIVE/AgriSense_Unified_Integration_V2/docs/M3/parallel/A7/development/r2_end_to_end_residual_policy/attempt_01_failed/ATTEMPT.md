# R2 focused attempt 01 — failed, preserved

Execution identity: candidate `52d6d63eabf0afadb083038cda0816fe3d08bf9b`, tree
`c9b7b18b366442921448e567c3b996b4f82c2d6c`, parent `27b8ab869c1c140bf8cf781e9de92a98149fa199`,
clean worktree (`repo_pre.txt`). Runtime `/tmp/a7cp01-r2rt.e8J3eTqZ`, private run root
`/tmp/a7cp01-run.tt3efbkF`, isolated `unshare -Urn` namespace.

Result: pytest exit 1, wrapper exit 1, 16 passed / 4 failed / 20 controls collected
(16 PASS, 3 FAIL, 1 ERROR in `controls.json`). Nothing was rerun to produce this record.

Four genuine discrepancies were observed, and each is a real finding rather than a
transport success:

1. `A7-R2-B:matrix` raised `KeyError: 'EXPECTED_BOOT_CONTEXT'`. The derived matrix returns
   `REQUIRED_BOOT_CONTEXT`; the control's export list referenced a field that does not exist.
   Control-authoring defect, not a policy observation.
2. `A7-R2-D:identity` sent node A's payload from node B's authenticated session on node B's
   **own** authorized topic. Because the payload named node A, the honest expectation is a
   cross-node tenant mismatch; the observation was `trusted_context.accepted` because the
   source topic bound to node B and the payload's node claim was still node A — the test's
   chosen transport made the case ambiguous and the assertion was wrong, not the boundary.
3. `A7-R2-D:lifecycle` asserted a stale binding revision by sending revision 3 while the
   accepted synthetic registry's baseline revision *is* 3, so the message was current and was
   correctly admitted. The control had no advance step.
4. `A7-R2-E` asserted the subscriber-visible MQTT retain flag was true. The adapter rebuilds the
   message in the trusted namespace, so subscribers see `retain=false` while the
   broker-derived envelope carries `broker_retain=true`. The retain policy itself was enforced:
   observe `A7-R2-E`'s journal record with stage `trusted_context.transport_policy_retain`.
   The assertion pointed at the wrong field.

Passing controls in this attempt: `A7-R2-B:live` (all applicable canonical vectors),
`A7-R2-A`, `A7-R2-C`, `A7-R2-F`, and all nine accepted R1 TLS controls plus three
supported-profile controls. They are not attributed to the corrected candidate.
