# Private-root development increment — incomplete security gate

The development runner now rejects caller-selected run roots before creating or changing them unless the literal path is a direct `/tmp/a7cp01-run.*` directory, owned by the executor, mode 0700 and empty. Toolchain roots must also be literal, owned, mode 0700 direct `/tmp/a7cp01...` directories. Unsafe supplied aliases are not resolved into accepted locations. The runner returns failure if either the namespace wrapper or pytest fails. Synthetic ACL files are now mode 0600.

The root validation probes use disposable synthetic directories only; they exercise traversal, permissions, pre-existing content and symlinks, and verify rejection of `/tmp` at the actual development runner entry. An initial focused run failed because the temporary-directory generator can emit underscores while the proposed name regex omitted them; the regex was corrected and the subsequent two focused probes passed. No protected path was used as a destructive target.

This is **not** the full A7-F03/A7-F04 gate: assignment identity, race-resistant path handling, full toolchain validation, process and listener attribution, reachability controls, logging/postcondition propagation, mandatory result completeness and final publication screening remain outstanding. Authoritative mode is still disabled. No broker was run for these focused probes.
