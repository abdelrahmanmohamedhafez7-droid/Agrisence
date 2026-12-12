# F04 CP03 — Environment Recovery Record (Gate G0)

**Produced:** at entry to CP03, before any CP03 implementation.
**Purpose:** establish what actually survived, what was reconstructed, and on what evidence
CP03 is allowed to proceed.

---

## 1. Recovery case determination

`RECOVERY_CASE = CASE_C_WITH_SURVIVING_WORKTREE_CONTENT`

The determination was made from evidence, not assumption:

| Observation | Finding |
|---|---|
| Local branch | `arena/803721a2-agrisence` |
| Local HEAD | `a3d19838a21d3171170545d561fcf727a41a894f` — **the branch base, not the entry** |
| Local tree | `2b6bf1563c80b6a903e3032d729acbf7ef87dbe2` |
| Local object DB | **did not contain** `a349807e`, `fb42770e`, `9a51ea3f`, `9c7f7482`, or `2f0e6c54` |
| Reflog | one entry: `branch: Created from a3d19838…` |
| Clone depth | `.git/shallow` present — **shallow clone, depth 1** |
| Worktree | CP02 files present **as untracked files**, not as commits |

So this was not "allocation lost" and not "allocation intact". The **Git object database was
reset to the branch base and the clone was shallow**, while the CP02 working-tree content
survived as untracked files.

### The decisive check

Where CP02 files survived, were they the *published* content or stale local edits?

```
worktree vs published tree, content level:   0 differing, 0 missing
untracked files not in published tree:       cp02-candidate-recovery.bundle (artifact, expected)
```

Every CP02 file in the worktree — all `iot/f04_*.py`, `scripts/f04_broker/*`, the F04 test
modules, and the evidence directories — was **byte-identical to the published tree**. No local
work was lost, and no unpublished local modification existed to preserve or discard.

The one file the index reported as modified, `tests/test_f03_cp03_connected.py`, hashed
`b253d4a0…` both on disk and in the published tree — the "modification" was a **stale index**,
not a content difference.

## 2. Entry identity verification

Fetched the authorized target only, then verified the exact published entry:

| Predicate | Expected | Actual | Verdict |
|---|---|---|---|
| Remote tip | `a349807e1f85bc34b624d0bf5b34d6dfa5cd2010` | `a349807e…` | **MATCH** |
| Tree | `4ac042a84a45fcc65e9eabbd3070c1fd8a7c9b4d` | `4ac042a8…` | **MATCH** |
| Parent | `2f0e6c543f5029f4babca06616f025952e358271` | `2f0e6c54…` | **MATCH** |

`ANCESTRY_VERDICT = LINEAR_DESCENDANT_OF_ENTRY_VERIFIED`
`WORKTREE_STATUS = CONTENT_IDENTICAL_TO_PUBLISHED_TREE`

## 3. Remote reference inventory at entry

```
total refs      41
  refs/heads    26
  refs/pull     14
```

All nine frozen references verified individually and **all MATCH**:

| Ref | Expected | Verdict |
|---|---|---|
| `main` | `d80f903eb4d980c8e21d64447c31fc904f860a86` | MATCH |
| `arena/39adb68d-agrisence` | `41db190a46bd7427c0077035df8d13c0ceb34a22` | MATCH |
| `arena/33eb9825-agrisence` | `73075c2952d1fc4d42a82735e09a883f5443d150` | MATCH |
| `arena/eb780cb6-agrisence` | `2c3c4775ab28e1618abb72a4ef64d7e4c1db76c4` | MATCH |
| `arena/ab4efc72-agrisence` | `40ed0c3f1f4e78f7914dbf7fd4ad4ca44febe2d9` | MATCH |
| `parallel/a5-offline-tooling` | `40e6eb71f4ffa1e720a82bcff31dd6ed13ae07dd` | MATCH |
| `arena/797cdd6a-agrisence` | `0b811b56c9562f3ae88758ce0630d3b4ad4f0a7c` | MATCH |
| `arena/2992a1da-agrisence` (A7) | `e6238be926f1ea35b73d4f76ea0bab2b3039a66e` | MATCH |
| `parallel/a7-secure-transport` | `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d` | MATCH |

`REFERENCE_PRESERVATION = ALL_26_HEADS_PRESENT_ALL_9_FROZEN_MATCH`

## 4. Runtime recovery

### What was missing

**Everything runtime-related.** Not a single component survived:

| Component | State at entry |
|---|---|
| `/home/user/agrisence-a3/runtime` | **absent** |
| Qualified CPython | **absent** |
| Broker venv (paho) | **absent** |
| Mosquitto tree and binary | **absent** |
| Compiled plugin `.so` | **absent** |
| Test PKI | **absent** (regenerated per test by design) |

### What the host provided

Host Python is **3.11.2** with **SQLite 3.40.1** and **zlib 1.2.13** — none of the qualified
identities. The qualified runtime had to be reconstructed from source, not substituted.

### Reconstruction, in dependency order

Each step was driven by a concrete failure, not by a guess:

