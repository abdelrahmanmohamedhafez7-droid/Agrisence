# A7 Gate 1 — connected acceptance gate

Checkpoint `A7_GATE_1_CONNECTED_ACCEPTANCE_GATE`. First dispatch of this checkpoint; not a restart of
the previous publication. Scope was Gates A–E only, plus the directly required corrections.

Entry identity was verified before any modification: `7fca90d0` / tree `51935d8a` / parent `29be3e0d`,
matching Central's fixed entry authority exactly. It was not adopted dynamically — the remote was
fetched and matched.

## Runtime survival and recovery

Measured, not assumed. The prior working clone `/home/user/a7gc` was **gone**, and the host-only
Python dependencies were **gone** (`pytest` absent). What survived was the checkout at
`/home/user/Agrisence`, but its local branch pointed at the immutable baseline `d57dfd05`, not the
entry head, with 87 untracked A7 files.

Those 87 files were compared byte-for-byte against the published tree: **80 identical, 7 different**.
In all seven the surviving copy was *older and smaller* (for example `test_04_tls.py` 128 lines locally
versus 234 published, and the local copy has no `_diagnostic_attribution` at all). They were stale
leftovers, not unique work. They were archived with a SHA-256 listing before being superseded, then
the checkout was fast-forwarded to the entry head. No destructive cleanup was used on anything that
could not be shown redundant.

Host-only dependencies were restored into a private `PYTHONPATH` directory at the pinned versions
(pytest 8.3.4, paho-mqtt 2.1.0, jsonschema 4.23.0, rfc8785 0.1.4). No qualified runtime was
reconstructed: OpenSSL remains 3.0.20 (not 3.0.22) and mosquitto is absent, so no live TLS or
transport verification was run or claimed.

## Gate A — TLS attribution, actually enforced

The consuming rule did not enforce the attribution fields the emitter produced, and two of those
fields were not evidence of what they claimed:

- **`connection_identity` was a description.** Any connection satisfied it. It is now the attempt's
  own client identity, which is unique per attempt and is what the broker's log line records. The
  human-readable description is published separately and is explicitly not the identity.
- **The window end was arithmetic.** `mark + len("".join(lines))` is the length of the matched text
  concatenated — not where anything ends in the log, because `log_lines` matches *within* lines, so
  the returned text is never a byte-for-byte slice. The window is now the measured character offsets
  of the actual matches (`infra.log_matches`), with each line's offset published so the window has an
  interior rather than merely spanning.

The verifier now enforces listener identity and index, broker identity, connection identity, a
measured and internally consistent window that actually contains the recorded offsets, an exact line
count, and negative admission. Required-versus-forbidden diagnostics are still discriminated by
content.

Each refusal is reported under the predicate it refused on, so a mutation is provably refused for the
thing it changed. The previous `OUTSIDE_OBSERVATION_WINDOW` control deleted the required diagnostic
text, so it demonstrated *content* refusal; it now keeps valid text and moves only the window.

Measured through the real verifier: 3 accepted, 18 refused, each naming its own predicate.

Qualified-live limitation: correlating a diagnostic with a specific connection under overlapping
exchanges requires a running broker. The measurement interface exists and is calibrated against
recorded offsets; its live calibration belongs to the later authorized campaign and is not claimed.

## Gate B — the expiry authority, connected

The helper existed and its own tests passed, but the normal verifier still did `if not corrected:`,
so any truthy value satisfied a causal-isolation claim. Worse, the reference was only examined on the
branch that *claimed* causal isolation — a record carrying the bare string `"yes"` was accepted with
no check at all. The helper is now called from the containing consuming path wherever a reference
appears.

Two reference-shape defects were also corrected: the executable node identity is now required rather
than optional, and each evidence object is bound to its own digest instead of one ambiguous
`evidence_digest` compared against two different files.

Measured through the real verifier: 2 accepted, 9 refused, each naming its authority reason.

The historical same-topic experiment remains explicitly non-causal. A valid corrected-authority
reference is evidence about a *different* experiment and never upgrades the confounded one; that is
enforced by refusing the historical causal claim even when the reference resolves.

## Gate C — the genuine emitting test

