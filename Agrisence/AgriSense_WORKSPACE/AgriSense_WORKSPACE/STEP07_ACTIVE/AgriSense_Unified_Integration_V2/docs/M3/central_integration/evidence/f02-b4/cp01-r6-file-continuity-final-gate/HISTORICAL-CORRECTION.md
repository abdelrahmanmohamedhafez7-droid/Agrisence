# Historical correction: page count is not identity

**Additive. The R4 and R5 records are preserved unchanged.**

## What R5 claimed

> successfully committed pages are only ever appended

and, on that basis, treated a page-count shrink as proof that the assigned database
had been replaced.

## Why it is wrong

The claim is not a SQLite invariant. Legitimate operations rewrite the file in
place and can reduce it:

| Source | SQLite | Initial pages | After delete + VACUUM | quick_check | inode |
| --- | --- | --- | --- | --- | --- |
| Central | 3.46.1 | 92 | 2 | ok | same file |
| This checkpoint | **3.50.4** | 11 | 2 | ok | **23043 → 23043** |

Reproduced on the project's own qualified runtime, not accepted from Central's
version.

The converse also fails: a replacement database can be equal to or larger than the
original, so a non-shrink proves nothing either. R6's
`DELETE_RECREATE_EQUAL_OR_LARGER_DATABASE` control installs a valid 9000-row
database and is refused on **identity**, not on size.

## Consequences recorded

1. The R5 monotonicity rule is removed from the certification path. Page count and
   size are retained as **content diagnostics** in the evidence, where they are
   useful and where they cannot decide continuity.

2. No arbitrary size threshold replaces it. Central explicitly prohibited that, and
   it would have the same defect with a different constant.

3. The R5 control `delete_recreate_smaller` that *passed* was passing for the wrong
   reason under the wrong rule; in R6 the same shape is refused on
   `ASSIGNED_DB_REPLACED_AFTER_WORKLOAD`.

4. R5's `ASSIGNED_DB_PAGES_SHRANK` is gone. Its removal is why the legitimate
   VACUUM control (74 → 38 pages) now passes where R5 would have refused a healthy
   file.

## The wider limitation

The R1–R5 path-identity attestation proved which path the store would use. It did
not prove that the database at that path was still the workload's object. R5 tried
to close that gap with page count and did not succeed; R6 closes it with a retained
descriptor.

Recording this does **not** reopen accepted historical stages. Every R6 population
figure is a fresh execution, and the earlier accepted results stand as what they
were: valid for the instrument they used.

## What is still not claimed

File identity does not establish row-by-row conservation, and `quick_check` does not
either. The separate B4 transaction, COMMIT-refusal and distinct-process restart
controls carry those obligations, and they are unmodified.
