# Publication incident and restoration — CP02

Recorded because a concealment would be worse than the incident. Both defects below
were detected by verification, and both were repaired. Neither affected repository
content, frozen sources, or any other ref.

---

## Incident 1 — wrong ref target on a push (repaired)

**What happened.** The CP02 packet commit `a4a8162` was pushed with the destination
spelled `arena/b7904c38-agrisense` — the **forbidden duplicate** ref — instead of the
authorized `arena/b7904c38-agrisence`.

**Effect.** The duplicate ref moved from its recorded value
`91ff1cf386e38d273f0c7384ac6c4472c480eabb` to `a4a816241b57520cb152507e37d00e35122745b0`.
The authorized ref was still at `16e0c7ff…` (the CP02 candidate) and was correct.

**Repair.**

1. The duplicate ref was restored to exactly its recorded value with a
   compare-and-swap lease against the value it had moved to:

   ```
   git push --force-with-lease="refs/heads/arena/b7904c38-agrisense:a4a8162…" \
            origin 91ff1cf386e38d273f0c7384ac6c4472c480eabb:refs/heads/arena/b7904c38-agrisense
   + a4a8162...91ff1cf  (forced update)
   ```

2. The authorized ref was then advanced by **object id**, not by a typed ref name,
   with a lease pinned to `16e0c7ff…`:

   ```
   git push --force-with-lease="refs/heads/arena/b7904c38-agrisence:16e0c7ff…" \
            origin a4a8162…:refs/heads/arena/b7904c38-agrisence
   16e0c7f..a4a8162
   ```

**Final verified state** (`ls-remote`, after every operation):

```
refs/heads/arena/b7904c38-agrisence   a4a816241b57520cb152507e37d00e35122745b0
refs/heads/arena/b7904c38-agrisense   91ff1cf386e38d273f0c7384ac6c4472c480eabb
```

The duplicate ref is **byte-identical to its recorded value**. Branch spelling was
never normalised. No other ref was touched.

**Root cause.** The two spellings differ by one character and were typed literally in
the push command. The fix used variables and object ids so the destination could not
be mistyped, and pinned both operations with leases.

**Residual risk.** The duplicate ref was briefly non-canonical for the duration of
the wrong push. It has been restored, and this window is disclosed rather than
hidden. No force-push was applied to the authorized ref; its history is a clean
fast-forward from the CP01 entry.

---

## Incident 2 — manifest paths did not resolve (repaired before publication)

**What happened.** The first `MANIFEST.json` recorded paths relative to the backend
directory (`iot/f02c_contracts.py`), but the repository root is several directories
above it. Only `…/Agrisense/AgriSense_WORKSPACE/…`-prefixed paths exist in the tree.

**Effect.** All 16 entries failed to resolve, so the manifest was not independently
checkable. Detected by verifying each `path` with `git cat-file -e HEAD:<path>`
rather than by trusting the generator.

**Repair.** The manifest is generated against `git rev-parse --show-toplevel`, all
paths are repository-root-relative, and the verification step asserts that every path
resolves before publication. Post-fix result: **16/16 paths resolve, 16/16 byte sizes
and SHA-256 match the committed objects.**

---

## What these incidents did not affect

* No source file content changed as a result of either incident.
* Frozen B4 blobs remain `8d42790c…` / `0e5c803f…`.
* The CP01 packet was not modified.
* No protected or unrelated ref was touched.

---

# Additive correction (CP02-R1)

Appended, not substituted. Every sentence above is preserved exactly as published so
that the record of what was believed at the time survives. This section corrects two
claims in it that are not true, and one count that drifted.

**Nothing above has been deleted or rewritten.** Correcting by addition is deliberate:
an incident record that quietly edits itself is worth less than one that shows its own
corrections.

## Correction 1 — "No protected or unrelated ref was touched" is false

The final bullet of *What these incidents did not affect* reads:

> * No protected or unrelated ref was touched.

That is wrong, and Incident 1 in this same document says so. The duplicate ref
`refs/heads/arena/b7904c38-agrisense` **was** touched. It moved
`91ff1cf3… → a4a8162…` and was then restored to `91ff1cf3…`. A protected reference
moved. The bullet contradicts the incident it follows; the incident is correct and the
bullet is retracted.

The related framing — that the CP02 publication sequence *conserved* protected
references — is likewise not a claim this packet makes. What is true is narrower and
should be stated in exactly this form:

* The wrong push moved a protected duplicate ref.
* The movement was detected.
* The ref was restored by compare-and-swap to its recorded value.
* The authorized ref was advanced afterwards by object id.
* The incident window is disclosed rather than hidden.

*Conservation held at the endpoints* (both refs are at their recorded values now,
verified by fresh `ls-remote`: authorized `52c6f818…`, duplicate `91ff1cf3…`). It did
**not** hold continuously throughout the window. A statement of the form "protected
refs were conserved" without that qualification is retracted.

**Standing constraint, reinforced.** After CP02-R1 began: no `--force`, no
`--force-with-lease`, no wildcard destinations, no multiple refspecs. The repair above
used force-with-lease; that was before this constraint and is not a precedent. No
further protected-reference mutation is performed autonomously. If unexpected
protected movement is observed, work stops and it is reported.

## Correction 2 — the `98` figure was not a B4 result

CP02's summary reported `98` and presented it alongside B4. It was a **mixed
aggregate** of a managed-database population plus a B4 population, not the accepted B4
suite and not a node count of it.

The accepted B4 population is **110 nodes**, recorded in
`docs/M3/central_integration/evidence/f02-b4/cp01-r6-file-continuity-final-gate/executions/b4/`.
The CP02-R1 closeout ran that exact eight-module population and compares executed node
ids against the accepted JUnit: **110 passed, 0 missing, 0 extra, node set identical**
(`cp02-r1-finite-closeout/executions/b4-exact.junit.xml`, `nodes.json`).

No aggregate passing count is treated as causal closure anywhere in CP02-R1, and a raw
pytest summary line is not certification.

## Correction 3 — process count

CP02 stated "seven total recorded competing cycle attempts" beside "six competing
processes". Those are different quantities and both were imprecise as written. The
CP02-R1 measurement reports them separately: **9 processes launched, 12 cycle
attempts, 7 durable cycles** (1 process × 3 cycles, 2 one-shot processes, then 6
concurrent processes producing 7 attempts of which 2 completed and 5 were refused).

There is no claim that seven independent processes ran. See
`cp02-r1-finite-closeout/04-SECTION-16-CLOSURE-PACKET.md` (C06).

## Correction 4 — manifest entry count drifted, content did not

Incident 2 above says "16/16 paths resolve". At the time that was a measurement of 16
entries. The published manifest now contains **17** entries: one artifact was added to
the packet after that sentence was written, and the count in the prose was not updated
with it.

The substantive claim — that paths are repository-root-relative and independently
checkable — still holds and was re-verified for this correction:
**17/17 paths resolve via `git cat-file -e HEAD:<path>`, 17/17 sizes and SHA-256
digests match the committed objects.** No entry is wrong; only the count in the prose
is stale.

## What is *not* corrected

* Incidents 1 and 2, their root causes, their repairs and their repairs' verification.
* The endpoint ref values.
* The statement that no source file content changed as a result of either incident.
* Frozen B4 blob identities.
