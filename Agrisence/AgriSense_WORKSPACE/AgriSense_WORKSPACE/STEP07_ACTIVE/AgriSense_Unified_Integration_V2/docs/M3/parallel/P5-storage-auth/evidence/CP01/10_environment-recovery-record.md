# CP01 environment recovery record

This record documents how the disposable CP01 verification environment was rebuilt
for this session. It is **not** a claim that the P1 historical qualified runtime was
recovered.

## Historical P1 identity (NOT claimed here)

P1 (`parallel/p1-runtime-recovery.md` pins) records Debian 12, CPython 3.12.12,
SQLite 3.50.4, OpenSSL 3.0.20 as a *historical* qualified identity. This sandbox did
not rebuild that runtime and does not claim binary or runtime equivalence with it
(`02_runtime-identity.json` → `historical_p1_qualified_identity_claimed: false`).

## Actual development environment used for CP01

- OS: Debian GNU/Linux 12 (bookworm), x86_64, Linux 6.1.158+
- Python: CPython 3.11.2 (system interpreter) in a disposable venv at `/tmp/p5venv`
- SQLite: 3.40.1 (Python stdlib `sqlite3`)
- OpenSSL: 3.0.20
- pytest: 9.2.0, rfc8785: 0.1.4 (only non-stdlib import used by the exercised code)
- `git` 2.39.5, `gh` 2.23.0

No package was installed globally, no repository lockfile was edited, no dependency
pin was changed, and no network was required at test time.

## Rebuild recipe (from the backend root)

```sh
python3 -m venv /tmp/p5venv
/tmp/p5venv/bin/pip install pytest==9.2.0 rfc8785==0.1.4
/tmp/p5venv/bin/python -B -m pytest tests/parallel/p5_storage_auth/ -q
/tmp/p5venv/bin/python -B scripts/parallel/p5_storage_auth/run_cp01.py \
    --output <path>/cp01_results.json
```

`rfc8785==0.1.4` is the only non-stdlib import reached by the exercised F02/F03
modules (`iot/f03_contracts.py` canonical JSON). `pytest==9.2.0` matches
`requirements-contract-tests.txt` in the backend root; `rfc8785==0.1.4` matches the
same file.

## Sandbox discipline

- Every harness run creates a private `0700` directory under `/tmp`, pre-creates the
  `.f02-b1-startup.lock` startup lock (`O_CREAT|O_EXCL`, `0600`) required by the
  accepted F02/B1 provisioning path, and removes it in a `finally` block.
- No repository path, default DB path (`data/agrisense_state.sqlite3`) or
  env-selected DB path is used.
- The causal control extracts the executable subject to a disposable `/tmp` copy via
  `git archive HEAD <backend prefix>` and never writes the mutant into the repository
  (see `causal-control.json`, `causal-mutant.diff`).
- The `/tmp` artifacts are disposable and are **not** part of this evidence packet;
  nothing outside the repository is required to reproduce a run.
