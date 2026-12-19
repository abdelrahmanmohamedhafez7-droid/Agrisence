# GC-G03 canonical A06 — deferred qualification record

Entry `0d63408c` (tree `2720dffb…`), branch `arena/92fe256e-agrisense`. Central accepted G03
engineering as bounded (`G03_ENGINEERING_ACCEPTED_BOUNDED=TRUE`, `G03_A6_RECONCILIATION=ACCEPTED`)
and authorized, for this qualification only, the documented P1 recovery and the exact measured A06
rebinding procedure. This record is the result of testing whether either authorized route exists
here. **It does not.** No G03 engineering was reopened, no accepted runtime was touched, and no
identity was reconstructed from receipts.

Machine-derived detail: `G03_CANONICAL_A06_DEFERRED_QUALIFICATION.json`
(produced by `scripts/g03/verify_qualification_environment.py`, digest in the receipt below).

---

## 1. The two authorized routes, and what is true of each

### Route A — the genuine qualified runtime/broker payload

**Absent, and absent by design.**

| fact | measured |
|---|---|
| `/home/user/p1s17-runtime` present | **no** |
| `/home/user/p1s17-broker` present | **no** |
| any `python3.12` interpreter anywhere under `/home/user`, `/opt`, `/srv` (depth ≤ 2) | **none** |
| `docs/…/g01/s17-cp00/p1-runtime-export/` | 868 files, 5,785,410 bytes, `stages/C01..C13` receipts |
| executable payload in that export (`*.so`, `python3.12`) | **none** |

The export is a **receipt set**: `target.json` names `/home/user/p1s17-runtime`,
`/home/user/p1s17-broker`, entry `f2b79f45…` and contract `52ac9491…`; the stage files record
argv/exit/sha256/tail for C01–C13. It is not, and was never intended to be, a runtime. The
governing recovery packet forbids exporting "binaries, keys, databases, or wheelhouses as Git
evidence", and the P1 handoff records the consequence plainly: *"External `/home/user/p1-r7-*`
runtime/broker/evidence/exec directories did not survive sandbox rehydration."* Reconstructing a
runtime from these receipts is exactly the forgery the directive forbids, so it was not attempted.

### Route B — the sanctioned cold recovery pipeline

**Present, but this host cannot satisfy its own gates.**

The machinery is real and complete at the protected reference `parallel/p1-runtime-recovery @
ad830a79…`: `recover_runtime.py`, `cold_recovery.py`, `intake.py`, `verified_wheels.py`,
`qualify_packages.py`, `export_cold_evidence.py` (blob ids recorded in the JSON), and the
qualified entry commit `f2b79f45…` is present locally, so C01 could authenticate an execution
checkout.

Its gates, quoted from the packet and the transfer contract, versus this host:

| gate (source) | required | measured here | met |
|---|---|---|---|
| initial free space (`COLD_RECOVERY_EXECUTION_PACKET.md`) | 15 GiB = 16,106,127,360 B | 13,809,823,744 B | **no — short by 2,296,340,480 B (2.14 GiB)** |
| C08 wheel-install gate (same packet) | 11 GiB before install | free − 11 GiB leaves 2,000,922,112 B | **no** |
| measured layout before archives/wheels (`RUNTIME_TRANSFER_CONTRACT.md`) | 9,131,148,467 B | headroom after reserving C08 is 2,000,922,112 B | **no** |
| conservative planning floor (transfer contract) | 12 GiB | 13,809,823,744 B | yes, and still insufficient |
| available RAM | ≥ 2,500,000 KiB | 3,684,824 KiB | yes |
| CPU affinity slots | ≥ 2 | 2 | yes |
| free inodes | ≥ 100,000 | 5,627,919 | yes |
| glibc / native libraries | ≥ 2.36, libffi.so.8, liblzma.so.5, libX11.so.6, libXext.so.6 | glibc 2.36, all four present | yes |
| tools | gcc, make, perl, git, curl, tar, sha256sum, binutils, python3.11 | all present (meson/ninja/pkg-config are supplied by C04, not the host) | yes |

