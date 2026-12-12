# CP03 Batch 3 — partial-failure semantics

`PHASE_COMPLETED=false`, `CENTRAL_ENGINEERING_ACCEPTED=false`

**Entry HEAD** `35d6b3f149594e504162afd2fc88c3f493aefedd`

---

## 1. The reconciliation worker, and its three hard limits

`DomainReconciliationCoordinator.resume_domain_reconciliation()` resumes **domain
reconciliation only**, driven by the durable receipt payload from the inbox:

* it **never transmits** — no outbox row is read, claimed or sent;
* it **never marks anything retry-eligible** — the outbox's own state is untouched;
* it is driven by the **durable payload**, not a caller's re-description after a restart,
  so a restart cannot change what the device said.

Replays are idempotent because the reconciliation event id is derived per
`(command, receipt kind)`.

## 2. The scenarios Central named, and what each asserts

| # | Scenario | What is asserted |
|---|---|---|
| R6 | crash after **possible transmission** | `outcome='possibly_sent'`, `retry_eligible=False`, the durable outbox row stays `CLAIMED`, and the domain did **not** advance |
| R7 | crash after **admitted receipt, before domain reconciliation** | the receipt is durable and the domain is un-advanced; a fresh coordinator resumes and reaches `confirmed`; outbox row count and state are **unchanged** by the resume |
| R8 | **repeated** post-restart reconciliation | three passes produce exactly one `confirm` event and no version bump after the first |
| R9 | **authority revoked** after a possible send | the uncertain attempt is never claimable again and stays `CLAIMED` |

R6 and R9 deliberately assert that a possibly-sent command is **not** made retryable by
the existence of a reconciliation worker, and that revocation is not treated as evidence
that nothing was transmitted.

## 3. A new failure mode found by R8, and how it is reported

The first version of the pump reconciler applied the run to its full measured interval.
For an operation authorized for 85.7 s, a 120 s measured span is a **flow fault** — and
the pump service correctly failed the operation. The coordinator now checks the
operation's own immutable `authorized_runtime_s` before applying the cycle:

* `measured > authorized` → the operation is failed on the service's own terms, with
  `axis='measured_run_exceeded_authorization'`, and both the measured interval and the
  authorized runtime are reported;
* the duration is **never truncated to fit** the authorization, because a truncated run
  records a run that did not happen.

## 4. Two harness errors corrected (not product defects)

* a runtime **closes** its transport, so R7's second phase uses its own transport and
  shares only the durable ledger — the connection was never the state under test;
* the F02 receipt-admission boundary needs the executor, so the "no domain hook" gateway
  in R7 keeps it. Without it every receipt is refused `f02_authority_unavailable` and
  the test would have been measuring the wrong thing.

A third was a genuine reader defect fixed in the product: the inbox stores the device
instant as `observed_at_utc`, and reading `observed_at` made every resumed
reconciliation report `no_measured_interval` — an honest refusal for the wrong reason.

## 5. Results

`tests/test_f04_domain_reconciliation.py` — **10 passed** in 308.62 s (R1–R9, both
window lanes parametrized).
