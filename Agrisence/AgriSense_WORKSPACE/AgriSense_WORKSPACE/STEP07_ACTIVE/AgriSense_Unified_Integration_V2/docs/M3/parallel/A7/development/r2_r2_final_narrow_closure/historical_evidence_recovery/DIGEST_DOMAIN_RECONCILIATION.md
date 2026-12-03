# Runtime digest-domain reconciliation (assignment §9)

All four Central-listed values were re-measured in this session against the surviving published
artifacts. **They do not match, they must not be expected to match, and none of the differences is
evidence of runtime corruption.**

## 1. The four values, re-measured

| Label | Value | Re-measured this session |
|---|---|---|
| `REPORTED_ORIGINAL_DOMAIN_A` | `be5ad9be426c932bfb83de4f7403489532833788d51f84054211fc9ddb4eecdc` | recorded in `runtime_pre.txt` and `runtime_post.txt` (both identical) |
| `PUBLISHED_IDENTITY_JSON_SHA256` | `9f21dd5208bda8c73682ebbdfec61e42814c5b980571e287d102fe5903a84be7` | **confirmed exactly** on `corrective_execution/runtime_identity.json` |
| `REPORTED_ORIGINAL_DOMAIN_B` | `6129aa769b2c791f9c03e9535756315421a9160ae3a83ee12174d31f00fd8514` | recorded in `runtime_pre.txt` and `runtime_post.txt` (both identical) |
| `PUBLISHED_INVENTORY_SHA256` | `10ea039af803885bd1626d6684c0f6e916244d5c821900802dcdd7cc60637848` | **confirmed exactly** on `corrective_execution/domain_b_inventory.txt` |

## 2. Why Domain A and the published identity hash differ

They are different byte domains:

```
DOMAIN_A (recorded)      sha256 of the UNSANITIZED runtime_identity.json written under the runtime
                         root, i.e. a file whose "assigned_root" and several embedded paths contain
                         the literal /tmp/a7r2r1-rt.<random> root.
PUBLISHED IDENTITY       sha256 of the SANITIZED derivative, in which every occurrence of that root
                         was replaced by the literal placeholder <runtime_root>.
```

Verified by test, not assumed: the published derivative contains `<runtime_root>`, and substituting
the original root back into it yields `91c684960f675dd6a7c42ed320934bc0fb904cdabaa4deb3f396aeafe87ff13f`,
which is **not** `be5ad9be…`. The original and the derivative therefore differ by more than that one
literal substitution — the original also embedded values this checkpoint cannot recover (the
per-run path appeared inside the toolchain manifest fragment and other nested fields).

```
ORIGINAL_DIGEST                 be5ad9be426c932bfb83de4f7403489532833788d51f84054211fc9ddb4eecdc
PUBLISHED_DERIVATIVE_DIGEST     9f21dd5208bda8c73682ebbdfec61e42814c5b980571e287d102fe5903a84be7
TRANSFORMATION                  absolute runtime-root paths -> <runtime_root> placeholder, plus
                                removal of values unsuitable for publication
ORIGINAL_MEASUREMENT_TIME       2026-12-03T16:49:14Z (pre) and 2026-12-03T16:49:26Z (post)
REPRODUCIBILITY                 NOT INDEPENDENTLY RECOMPUTABLE — the unsanitized preimage is gone
```

**Disposition:** `HISTORICAL_DOMAIN_A_DISPOSITION = DISTINCT_DOMAIN_NOT_CORRUPTION_NOT_RECOMPUTABLE`.
The pre/post equality of `be5ad9be…` remains a valid, if second-hand, observation that the unsanitized
identity file was byte-stable across the execution window.

## 3. Why Domain B and the published inventory differ

The recorded Domain B was produced by an inline POSIX pipeline:

```
find toolchain plugin pylib -type f -print0 | sort -z | xargs -0 sha256sum | sha256sum
```

That pipeline **silently omits symlinks** (`-type f`). The Mosquitto build installs two:

```
libmosquitto.so   -> libmosquitto.so.1
libmosquittopp.so -> libmosquittopp.so.1
```

