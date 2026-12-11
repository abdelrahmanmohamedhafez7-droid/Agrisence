# R2-R2 focused attempt 03 — failed, preserved

Candidate `ef629ca351ea50fd71beff35d49f30b8feb92b43`, tree `fbc477c7ef9229720233736f019c7717dc58fce2`.

Result: pytest exit 1 — 4 collected, **2 passed**, 2 failed, 10.23 s.

Passes: `A7-R2R2-G06` (camera ACL, second live requirement) and `A7-R2R2-G04` (temporal attribution).

## Defect 1: two experiments shared one broker directory (substantive, and it destroyed evidence)

`A7-R2R2-G03C` still could not read the retained value. The broker log explains why: it contains
**only the camera experiment**. Both tests called `_broker()`, which builds the selected profile named
`envelope_supported_tls`, and `Broker.__init__` derives its directory from the run root —
`root.dir("brokers", spec.name)`. With one session run root, the second start reused the same
`brokers/envelope_supported_tls` directory and `write_conf()` **truncated the first experiment's
broker.log**. The expiry experiment's broker evidence was therefore destroyed by the camera test that
ran after it, and the two experiments were never independent.

This is exactly the "preserve raw journals" concern Central raised, so it is fixed structurally
rather than by adding a log suffix: each experiment now gets its own run-root subtree
(`subjects/<name>/`) with its own PKI, password file, ACL, broker directory and receiver journals.
The finite supported profile is unchanged — same profile name, listener form, plugin, trusted prefix.
Isolation is now real, not merely intended.

## Defect 2: the new observation displaced the historical one

`A7-R2R2-G02` asserted that a historical `A7-R2-B:live` record for each camera-denied vector was
present. It was not: for these six vectors the *only* prior observation is
`A7-R2R1-G01b` (the accepted main-principal active-observer denials), not `A7-R2-B:live`. The
assertion encoded a wrong assumption about which accepted experiment covered those vectors.

Corrected assertion: a prior observation must survive alongside the new one with a candidate
attribution that is **not** this candidate, and must come from one of the three accepted sources.
That is the property that matters — the new record must not overwrite or relabel the old one.

No assertion was relaxed to make a value pass; the replacement assertion is stricter about
attribution (it rejects any prior record attributed to this candidate) and indifferent to which of
the three accepted experiments produced it.

No policy assertion was weakened and no accepted experiment was repeated. The environment survived;
no reconstruction allowance was consumed.
