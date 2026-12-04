# Runtime binding to the accepted A3 launcher

**Status: SOLVED. The accepted launcher now runs end to end.**

R3 built and qualified a runtime at `$R = /home/user/.cache/agrisence-r3/runtime`.
R4 found the accepted launcher cannot use it in place. This records the actual
successful procedure, so it does not have to be rediscovered.

## Why the runtime could not be used where it was built

`a3_run.py` hardcodes `DEFAULT_A3_ROOT = /home/user/agrisence-a3` and refuses to
take a different root:

| Attempt | Result |
| --- | --- |
| `AGRISENSE_RUNTIME_ROOT` / `A3_ROOT` env | ignored — the launcher runs the child with `-E`, suppressing the environment |
| symlink `…/agrisence-a3/runtime` → `$R` | `LAUNCH_RUNTIME_UNSAFE: not a real directory`, `APPLICATION_IMPORT_REACHED = NO`, child status 3 |

Both rejections were the gate behaving correctly; neither is a workaround
target.

## The binding that works

```bash
mkdir -p /home/user/agrisence-a3 && chmod 700 /home/user/agrisence-a3
cp -al "$R" /home/user/agrisence-a3/runtime          # hardlink farm, ~1.9 s, shared inodes
chmod 700 /home/user/agrisence-a3/evidence \
          /home/user/agrisence-a3/evidence/poststate
```

Three separate requirements, each discovered by a distinct failure:

1. **Real directory** — `cp -al` produces one, so the symlink gate passes while
   inodes stay shared with `$R` (no second copy, no duplicated build).
2. **`pyvenv.cfg` must name the new prefix.** The venv recorded
   `home = /home/user/.cache/agrisence-r3/runtime/python312/bin`. Because the
   launcher runs with `-S`, the usual `site` fix-up that rewrites the prefix does
   not happen, so stdlib resolution fell through to the old path and the guard
   died with `ModuleNotFoundError: No module named 'dataclasses'`. Rewriting the
   two prefix lines fixed it. `dataclasses`, `sqlite3` and `ssl` then import
   under `-E -s -S`.
3. **Private directories** — `database_isolation._private_directory()` requires
   each directory it validates to be owned by the caller with no group/other
   bits. A mode-0755 `evidence/poststate` produced `DatabaseIsolationError: A3
   post-state directory is not private and owned by this process`. `chmod 700`
   fixed it.

## Verification after binding

| Fact | Value |
| --- | --- |
| CPython | 3.12.12 |
| SQLite | 3.50.4 |
| Freeze | 123 entries |
| Freeze sha256 | `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597` |
| vs canonical `runtime-preflight-freeze.txt` | byte-identical |

The freeze did not change when the prefix was re-bound: `cp -al` shares inodes
and `pyvenv.cfg` is not part of the freeze, so the qualified dependency
population is the same one R3 qualified.

## The one live-freeze deviation, disclosed

The live runtime was found at **124** entries, sha256 `64c21009…`, differing
from the R3 canonical file by exactly one line: `pytest-timeout==2.4.0`. That
package is not in the accepted population. Uninstalling it restored **123**
entries and the canonical `75d305cf…` digest, byte-identical to
`runtime-preflight-freeze.txt`. `pip check` is clean and `pytest` reports 9.2.0.

Read this as a disclosure of drift, not as a rebuild: the frozen population was
never rebuilt, and the canonical digest is the one now in force.

A `933870fc…` digest reported earlier in this checkpoint was the digest of a
*sorted* copy of `pip freeze`, not of the canonical ordered file. It is
retracted; the canonical digest is `75d305cf…`.

## Working invocation

```bash
cd "$B"
LD_LIBRARY_PATH="$R/deps/lib:$R/deps/lib64" \
  /home/user/agrisence-a3/runtime/venv/bin/python -E -s -S -B \
  scripts/f02_b3_2_runtime/parallel_a3/a3_run.py \
  --mode pytest --label <label> -- <pytest args>
```

`-E -s -S -B` are the launcher's own suppression flags and are part of the
contract; they are what makes the `pyvenv.cfg` binding necessary.

## Note for anyone re-reading launch identity

`readlink -f …/agrisence-a3/runtime/venv/bin/python` resolves *outside* the A3
root, back to `$R`, because the venv interpreter is a real file with a shebang,
not a link. Path-prefix reasoning therefore gives a false negative. Test the
binding by running the launcher, not by resolving paths.
