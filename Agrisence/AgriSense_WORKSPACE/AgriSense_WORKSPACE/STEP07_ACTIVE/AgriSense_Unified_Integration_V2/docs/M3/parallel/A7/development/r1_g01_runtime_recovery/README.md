# A7-CP01-R1-G01 runtime recovery and controlled process reassignment

Nonauthoritative, synthetic, Arena-only evidence. Central retains R1 closure.

## Entry

The prior private checkout (`/tmp/a7-g01-checkout.wLzTvFTZ/repo`) and runtime (`/tmp/a7cp01-completion.kBbiUkrf`) did not survive. A fresh ordinary private clone of the assigned branch was made at continuation `b3541b2626bf2d3b2e4034bcb0f006f7fe24cf9d`, tree `14b6d4ec8c913e8962b31c99be72afdc4feb5803`; it was clean, 33 ahead of baseline `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d`, and 212 NUL-delimited A7-only cumulative paths matched. All six files of the previous blocked-resume manifest rehashed to `27c3f83d4fe2a90413099e6d2c54319169d34a8b575c7059e9dda415c14dda64` with zero mismatches; `development/r1_g01_process_identity/` is unchanged. All six frozen refs plus immutable A7 were verified through authenticated `git ls-remote`. The anomalous original checkout was not modified.

## One reconstruction

Exactly one reconstruction ran, using the committed provisioner (Git blob `4ded466c5cef88063d41249855a0c221c5ee16d7`) into a fresh 0700 private root. Both source archives matched their approved SHA-256 values before extraction. Actual toolchain: Debian GCC 12.2.0, GNU Make 4.3, host Linux 6.1.158+ x86-64, Python 3.11.2. Full artifact digests, distribution inventory and linkage are in `execution.json`; distribution `RECORD` hashes are metadata identities, not downloaded-wheel provenance, so no full transitive reproduction is claimed.

The first native observation collector exited 1 because the optional `file` utility is absent; `readelf` supplied ELF architecture afterwards. Nothing was rebuilt because of that. ELF64 x86-64, private `libmosquitto` resolution for the adapter plugin, OpenSSL 3.0.22 TLS 1.3 ciphers and the required direct versions were observed. Candidate identities were frozen (`identity_freeze.json`, 9 native/archive files and 511 Python files, identity SHA-256 `a063bb48d0b3304ba3dcb5e507b2f9d16ee0d88dc713136f391d361778f610da`) and reproduced identically before and after execution.

A live capability probe ran in a distinct `unshare -Urn` namespace: the committed selected TLS control passed (`1 passed`, exit 0), with no listener or broker left. This qualified broker/TLS/adapter capability; static checks alone would not have.

## G01 execution

Candidate `4c5398939da5289c4ea621ca0f7b6a4d9618e901`, tree `a45cbe08feaf78cebff4849fb5dbb790aa09732e`, parent `d3f5fd2270ec14a76d995f78d11b06e65e311c78` was committed and pushed before execution; the repository was clean before and after (identical HEAD/tree/parent and empty status). The run used a fresh private run root and a fresh namespace whose identity differs from the host; loopback-only, no routes, no pre-existing listeners.

Both controls use the real `a7h.supported_receiver.verify_supported_receiver` through the real lifecycle, with actual TLS delivery of the original bytes and trusted-principal attribution.

* Positive: valid selected broker and receiver, no substitution. Child exit 0, enclosing wrapper exit 0.
* Negative: valid lifecycle first, then the original receiver is stopped and reaped (exit 0), and an executor-owned `/usr/bin/sleep` is started in the same namespace. Its observed executable differs from the receiver's, it is alive at the validator call, and its namespace equals the broker's. The real validator raised `UnsupportedProfile: receiver process identity or namespace mismatch`; the child exited 1 and the wrapper exited 1.

Fourteen focused controls passed (two G01, nine R1 accepted TLS controls, three supported-profile controls); the pytest exit and wrapper exit were 0. Negative child failure is expected; the outer pytest pass only records that the negative was correctly observed. No broker, receiver, replacement or listener remained. Historical 21-test and 58-test results are not attributed to this candidate.

## Failed attempts preserved

1. A first execution attempt exited 65 before any test because the run root was named outside the validator's accepted `a7cp01-run.*` pattern; no broker was started.
2. Candidate `d3f5fd2` ran with 12 passed / 2 failed: the positive asserted on a key only written in the negative path, and the negative depended on an `argv` snapshot of `/usr/bin/sleep` that was transiently empty shortly after exec. Both were observation bugs, not validator behaviour; the negative's real rejection and child exit 1 were already observed. Corrected in `4c53989` (default nulls; identity re-read at the validator call) and rerun cleanly. The raw failing run is a private `/tmp` diagnostic and is not published.

## Durable storage

Read-only discovery found no officially documented durable private artifact store exposed through this task's tools; that is not proof none exists. Environment-variable-name inspection found nothing. No runtime bundle was uploaded or committed. Recovery remains the source-based procedure in `../G01_RUNTIME_RECOVERY.md`.

## Limits

Controlled reassignment of an owned handle is not arbitrary attacker replacement, not universal same-UID race resistance, not continuous monitoring, and not the R3 enclosing postcondition. Finite observations cannot prove in-memory configuration or binary reproducibility. No property mode, F01 change, production authority or authoritative-runner enablement is implied.
