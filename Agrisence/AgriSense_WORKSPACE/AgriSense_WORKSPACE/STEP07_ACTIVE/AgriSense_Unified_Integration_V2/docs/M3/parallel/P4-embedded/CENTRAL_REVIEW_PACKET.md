# Independent P4 Central review — R3 partial checkpoint

Verdict: PARTIAL_RECOVERABLE_CHECKPOINT. Not a complete CP01 candidate.
Entry publication `34d01675efeff6078541c9c1e0a26c6f147da906` independently verified;
no synchronization required. R3-E routing closed with qualification. R3-A/B/C/D
retain essential unread source/per-entry boundaries; exact ledger and evidence
are under `evidence/CP01_R3_*`. Seven new bounded host checks, no R2/A4 rerun.
No native/device/physical qualification or G03/G04/F05 implementation claimed.
No push performed; publication belongs to independent P4 Central. CP02 prohibited.
Patch/tree reproduction and hashes are in the external R3 export receipt.

Observed concurrent remote movement: P1 runtime-recovery changed from `249cd4a698a706a62ee83fa8f823cf4054ac2a93` to `c61b481dfd6c38845c5317644c9b7785c7fda80d`. No Arena push was performed. All 25 historical protected refs and P4 publication stayed unchanged. This does not replace immutable BASE or require lane escalation.

## R4 recoverable checkpoint — authoritative current addendum

Verdict: `P4_CP01_R4_PARTIAL_RECOVERABLE_CHECKPOINT`. R4 entry passed against
published `dff2040d1ecea1bd6fc268325dc5c5875a872f2b` (identical local entry tree).
R4-01/R3-B is closed **as a census with documented qualifications**, not an assertion
of implementation correctness. See `evidence/CP01_R4_B_SOURCE_REVIEW.md`, paired
JSON and `CP01_R4_CLOSURE_LEDGER.json`. Four new bounded composition probes passed;
617 R2 tests, seven unique R3 checks and A4 108/69/9 remain preserved, not rerun.
Content-only outbound framing, version projection, inbound evidence/vocabulary and
receipt routing/provenance seams are documented; no production fixes were authorized.

R4-02/R3-C remains OPEN: ProfileAuthority 297 onward attempted combined display
truncated; do not count it as full signoff. Re-read bounded ranges, then full remaining
sensor math/F02-C projection/current-read/contracts, feature compatibility R1–R5,
validator tail and actual climate/typed consumers. R4-03/R3-D and R4-04/R3-A remain
OPEN at their exact R3 ledger boundaries and must follow C, in that order. R3-E stays
qualified closed. Totals: two qualified closed, three open, zero blocked. No unread
mandatory source has been relabelled as future G03/G04/F05 debt. Preserve R1–R3 evidence.
CP01 remains unaccepted; independent P4 Central review/publication only. No CP02,
remote push, PR, merge, deployment, physical action or A7 campaign is authorized.
