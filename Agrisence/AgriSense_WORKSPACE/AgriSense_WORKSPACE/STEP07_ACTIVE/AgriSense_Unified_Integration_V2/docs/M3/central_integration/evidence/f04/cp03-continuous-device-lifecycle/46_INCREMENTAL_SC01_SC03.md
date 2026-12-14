# Incremental SC01 / SC03 checkpoint — not closure

Entry 45eca19 / tree 18789776. Supplementary Python 3.11.2, Mosquitto
2.0.23, trusted forwarding plugin and test imports survived; no dependencies
were installed and no broker rebuilt. Existing mixed OpenSSL header/library
provenance remains supplementary, not canonical qualification.

SC01 now validates the rebuilt wrapper against deployment recorded on the durable
command and cross-checks the gateway environment, instead of accepting the
message's own deployment as expected deployment. The incremental negative changes
the content's environment and recomputes both stored digests; the normal F01
validator refuses the independent durable expectation. This does not establish
resistance to coordinated changes of all durable authority or database records.
Other issuance identity/session, tamper, and expiry obligations remain open.

SC03 maps F01 `completed` to internal `succeeded` at verdict interpretation,
without rewriting the raw outcome, payload or receipt identity. Only an existing
independent `qualified` classification reaches a reported verdict; device-supplied
`ok` or `good` alone is not independent qualification. This is a narrowly bounded
correction: admission vs actual confirmation, operation-evidence semantics, conflict
policy, version authorization and connected lifecycle remain OPEN. `qualified` here
is not itself proof of physical execution.

`junit-sc01-sc03-incremental.xml`: 13 passed, zero skipped; includes rehashed foreign
deployment refusal, existing tamper refusal, 10 outcome/quality controls and the
existing durable out-of-order test. `junit-sc03-outcome-focused.xml`: 10 passed.
An earlier mistyped pytest node collected no tests and is not a passing receipt.
No full F03/F04 regression or connected-broker SC03 proof is asserted.