The previous record carried `candidate_head`, `candidate_tree` and `invocation_id` all `null`, so it
could not satisfy the mandatory execution-identity verifier. The node was executed with all four
identities configured through the existing recorder *before* record creation.

- candidate `f2792c7447e86419b186e6fc92a2056b1856a53d` (the executed candidate)
- run `a7-gatec-g04cases.20261205T112030Z`, invocation `a7-gatec-g04cases-producer-1`

`parameter_case` is `null`, which is correct for a bare node and remains acceptable. The record is
copied unchanged from its run directory; its positive output was not reconstructed, and the earlier
historical record was not patched.

The record passes the full control verifier, and the whole 12-mutation matrix is refused — each for
its own predicate. Both case mutations were retargeted at the fields the rule actually consumes: the
earlier `WRONG_REQUIRED_REFUSAL_REASON` changed `reasons` while the contract reads
`swapped.violations[].code`, making it a no-op that appeared to pass because an unrelated cardinality
problem happened to be present.

The stage mutation does not invent a rejection-stage requirement: this node declares none, so the
mutation attributes a stage that the contract waives.

## Gate D — the actual authorization decision

The previous evidence exercised `r3_cli._verifier_stage`, which is post-selection verification. This
gate drives `r3_cli._authoritative_authorized`, the actual pre-dispatch decision, with an isolated
disposable assignment and record.

**It found a real defect of exactly the kind Central anticipated.** The permitted population was taken
from `assignment.population`, so the assignment was its own authority: a mutated record and a
correspondingly mutated assignment agreed with each other and an entirely unauthorized population was
`AUTHORIZED`. The expected population now comes from `selector_specification` for the reviewed mode —
the same authority dispatch consumes — and both the assignment's and the record's population are
checked against it.

With that corrected, the exact fixture population is authorized in isolation while all six required
cases are refused, plus a record binding another candidate and a missing record. Mode populations are
unchanged at 56 / 99 / 165. Real authoritative dispatch was not run.

## Gate E — evidence verification

The previous mode computed each digest from the committed blob and recorded it, which can only agree
with itself and so cannot detect alteration or substitution. It now compares freshly fetched objects
against a **separately finalized** inventory of full path, byte size and SHA-256 at a fixed boundary,
refusing missing and altered artifacts distinctly.

Final counts are kept in separate domains: **36 unique artifacts, 108 verification operations**
(presence, expected size, expected digest per artifact). These are not interchangeable.

The abbreviated `17f7b8e9` from the previous packet is resolved to its exact object and domain: the
SHA-256 of `g01_final_residual_closure/R04_EVIDENCE_MANIFEST.json`'s own bytes — an *evidence-manifest*
digest, distinct from the control-manifest digest and from Git object identities.

The accepted 56-control witness is conserved rather than repeated. No control carrying a changed rule
is in that population, and replaying the witness records through the current verifier still passes
56/56, so the change does not alter its acceptance behaviour. The m01g negative controls are retained
under their actual identity (candidate `3f7e5727`, tree `1342d34f`) and were not re-attributed.

## Honest failure log

- The first Gate A baseline failed because it omitted control-specific positive observations, and the
  first two predicate-name maps were incomplete. Both were corrected before recording anything.
- The first Gate D baseline failed and every refusal was therefore unattributable; the fixture needed
  the full certifying assignment and the mandatory run artifacts. Refusals from that state would have
  proved nothing.
- The inventory initially reported 38 entries for 36 unique artifacts because two paths were listed
  twice; the duplicates were removed rather than having the count adjusted.
- Two `test_20` failures appeared mid-work and were caused by my own uncommitted edits tripping the
  dirty-source gate, not by a regression; they pass on the committed candidate.

## What this checkpoint does not establish

`A7_FINAL_ACCEPTANCE=CENTRAL_AUTHORITY_ONLY`. Gate 2, Gate 3 and authoritative R4 are not authorized
and were not started. Merge and deployment are not authorized. The m06 Phase A remains
`EXECUTED_NOT_CERTIFIED` with enclosing exit 1, and Phase B remains `ELIGIBLE=false`; nothing here
retroactively changes either.