| # | Step | Why it was needed |
|---|---|---|
| 1 | cJSON 1.7.18 from source | Mosquitto's build needs it |
| 2 | OpenSSL 3.0.20 from source | host had runtime libs but **no dev headers**; also matches the qualified identity exactly |
| 3 | zlib 1.3.1 from source | `ensurepip` failed without it; matches qualified identity |
| 4 | SQLite 3.50.4 from source | `_sqlite3` was not built; matches qualified identity |
| 5 | libffi 3.4.8 — **attempted, not required** | only pandas needs `_ctypes`; pandas is not imported by the code under test |
| 6 | CPython 3.12.12 from source, `--with-openssl=<prefix>` | the qualified interpreter itself |
| 7 | Mosquitto 2.0.23 from source, TLS on | the qualified broker |
| 8 | F04 plugin via the **published** `build_f04_plugin.sh` | reproducible reconstruction from committed source |

Notable dead ends, recorded so they are not repeated:

- OpenSSL `install_sw` installed only programs; `install_dev` was required for headers and libs,
  and it placed them in `lib64`, which had to be consolidated onto `lib` for `-lssl` to resolve.
- `--with-ensurepip` failed (no zlib at that point); pip had to be injected from a wheel.
- pandas and scipy were installed speculatively and **removed** — they are not imported by the
  code under test, and pandas drags in `_ctypes`. No stub or fake module was introduced to
  paper over the missing extension.

### Recovered identities

| Identity | Required | Recovered | Verdict |
|---|---|---|---|
| CPython | 3.12.12 | **3.12.12** | MATCH |
| SQLite | 3.50.4 | **3.50.4** | MATCH |
| OpenSSL | 3.0.20 | **3.0.20** | MATCH |
| zlib | 1.3.1 | **1.3.1** | MATCH |
| Mosquitto | 2.0.23 | **2.0.23** | MATCH |
| Paho MQTT | 2.1.0 | **2.1.0** | MATCH |

The single authoritative check, using the canonical runtime path and the exact measurement the
accepted controls use:

```
$ LD_LIBRARY_PATH=<runtime>/sqlite-install/lib <runtime>/venv/bin/python -c \
    'import platform,sqlite3,ssl,zlib; print(...)'
3.12.12 3.50.4 3.0.20 1.3.1
```

This is what `test_f03_cp03_entry.py::test_A06_runtime_identity_is_the_qualified_one` asserts,
and it now **passes** rather than skipping.

### Broker plugin

Rebuilt from the published source and published build script. The resulting `.so` differs in
**bytes** from the CP02 artifact (`a42d9dc2…` vs `7b2ecec4…`) because the build embeds the
mosquitto library path in its RPATH and the binary layout depends on the build location.
Byte-identity of a compiled artifact is not achievable across different prefixes and is not the
property that matters; **behavioural** equivalence is, and it is re-established empirically by
the 13 T controls passing against the rebuilt broker.

## 5. Two environment defects found and fixed

These were not runtime components but **checkout state**, and both caused skips that would have
silently under-reproduced the historical populations:

### 5.1 Shallow clone

`.git/shallow` was present with depth 1. One F03 control
(`test_A06_accepted_f02c_source_is_unchanged`) verifies a source file against an accepted commit
and **skips** when that commit is unreachable. Under a shallow clone it would have skipped —
a "no skips" requirement quietly violated by checkout state.

Fixed with `git fetch --unshallow` (history now **578 commits**). The control now runs and
**passes**: accepted blob `bd49046c…` equals current blob `bd49046c…`.

### 5.2 Duplicate directory name

`…/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/…` — the inner directory is `Agrisence`,
not `Agrisense`. Several shell commands failed on this. Recorded because the near-miss is a
foot-gun in every later command.

## 6. Verified populations after recovery

All five historical populations were re-executed in the recovered environment:

| Population | Nodes | Result |
|---|---|---|
| F04 isolated | 153 | **153 passed** |
| F04 broker-dependent | 53 | **53 passed** |
| F02 assigned-store | 53 | **53 passed** |
| F03 | 225 | **225 passed** |
| F01 | 382 | **382 passed** |
| **total** | **866** | **866 passed, 0 failed, 0 skipped** |

The default repository database did **not** appear in any run:
`data/agrisense_state.sqlite3` absent after every population, with assigned paths used where the
application imports.

`QUALIFIED_RUNTIME_VERDICT = RECONSTRUCTED_AND_VERIFIED_BY_ACCEPTED_CONTROL`
`BROKER_RUNTIME_VERDICT = RECONSTRUCTED_FROM_PUBLISHED_SOURCE_BEHAVIOURALLY_VERIFIED`

## 7. What this record does and does not claim

**Claims:** the runtime and broker stack were reconstructed from committed sources to the
qualified version identities; the accepted A06 control verifies the interpreter rather than
skipping; the 866-node historical baseline reproduces with zero skips in this environment.

**Does not claim:**

- Byte-identity of the compiled plugin to the CP02 artifact (see §4).
- That the full 123-entry dependency freeze was reproduced. The freeze is retained as the
  canonical record; only the subset actually imported by the code under test was installed, and
  the heavy scientific stack (torch, TensorFlow, CUDA packages) was **not** installed because no
  CP03 control imports it. This is a bounded substitution and is stated rather than implied.
- Clean-host portability. `RT02` remains open and untouched by this recovery.
