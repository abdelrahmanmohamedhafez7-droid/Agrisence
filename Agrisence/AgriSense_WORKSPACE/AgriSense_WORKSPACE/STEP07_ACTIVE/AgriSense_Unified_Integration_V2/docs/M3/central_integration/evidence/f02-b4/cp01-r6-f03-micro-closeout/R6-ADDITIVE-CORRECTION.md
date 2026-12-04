# Additive correction to the retained R6 record

R6 is retained unmodified. This file adds corrections; it does not rewrite history.

## 1. `content_source: 'retained-descriptor'` was inaccurate

The R6 final attestation reported the content source as the retained descriptor, but
`_content_verdict` opened a fresh `os.open(path, O_RDONLY|O_NOFOLLOW|O_CLOEXEC)` and
read the header from that. The measured bytes and the claimed authority were different
objects, so an attacker who swapped the path between the handshake and the final read
would have had their replacement measured and reported as the retained original.

Now: `descriptor_evidence()` uses `pread`/`fstat` on the descriptor the parent retained
before the workload. The source label is `retained-descriptor-pread`, and it is true.

## 2. `immutable=1` was not a coherent structural view

R6 used `file:...?mode=ro&immutable=1` on the live path. On a database with
uncheckpointed committed WAL frames this view cannot see the data. Measured
(probes/wal_probe.py):

    wal_present:                 true (24752 bytes, writer still open)
    visible_rows_after_copy:     500
    visible_rows_immutable_live: OperationalError: no such table: t

So the structural check could pass while ignoring everything in the WAL — including
the schema. Now: a byte-copy of the database and its sidecars into a private temporary
directory, opened read-write there so any replay happens to the copy. The original main
file and `-wal` were byte-identical afterwards (`main_bytes_identical`, `wal_bytes_identical`).

## 3. The witness descriptor never reached the validator

`witness_fd` was closed before `validate_post_state()` and passed as `None`. The
validator therefore could not use it. Continuity is adjudicated from the retained
parent descriptor, which is why this did not by itself change the verdict — but the
code read as if a witness had been checked, and it had not.

## 4. `attest_application()` created what it was certifying

It called `importlib.import_module('api.app')` and then `store._connect()` — that is,
it initialized an absent database to obtain evidence about that database. Three call
sites did this at the *final* boundary. A missing or deleted database could therefore
be created by the very act of certification.

Now: agreement is captured at the legitimate initialization boundary and only
re-published at the end. `attest_application()` raises `DatabaseIdentityError`.

## 5. R6's MISSING_POST_STATE control was weaker than required

R6 proved child status 3 → enclosing exit 3. The required behaviour is that a child
exiting **0** with no post-state is still refused. F03 demonstrates exactly that:
child_status 0, enclosing exit 5, reason POST_STATE_MISSING.
