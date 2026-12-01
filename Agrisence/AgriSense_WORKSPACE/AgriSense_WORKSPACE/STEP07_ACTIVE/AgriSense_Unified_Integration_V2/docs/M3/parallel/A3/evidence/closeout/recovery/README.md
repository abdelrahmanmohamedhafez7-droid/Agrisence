# Closeout item B — preserved recovery evidence (original, unmodified)

These files are the **original** artifacts of the runtime recovery cycle that followed the
sandbox reset which destroyed the previous A3 runtime. They are published byte-for-byte; no
header, timestamp or content was edited.

| File | What it is | Identity |
|---|---|---|
| `runtime-build.log` | the original native build transcript (2,595,860 bytes, 11,466 lines) produced by `runtime.sh --build` — the record the R2 recovery summary described as "deliberately not committed" | sha256 `3e06963719459b379b9d39263a5a71c71e10726f71d3112df7383461449bff4b` |
| `runtime-identity-closeout.txt` | interpreter invocation path, resolved path, **actual SHA-256 of the resolved executable bytes**, CPython build identity, native identities and linkage, freeze comparison, `pip check`, preflight, `.pth` identity | sha256 recorded in the evidence manifest |
| `recovery-environment-closeout.txt` | destination ownership/safety, disk and inode capacity, build-tool identity and provenance, compiler/linker identity, native build commands and archive verification verbatim from the transcript, package installation output, preflight, transcript identity | sha256 recorded in the evidence manifest |
| `integrity-retained-procedure.sh` | the retained protected-integrity procedure used for the before/after snapshots (reconstructed after the reset to the recorded R1 output format and used unchanged since) | sha256 recorded in the evidence manifest |

## Sensitivity review before publication

The transcript was scanned for credentials and private material: no private keys, no cloud
credentials, no API tokens, no `Authorization` headers. The only pattern matches are benign
build identifiers (`apps/openssl-bin-passwd.o`, `Parser/token.c`, `Parser/tokenizer.c`) and
public archive URLs (`codeload.github.com`, `docs.ultralytics.com`). Nothing was redacted.

## Interpreter byte-identity (explicit limitation)

The rebuilt interpreter resolves to `<A3_ROOT>/runtime/python312/bin/python3.12` with
sha256 `3a411c3157e9884bae358f2298d1c6af299e6b17fbf387423cdd40aa6c4c471b` (31,457,256
bytes). Its CPython version, native library versions, 123-package freeze and `.pth` bytes
match the accepted runtime **exactly**, but it is **not** claimed to be byte-identical to
the original CP01/R1 native executable: that binary was destroyed with the previous
sandbox and cannot be compared with anything.

## Staging note

`logs/` entries and `*.log` files are excluded by two unanchored backend-root `.gitignore`
rules. These files were staged with explicit named `git add -f`; the shared `.gitignore`
was not modified.
