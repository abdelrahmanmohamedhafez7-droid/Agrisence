# S06-CP01 — the existing target reached C13

The authorized controller was found **alive** on the original roots at entry and
was not interrupted, duplicated or replaced. It then completed the remaining
stages on its own.

| stage | S05 | S06 |
|---|---|---|
| C01–C07 | PASS | PASS (retained, not rebuilt) |
| C08 | RUNNING | **PASS** (122 locked wheels) |
| C09–C12 | not reached | **PASS** |
| C13 | not reached | **PASS** |

## Verified qualification tuple

| item | value |
|---|---|
| disposition | `COLD_RUNTIME_QUALIFIED` |
| subject | `f2b79f4580686f2c9b71614b335bb06bd35d9e1f` |
| contract | `52ac9491aa1e709b891ce701b1f5580450216942e6fc74d306a0109f6d6cc84a` |
| **C13 fingerprint** | `c4405921dd7648b7154820b42ce082f3cf4123ad80558054c0211ccb7c13ba25` |
| interpreter | CPython 3.12.12 |
| SQLite | 3.50.4 (2025-07-30, `4d8adfb3…`) |
| OpenSSL | 3.0.20 |
| zlib | 1.3.1 / 1.3.1 |
| native modules | `_ssl`, `_sqlite3`, `zlib`, `_ctypes` under `python312/lib-dynload` |

## Export verification (performed, not asserted)

```
qualification-sl2zvhg_/   (actual-freeze.txt, final-freeze.txt, result.json)
actual-freeze.txt  75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597
final-freeze.txt   75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597
```

The two freezes are byte-identical, so the runtime was not mutated between
measurement and closeout. `result.json` carries the native binary measurements
(`ldd`/`readelf` for `_ssl`, `_sqlite3`, `zlib`, `_ctypes`), the glx probe and the
build-tool freeze. `RECOVERY_QUALIFIED=TRUE`, `C13_EXPORT_VERIFIED=TRUE`.
No fingerprint was invented and none was reused from history.

## Mandatory A06 collection — blocked, and why

`GC_S02_CONDITIONAL_EXACT_A06_REBIND_01` became authorized at this point and was
**not applied**, because the collection cannot execute on any available
interpreter:

```
host python  : 5 failed, 5 passed  (5 × ModuleNotFoundError: No module named 'paho')
runtime venv : 5 failed, 5 passed  (same cause)
```

`paho` is absent from the host interpreter and from the qualified runtime venv
(whose `pip freeze` is 2292 bytes of build/packaging tools). Rewriting binding
literals while the subject cannot execute would be an unqualified literal edit,
which the directive forbids. The binding file is unmodified and the collection
remains **NOT MET**.
