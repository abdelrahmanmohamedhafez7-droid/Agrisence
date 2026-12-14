# D34: receipt-work characterization and OE inventory

The original 12 OE identities were executed on production source of commit
`1d557b4e801f9aa27e99f8290bcbbb38ec7f534a`: OE01/OE05 in
`junit-d34-oe01-oe05.xml` (2 passed), OE02–OE04 and OE06–OE12 in
`junit-d34-oe02-oe12.xml` (10 passed), all without skips. The final executable
is not frozen, so rerun affected nodes when qualifying it. This does not alone
establish v1/v2/v3 compatibility.

A characterization on a synthetic SQLite fixture creates 10,000 historical
commands and 5,000 receipts for a single command. Keyset discovery with limit 10
advances past precisely 10 commands, while `f03_inbox.receipts_for` fetches all
5,000 receipts for that one command. `junit-d34-recovery-characterization-final.xml`
passes the characterization and the existing focused recovery controls; this
is **evidence of an open unbounded-receipt-work limitation, not a bounded-work
pass**. It does not establish starvation freedom for a qualified unfinished item.
First index construction is a separate unbounded initialization cost.

A separate real subprocess opens the actual owned F03 handle, initializes the
scheduling cursor, and exits with `os._exit` while holding the lease. A successor
acquires the OS lock but F03 refuses admission because the ownership record still
says active: `junit-d34-owned-death-control.xml`. This is fail-closed, not
successful process-death recovery or authorization to repin a fingerprint.
Clean owned reopen was tested separately. Unclean reviewed recovery, cursor
loss detection and general multiworker scheduling remain open.

Interim collection: `d34-interim-collected-identities.txt`, 927 identities
across the previous D26 file population plus the recovery cursor file; actual
382 historical strings appear in `d34-interim-historical-map.txt`, none missing.
Identity presence does not establish substantive conservation, full regression,
or resolution of earlier wide failures. This inventory is not the final freeze.
`93_D34_FINITE_OBLIGATION_LEDGER.md` records remaining work; original per-ID
wording for several matrices remains unrecovered, so those rows are explicitly
OPEN rather than fabricated.
