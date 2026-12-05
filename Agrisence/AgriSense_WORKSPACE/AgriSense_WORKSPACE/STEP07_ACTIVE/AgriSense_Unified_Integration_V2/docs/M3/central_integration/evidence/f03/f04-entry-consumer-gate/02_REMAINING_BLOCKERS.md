# Remaining blockers and the bound of this gate

## No dependency blocked closure

Every predicate in P1/P2/P3 was closable inside F03's own modules. No protected service
change was required: `services/`, `iot/f01*`, `iot/f02*` and GreenhouseStore are untouched, and
no blocker of the form "cannot be supported without a protected service change" was
encountered.

## PENDING, not defects

1. **Qualified runtime — ABSENT.** No reconstruction or download was attempted, per the
   assignment. All results are from CPython 3.11.2 / SQLite 3.40.1. The A06 runtime control
   SKIPPED by design and is reported as a skip, never relabelled a pass. A06 must PASS on the
   qualified runtime before applicable reuse.
2. **Full exact-candidate affected-population regression — DEFERRED** to the qualified
   environment. Deferred, not waived.
3. **Full connected lifecycle — PENDING.** This gate bounds the consumer predicates only.
4. **F04 — NOT AUTHORIZED.** Central retains actual F04 authorization. No transport was
   implemented.
5. **Cross-store atomicity — NOT CLAIMED.** The local linkage is atomic within the ledger; the
   service and the ledger are two stores and no cross-store transaction is asserted.

## Explicit non-claims

- No protection against privileged or non-cooperating writers (honest cooperating-writer model).
- Cancellation does not return uncertain volume to available budget.
- No physical delivery inferred from uncertain volume.
- No timer, no periodic reaper, no deletion, no widened budget.
- `RUNTIME_AUTHORITY_MISMATCH` and `DOMAIN_OUTCOME_UNKNOWN` remain non-retryable.
- A safe unresolved disposition remains a legitimate final disposition.

## Historical conservation

- The **215-node** measured F03 baseline is preserved as historical measured evidence; it is
  not restated as a new run of changed source. Historical JUnit files were not modified.
- The **785** dependency result, **192** F02-C and **161** domain results are historical and
  were not re-derived. The 785 dependency subset WAS re-executed here for regression and
  passed 785.
- The earlier **2/8** mutation finding and the **15/16** inventory finding, and their
  corrections, are preserved as history and are not rewritten.
- The broader repository collection is **not** claimed clean. Its pre-existing collection
  errors are not claimed to be proven pre-existing.
