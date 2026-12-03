# Corrective focused attempt 01 — failed, preserved

Candidate `5cd9312dbfa79743b5ffc89811baabe212582821`, tree `aca3c00d577a532eada7fff3e557ce6a14dd0f60`,
parent `ec40f678f59d83355daeaeedef7867e540249a71`; worktree clean before and after.
Run root `<run_root>`, private netns, runtime reconstructed once (Domains A/B/C frozen pre-execution).

Result: pytest exit 1 — 4 passed / 5 failed.

**Genuine substantive results obtained in this attempt (not carried forward as passes):**

* `A7-R2R1-G01` PASSED — the three unparsable canonical vectors were delivered byte-for-byte and
  actually rejected by the boundary. This is the correction Central demanded, established live.
* `A7-R2R1-G01b` PASSED — 12 ACL denials with an active validated observer and proven liveness.
* `A7-R2R1-G03B` PASSED — retention lifecycle with exact payload attribution.
* `A7-R2R1-G03C` PASSED — expiry disposition.

**Defects (all mine, none weakening a policy expectation):**

1. `A7-R2R1-G03A` — `_wait_occurrence(..., counter["n"])` used one global counter per test
   instead of an index *per payload digest*. Each of these messages has a unique digest, so the
   second send asked for occurrence 1 of bytes that had only been delivered once. The journal shows
   both messages were in fact delivered and decided correctly (`accepted`, then
   `session_binding`). Control-authoring bug.
2. `A7-R2R1-G04`, `G04b`, `G04c`, `G02` — `TypeError: 'tuple' object is not callable`:
   `F01Authorities.vectors` is a *tuple attribute*, not a method. Four controls and the evidence
   emitter never reached their assertions.
