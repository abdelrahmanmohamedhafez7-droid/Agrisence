# AgriSense Embedded Handoff v0.1.0

1. Read [the master guide](AgriSense_Embedded_Team_Implementation_Guide.md), not the historical checkpoint chronology.
2. Run [standalone integrity verification](TEAM_VERIFICATION_AND_RECOVERY_GUIDE.md) using Python stdlib; outputs belong outside this directory.
3. Assign [T00–T11 roadmap](TEAM_IMPLEMENTATION_ROADMAP.md) roles; do not invent unresolved hardware/protocol values.
4. Review [open decisions](OPEN_DECISIONS_REGISTER.json) and [qualification gates](QUALIFICATION_GATES.json).
5. Return the [team evidence package](team_delivery/TEAM_RETURN_GUIDE.md).

This is a practical development handoff, not firmware, an electrical wiring instruction, or permission to connect/flash/energize. Accepted supporting files are verbatim; source-to-package mapping resolves their original paths. Historical research remains in the official P4 repository. Default scripts are integrity/packaging only, never real I/O. Required complete-package bundle availability and actual Git provenance recovery and repository-based F01 tests are distinct from standalone integrity.

Check `PACKAGE_VERSION.json`: COMPLETE includes the exact provenance bundle and descriptor; explicitly requested DEGRADED_PATH_A_ONLY packages omit historical recovery and have a distinct release name. See [recovery instructions](TEAM_VERIFICATION_AND_RECOVERY_GUIDE.md). PATH A is integrity only; PATH B requires actual Git and the exact BASE prerequisite.
