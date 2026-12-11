# R2-R2 focused attempt 01 — failed, preserved

Candidate `d360c875573651cb8dc7f1bc2fb99cccbe3d1bab`, tree `b7da5ed7979b53f11a6ce7382c1b397c5c58a957`,
parent `c3fbf22e0ad016ff481d6b26093ac0df905bbe6e`. Clean worktree, runtime root `<runtime_root>`.

Result: pytest exit 1 — 4 collected, 4 failed, 0 passed, 2.90 s.

`controls.json` was written and contains two records, `A7-R2R2-G02` and `A7-R2R2-G04`, both in a
non-PASS state: the shared `recorder.control` context manager records the failing control before it
re-raises. The two live controls (`G03C`, `G06`) never opened, because their receiver assignment was
rejected first. The failed-control records are preserved here rather than discarded.

All four failures occur **before any live broker interaction**: the receiver name validation rejects
names outside `r1-[a-z0-9-]+`. My names were `r2r2-expiry`, `r2r2-expiry-late`, `r2r2-camera`.

## Defects (all mine; no policy assertion was touched)

1. `A7-R2R2-G03C` and `A7-R2R2-G06` — `start_supported_receiver` enforces
   `re.fullmatch(r"r1-[a-z0-9-]+", name)`, an accepted harness invariant that must not be weakened.
   My assignments violated it. Renamed to conforming assignments; the invariant is preserved.
2. `A7-R2R2-G02` — for the three structural vectors the assertion required
   `ACTUAL_EXPERIMENTAL_TOPIC`, but `r2r2_matrix.corrective_records` reads the G01 case key
   `observed_topic`; the emitted rows carried `None`. A real mapping bug in my emitter, not a
   cosmetic one: the actual ingress topic is exactly what §10.2 requires to be preserved.
3. `A7-R2R2-G04` — `KeyError: 'command'`. The 54-row canonical inventory legitimately contains
   `command`, but `command` is not among the 51 *selected v3* vectors, so it is absent from the
   matrix by design. Asserting against it conflated the 54-row temporal population with the 51-row
   matrix population.

3 is an assertion error, 2 is an emitter bug, 1 is my misuse of an accepted invariant. None of them
is an environment failure, and none justifies re-running a live experiment to obtain a different
result: no live experiment had started.
