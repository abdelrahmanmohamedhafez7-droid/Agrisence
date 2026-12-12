# P1 runtime recovery — current CP06-R2 status

**Bounded independent execution; blocked at C04.** On 2026-12-12, the authenticated published entry was `8b8c345557965899daeaeec0193658f95b5cd51a` (tree `9d96136584e321a772762047c12b9a7b4182c432`, parent `0f04da11ac2de0dd74ea87dc9fcfd8ea07b7361f`) on the actual Arena branch `arena/fc6ee1ee-agrisence`. Three new empty, owner-private roots were created; the previous producing runtime was not used.

C01 initially stopped because this checkout was shallow and omitted the parent object. After a read-only one-parent fetch, the supported resume passed C01-C03. The initial 15 GiB disk gate passed (20,029,169,664 bytes available; preferred 20 GiB was not met), C02 passed its ABI/RAM/CPU/inode gates, and C03 acquired and independently rehashed all 11 locked archives, including the exact SQLite branch response. C04 hash-installed all six exact-version build-tool candidate wheels but failed its live freeze check: `pip freeze --all` emitted direct-URL lines (observed SHA-256 `d1b12108beeac36d1472879fae4cd944ef333d1635686a276ebfa7218313b16e`) instead of the accepted canonical six-pin freeze (SHA-256 `60a5bf7f3d0c5bace4d07a23c08c9d21c39782512d821e07b113bc17d6ec8dd2`).

C05-C13 were not reached. No CPython/native runtime, scientific packages, new-runtime qualification, broker, transport/startup, real-model inference, complementary controls, or final preservation pass is claimed. Both actual pipeline invocations exited 20; first incomplete stage is C04. P1-04 is not technically candidate-ready or accepted. Preserve the partial roots and request Independent Central review of the documented C04 correction proposal; do not begin P1-05. Full evidence: [`evidence/CP06-R2/`](evidence/CP06-R2/).

---

# P1-03-CP05 — local transport checkpoint

Published CP04 `7a1f016237b437742cf306d8bd851ffef228482c` is technically accepted in the producing allocation. Central resolved pytest: preserve canonical pytest==9.2.0, add no extra test distributions. Five focused controls and guarded A3 readiness passed; transport evidence gaps remain. No lane or project acceptance.

Next: Central review; capture live broker PID/socket and descriptor correlation and separately scoped fixed-window negative delivery if required before transport acceptance.

## CP05-R1 — transport and startup candidate ready

Real MQTT 5 fixed-window denial and matching rightful delivery, live loopback ownership, guarded A3 HTTP 200, and normal and deliberate failure cleanup passed. No lane or project acceptance.

Published CP05 entry: `97fb1fc032cedd9f61a6fdaa930bf86de45d74a7`.

## CP06

P1-04 CP06: warm recovery and idempotent resume passed, verified archive/zlib separate-root subset passed, and all four committed real model smoke cases passed. Full cold recovery and cross-host transfer are untested; the candidate is incomplete. Independent Central technically accepted P1-03 for its bounded scope.

Published CP05-R1: `2af1351f6b2c531c3d72e5ab03acec81e13722e6`.

## CP06-R1

CP06-R1 implements the C01–C13 cold path and passes focused implementation controls. CP06 warm, separate-root subset and model smoke results remain accepted. Actual full cold recovery and consuming-allocation qualification await a new allocation; P1-04 is not technically accepted.

Published CP06 entry: `0f04da11ac2de0dd74ea87dc9fcfd8ea07b7361f`.