The published complete inventory (`domain_b_inventory.txt`) is a **symlink-explicit** inventory:
`671 FILE` lines plus `2 SYMLINK` lines = `673` entries, with link targets recorded as text. It is
byte-identical whether measured with an absolute or a placeholder root, because symlink targets in
that tree are relative.

Measured consequence:

```
DOMAIN_B (find -type f, symlinks dropped)     6129aa76…   pre == post, toolchain-stable
PUBLISHED INVENTORY (673 entries, links kept) 10ea039a…
```

These are **different measurement domains**, exactly as Central flagged. Neither is wrong.

```
HISTORICAL_DOMAIN_B_DISPOSITION = DISTINCT_DOMAIN_BY_SYMLINK_TREATMENT, ORIGINAL_PREIMAGE UNAVAILABLE
```

An earlier draft of the previous checkpoint described `10ea039a…` as a "stable pre/post inventory".
**That wording is withdrawn here.** The only pre/post stability actually measured is the `6129aa76…`
pipeline value; `10ea039a…` was computed once, after execution, to give publication a
symlink-complete artifact.

## 4. Domain C — the one domain that is independently verifiable

`domain_c_openssl` and `domain_c_mosquitto` are plain `sha256sum` over the two downloaded archives and
match the provisioner's pinned constants exactly:

```
openssl-3.0.22            3ece7b957a36cdbbe4dde080d96efe099dc46287bdb586687f277e4f20444c52
mosquitto-v2.0.23         8edc7c2a7e71637795bb697367de08e9d7d00e21f7550adb983859428dafdf42
```

The archive bytes are gone, so this is agreement between a recorded measurement and a pinned
constant — strong corroboration, not independent byte-level verification.

## 5. The `KeyError: 'RT_PYLIB'` qualification failure, reconciled honestly

The published `corrective_execution/qualification.txt` contains, verbatim at line 26-29:

```
=== package inventory (complete)
Traceback (most recent call last):
  File "<stdin>", line 12, in <module>
  File "<frozen os>", line 679, in __getitem__
KeyError: 'RT_PYLIB'
```

Truthful account of scope:

* The **failure is confined to one inventory subcommand.** That subcommand read
  `os.environ["RT_PYLIB"]`, but the harness had exported the variable as `A7_PYLIB`. The result was a
  `KeyError` raised *before any inventory was printed*, so that subcommand produced **no output at all**.
* The **subsequent corrected listing is a different, successful run.** The follow-up invocation passed
  `RT_PYLIB` explicitly, and it produced the real record: 12 distribution records
  (`attrs, iniconfig, jsonschema, jsonschema_specifications, packaging, paho_mqtt, pluggy, pytest,
  referencing, rfc8785, rpds_py, typing_extensions`), the four declared pins at their expected
  versions, and import locations inside `<pylib>`.
* **No inventory result in that file came from the failed subcommand**, and no partial output from it
  was presented as complete. The failure line was left in place rather than deleted.

```
HISTORICAL_RT_PYLIB_FAILURE_DISPOSITION =
  SCOPED_TOOLING_DEFECT (wrong env var name), ZERO_INVENTORY_OUTPUT_LOST,
  SUBSEQUENT_LISTING UNAFFECTED AND COMPLETE, FAILURE PRESERVED VERBATIM
```

Corollary, stated because it would be easy to overclaim: the surviving record proves the *contents*
of the private `pylib`, not a fully locked transitive environment. Four direct pins plus nine
transitive distributions is an inventory, not a lockfile, and Central's requirement not to conflate
them is upheld.

## 6. What this checkpoint does going forward

The new runtime (if one is constructed) will publish, for each domain, before execution:

```
DOMAIN_ID, EXACT_INPUT_DEFINITION, ACTUAL_MEASUREMENT_COMMAND, SERIALIZATION_METHOD,
ORDERING_RULE, SYMLINK_TREATMENT, ORIGINAL_PREIMAGE_OR_ATTRIBUTABLE_DERIVATIVE,
ACTUAL_PRE_EXECUTION_DIGEST, ACTUAL_POST_EXECUTION_DIGEST
```

with pre and post measured by the **same** explicit command, and with a sanitized-domain digest
published alongside the sanitized artifact so that the derivative identity is itself attributable.
