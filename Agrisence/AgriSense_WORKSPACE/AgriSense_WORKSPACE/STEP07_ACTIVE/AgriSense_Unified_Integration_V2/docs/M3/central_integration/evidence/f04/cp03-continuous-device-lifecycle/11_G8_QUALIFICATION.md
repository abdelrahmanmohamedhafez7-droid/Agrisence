# G8 — Canonical Runtime Qualification and Reuse Predicates

**Gate:** G8 of F04 CP03 — continuous device lifecycle
**Status:** `PARTIALLY_QUALIFIED` — 3 of 4 canonical identities reproduced; GLVND blocked
**Date:** 2026-12-12

> Development checkpoint. `PHASE_COMPLETED=false`,
> `CENTRAL_ENGINEERING_ACCEPTED=false`, `FULL_RUNTIME_QUALIFICATION_PENDING=true`.

---

## 1. What was required

Central named four canonical identities, each independently checkable:

| Identity | Required value |
|---|---|
| `PACKAGE_FREEZE_SHA256` | `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597`, 123 entries |
| `PTH_SHA256` | `2638ce9e2500e572a5e0de7faed6661eb569d1b696fcba07b0dd223da5f5d224` |
| `BUILD_TOOLS_FREEZE_SHA256` | `60a5bf7f3d0c5bace4d07a23c08c9d21c39782512d821e07b113bc17d6ec8dd2` |
| `GLVND` | `1.6.0` |

Central's binding constraint: *"Do not destroy the current working runtime."* The
working supplementary runtime at `/home/user/agrisence-a3/runtime/venv` was therefore
**not touched**. A new runtime was built beside it at `/home/user/canonical-runtime/`.

## 2. Results — three exact matches

### 2.1 PACKAGE_FREEZE — **MATCHED, byte-identical**

The 123-package population was installed from the in-repo canonical record
(`docs/M3/central_integration/evidence/cp00-r1/A1-pip-freeze.txt`) into a fresh venv.

```
$ canonical-runtime/venv/bin/python -m pip freeze --all | sha256sum
75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597  -

$ canonical-runtime/venv/bin/python -m pip freeze --all | wc -l
123

$ ... | diff - A1-pip-freeze.txt && echo BYTE-IDENTICAL
BYTE-IDENTICAL MATCH
```

`pip check`: **No broken requirements found.**

**A tooling subtlety worth recording.** `pip freeze` (without `--all`) reports 122
lines and omits `pip` itself, giving sha `933870fc…`; the canonical record includes
`pip==25.0.1` at its natural sorted position, which is what `pip freeze --all`
produces. An earlier measurement in this session used `pip list` and the sorted
population (also `933870fc…`), because sorting is not the canonical file's order.
The canonical identity is reproduced only by `pip freeze --all` with its native
ordering. This is recorded because "123 entries, correct set" and "byte-identical file"
are different claims and only the second is the gate.

### 2.2 PTH — **MATCHED exactly**

```
canonical-runtime/venv/lib/python3.12/site-packages/distutils-precedence.pth
2638ce9e2500e572a5e0de7faed6661eb569d1b696fcba07b0dd223da5f5d224
```

This follows from 2.1: `distutils-precedence.pth` is installed by the pinned
`setuptools` entry, so an exact population reproduces it.

### 2.3 BUILD_TOOLS_FREEZE — **MATCHED exactly**

The historical record defines this as a **Python 3.11** build-tools-only venv with six
pins (`meson==1.9.2`, `ninja==1.13.0`, `pip==23.0.1`, `pkgconf==3.0.7.post0`,
`pkgconfig==1.5.5`, `setuptools==66.1.1`). Built with `/usr/bin/python3.11` (3.11.2):

```
$ canonical-runtime/build-venv/bin/python -m pip freeze --all | sha256sum
60a5bf7f3d0c5bace4d07a23c08c9d21c39782512d821e07b113bc17d6ec8dd2  -
```

Again `--all` is required: without it, `pip` and `setuptools` are omitted and the
result is 4 lines with a different digest.

### 2.4 The four A06 versions

```
python   3.12.12
sqlite3  3.50.4
ssl      3.0.20
zlib     1.3.1
_ctypes  ABSENT      (consistent with the recorded environment)
```

