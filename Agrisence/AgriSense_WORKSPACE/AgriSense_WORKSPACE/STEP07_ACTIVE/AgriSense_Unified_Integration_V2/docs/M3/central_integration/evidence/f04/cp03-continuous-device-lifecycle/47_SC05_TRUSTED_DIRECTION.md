# SC05 trusted direction boundary — connected incremental evidence

An authenticated device certificate published a normally F01-v3-validated, complete
DOWN command to its own UP topic. The real loopback broker, trusted forwarding plugin,
publisher verification, and normal MQTT transport were used. The actual connected
control received a direction-specific refusal, rather than a delivery; see
`junit-sc05-direction-connected.xml` (1 passed).

For a causal mutation, `sc05_direction_mutation_plugin.py` removes only the transport
classifier's direction/stream `if` in memory using the original function's AST. It does
not patch F01, publisher validation, trusted forwarding, or files. The same broker test
then fails because the previously refused authenticated command is delivered, as shown
in `junit-sc05-direction-mutation.xml` (one expected failure). The separate runtime
allowlist remains a defense in depth; this mutation tests the actual transport boundary,
not a fabricated router. No physical device or actuation was used.

This closes the connected wrong-direction and causal mutation evidence for SC05, not
the full candidate regression. Source before this test was execution checkpoint
9061da50; the test and receipts are added by the child evidence checkpoint.