So the arithmetic, not an opinion, is what blocks it: the pipeline refuses this host at its initial
gate with 2.14 GiB missing, and even if that gate were waived, after reserving C08's 11 GiB only
2.0 GB would remain for a layout the transfer contract measures at 9.13 GB — before the 323 MB
chromium-net archive, the CPython source, 122 scientific wheels (the CUDA torch wheel alone is
multi-gigabyte) and extraction trees. Central's instruction not to repeat an impossible build under
unchanged conditions was followed: no build was attempted, and the measured conditions are
recorded rather than re-litigated.

### Why a cold rebuild would not close canonical A06 even with a bigger host

The canonical selector asserts **the qualified identity**, not "some correct runtime". The binding
pins `RUNTIME=/home/user/p1s17-runtime`, `BROKER=/home/user/p1s17-broker`,
`FINGERPRINT=2fcde148…`, `MANIFEST_SHA=b78d912e…`, `RUN_ID=r7-export-20261218T202442Z-dbc8b4a7`
over 866 files. The recovery packet states the corresponding rule itself: *"Do not require
identical compiler-produced binary hashes across prefixes; require independent semantic and
linkage qualification instead"* and *"For a newly reconstructed runtime, record independent
measured binaries and paths rather than weakening the historical checks or reporting them as
passed."* A rebuilt runtime is therefore a **different** runtime: it can only be bound through the
authorized *rebinding* procedure (a newly measured identity record), never by asserting the old
fingerprint, and never by loosening `verify_live()`.

## 2. Last actual execution of the selection (unchanged, not re-run)

From S02-R1, preserved byte-identically: the two canonical selectors ran unmodified and produced
**10 tests, 5 failures, 0 errors, 0 skips**, each failing at import with
`ModuleNotFoundError: No module named 'paho'`, i.e. before any runtime identity check could pass.
The required bar — **10 passed, zero failures/errors/skips** — is unmet. It was not re-run this
cycle because the measured conditions are identical and Central directed against repeat campaigns;
the artifact is `A6_G03_RECONCILIATION_S02R1.json` (unchanged, digest verified at publication).

## 3. What would unblock it (exact, minimal)

Either:

1. **Restore the genuine payload** — the qualified export tree at `/home/user/p1s17-runtime`
   (866 files, manifest `b78d912e…`, fingerprint `2fcde148…`, run
   `r7-export-20261218T202442Z-dbc8b4a7`) and `/home/user/p1s17-broker` including the Mosquitto
   binary/plugin and the separate Paho 2.1.0 client venv, byte-identical; or
2. **Provide a host that satisfies the sanctioned pipeline**: ≥ 15 GiB free (the packet's own
   floor; ≥ 25 GiB is realistic for layout + archives + wheelhouse), ≥ 2.5 GiB available RAM,
   ≥ 2 CPU slots, ≥ 100k inodes, glibc ≥ 2.36 with libffi.so.8/liblzma.so.5/libX11.so.6/
   libXext.so.6, gcc/make/perl/git/curl/tar/sha256sum/binutils, python3.11 with venv, and HTTPS
   access to `codeload.github.com` and the locked PyPI wheel index; **plus** an authorization
   statement that the resulting rebuilt runtime will be bound through the measured rebinding
   procedure and that this rebinding — not the historical fingerprint — is what canonical A06 will
   be executed against, since the historical identity cannot be reproduced.

## 4. Non-claims and preserved obligations

* `G03_CANONICAL_A06=OPEN_ENVIRONMENT_BLOCKED` / `DEFERRED`; canonical qualification remains
  **mandatory** before final integrated software acceptance; `G03_ACCEPTED=FALSE_PENDING_
  CANONICAL_QUALIFICATION`.
* No build attempt, no forged identity, no weakened verifier, no modified accepted runtime, no
  modified protected ref, no receipt promoted to a runtime.
* The S02-R1 concurrent-upload intermittency is **carried unchanged**: 1 observed failure, cause
  unclaimed, 14 subsequent passing executions, no speculative fix applied; it remains a focused
  regression obligation for final integration with full diagnostics if it recurs.
* `PHYSICAL_ENABLEMENT=FALSE`, `TERM1_ACCEPTED=FALSE`, `GATE_SW_ACCEPTED=FALSE`,
  `GATE_FULL_ACCEPTED=FALSE`; model qualification and physical capture remain unclaimed.