All four match. Central's note stands: *passing the four-version A06 control alone does
not establish complete qualification.*

## 3. GLVND 1.6.0 — BLOCKED, with the exact missing input

**What succeeded:** the source archive was fetched and its hash verified against the
recorded value:

```
libglvnd v1.6.0 archive sha256
e31dd71441604cf7467397e740af8070caa84133b5ed71241d3d5ca84c950baf   MATCHED
```

Meson (from the qualified build-tools venv, 1.9.2) configured the project successfully
up to the X11 dependency probe.

**The exact blocker:**

```
Run-time dependency x11 found: NO (tried pkgconfig)
meson.build:91:10: ERROR: Dependency "x11" not found, tried pkgconfig
```

Measured facts on this host:

| Input | State |
|---|---|
| `libX11.so.6` runtime | **present** (`/usr/lib/x86_64-linux-gnu/`) |
| `libX11.so` dev symlink | **absent** |
| `X11/*.h` development headers | **absent** |
| `x11.pc` pkg-config file | **absent** |
| `apt` package index | **unavailable** — the documented historical blocker |
| xorgproto / xcb source on GitHub | **not reachable** at the documented paths (404) |

The historical record (`docs/M3/M3_E_CP06_PRE_RUNTIME_VERIFICATION.md`) states these
headers were curated *from Chromium source commit `9df8ce98…`*. That archive path is
also 404 from this environment. No pip wheel provides the GLVND libraries
(`pyopengl` ships ctypes bindings only; the `glfw` wheel ships `libglfw.so` only).

**So the missing verified input is precise and singular:**

> X11 and XCB development headers plus `x11.pc` (historically xorgproto 2022.1 and
> curated headers from Chromium `9df8ce98c2a14fb60c2f581853011e32eb4bed0f`), which are
> not reachable from this environment and are not installable because no package index
> is available.

**No substitute was invented.** A stub or hand-written `.pc` that satisfies Meson
without real headers would produce a library that links but does not implement GLX —
fabricating a qualification artifact, which is worse than recording a blocker.

**Consequence, stated plainly:** `GLVND=1.6.0` is **not established** here. Runtime
qualification is therefore **not** complete, and no control in this checkpoint is
reported as a qualified-runtime result. Every measurement above — including the three
matches — is a **supplementary-runtime** measurement unless and until GLVND is
resolved.

## 4. A5/A6 applicability predicates

Both residuals were assessed against F04 rather than reopened as campaigns.

| Predicate | Disposition | Evidence |
|---|---|---|
| `A5_R1_Q02_REUSABLE_WRAPPER_FAIL_CLOSED_REQUIRED_BEFORE_REUSE` | **APPLIES to F04; blocker preserved** | `test_a5_relevant_blobs_are_unchanged_by_cp02`, `test_cp02_new_modules_consume_no_a6_mechanism` |
| `A6_INT_01_STRICT_RECONCILIATION_BEFORE_REUSE` | **APPLIES to F04; not claimed as satisfied** | `test_the_a06_file_is_not_cited_as_a6_evidence_in_cp02`, `test_preserved_a6_facts_are_still_stated_where_they_belong` |

```
tests/test_f04_reuse_predicates.py  5 passed in 0.09 s
```

The predicates are **applicability** predicates, not satisfactions. A6's worker
evidence is the F02-C worker qualification and is explicitly *not* `A6_INT_01`; F04
does not cite the A06 file as A6 reconciliation evidence. Neither the A5 nor the A6
campaign was reopened, and neither is reported as discharged.

## 5. What this gate does and does not claim

**Established:**

- 123-entry canonical package population, byte-identical freeze, `pip check` clean.
- Canonical `distutils-precedence.pth` hash.
- Canonical build-tools freeze.
- GLVND source archive integrity.
- A5/A6 applicability dispositions with controls passing.

**Not established:**

- `GLVND=1.6.0` — blocked on X11/XCB development headers (see §3).
- Therefore: **full canonical runtime qualification.**
- Therefore: **no qualified-runtime regression result is claimed.** The G4–G7
  populations remain supplementary-runtime results and are labelled as such.

The working supplementary runtime was preserved unmodified throughout.
