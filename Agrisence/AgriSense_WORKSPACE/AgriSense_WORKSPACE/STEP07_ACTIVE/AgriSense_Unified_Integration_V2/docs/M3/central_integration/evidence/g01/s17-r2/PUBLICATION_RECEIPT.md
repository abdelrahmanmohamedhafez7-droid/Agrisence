# GC-S17-R2 publication receipt

Additive closeout of the bounded acceptance correction. `s17-r1/` (and `s17-cp00`,
`s17-cp04`, `s17-cp05`) are conserved: nothing in them was edited, moved or re-generated.

## Identities

| field | value |
| --- | --- |
| branch | `arena/92fe256e-agrisence` |
| base = R1 publication | `0574bfcc67dd1e13f17c86ed4f537f8bade0d1d7` / tree `2df8c8cc98d319fdc5deb9c7a3dfa3a5db814c59` |
| **frozen + tested** | `44640ff85e0bc056764ad824712cacbff02ff769` / tree `c12f078d4ff6158ed95a7d05b4ba04ed63c5f18f` |
| evidence commit | `279e86dfc58b23a53b35599a2dbd0632d4e88a0f` / tree `934eba43b9dc98db51d188b35445b7d3f9221ab8` |
| **published HEAD** | recorded in the “final readback” section below (this receipt's own commit) |

The tested identity and the published identity are **distinct and labelled**: the campaign
ran against `44640ff8` / `c12f078d`; publication only adds evidence. No test was run against,
and no result is attributed to, a tree that was not tested.

## Deltas

`0574bfcc → 44640ff8` (the correction itself): 6 files, +440 / −14.

| file | change |
| --- | --- |
| `services/g01/device_authority.py` | `bind_admitted_ledger`; guard opens through `ManagedSqliteOpener` |
| `iot/f04_supervised_gateway.py` | calls the binding first; boundary reader gets `db_path=admitted_ledger` |
| `services/g01/a6_integration.py` | `ORDERING_GUARD_PLAN`, `ORDERING_GUARD_CAMPAIGN`, `run_ordering_guard_campaign` |
| `tests/test_f03_admitted_ledger_binding.py` | **new**, 7 two-ledger controls |
| `tests/g01/test_operational_gateway_g01.py` | +1 operational wrong-ledger control (9 total) |
| `tests/g01/test_a6_integration.py` | +2 additive ordering-guard controls (15 total) |

`44640ff8 → 279e86df` (publication): **10 files, +319 / −0, all under `s17-r2/`** —
`README.md`, `PUBLICATION_RECEIPT.md` (this file, in the following commit), five
`junit-*-native.xml`, `fingerprint-before.json`, `fingerprint-after.json`, and the two
evidence scripts `measure_fingerprint.py` / `run_campaign.sh`. **0 lines of product code, 0
files under `iot/`, `services/`, `tests/` or configuration.**

```
$ git diff --name-status 0574bfcc HEAD
A  .../evidence/g01/s17-r2/README.md
A  .../evidence/g01/s17-r2/fingerprint-after.json
A  .../evidence/g01/s17-r2/fingerprint-before.json
A  .../evidence/g01/s17-r2/junit-a06-native.xml
A  .../evidence/g01/s17-r2/junit-b07-native.xml
A  .../evidence/g01/s17-r2/junit-f02-native.xml
A  .../evidence/g01/s17-r2/junit-f04-native.xml
A  .../evidence/g01/s17-r2/junit-g01-native.xml
A  .../evidence/g01/s17-r2/measure_fingerprint.py
A  .../evidence/g01/s17-r2/run_campaign.sh
M  .../iot/f04_supervised_gateway.py
M  .../services/g01/a6_integration.py
M  .../services/g01/device_authority.py
M  .../tests/g01/test_a6_integration.py
M  .../tests/g01/test_operational_gateway_g01.py
A  .../tests/test_f03_admitted_ledger_binding.py
```

(The listing above is the full R1→published delta: the six correction files first, then the
ten additive evidence files.)

## Results (frozen `44640ff8` / `c12f078d`)

* targeted controls first: **58 passed** in 76.18 s
  (`tests/test_f03_admitted_ledger_binding.py`, `tests/g01/test_a6_integration.py`,
  `tests/test_f02_g01_ordering.py`, `tests/test_f02_g01_authorization.py`,
  `tests/g01/test_operational_gateway_g01.py`)
* native campaign, one pass, five lanes: **679 passed, 0 failed, 0 errors**
  (G01 380 · F02 231 · F04 41 · B07 17 · A06 10), JUnit per lane in this directory.

## Runtime fingerprint

```
before == after (byte-identical)
entries       73340
fingerprint   2fcde1483f6fc16b88b3dbe15521e4188fe1a294ddc4ad84a95ae408d300f860
broker_sha    6a11eb95e7608c483f7dcb0cbec56bace32438074efbee982d179ca2c7e16449
plugin_sha    9d3508b7ceab90cf8141f7c44545de1b3c00f807a7582c99a498c4e20b8cf316
paho_sha      5a3f0f73b344541828586a90f79a6beecb8e4396d8b81064bc2920c1a853618a
```

The p1s17 qualified runtime was reused because its identity matched; nothing was rebuilt, no
dependency installed.

## Protected references (observed, untouched)

```
main                              d80f903eb4d980c8e21d64447c31fc904f860a86
parallel/central-integration      41db190a46bd7427c0077035df8d13c0ceb34a22
parallel/p1-runtime-recovery      ad830a796473485dc0ca9c15db4dd8ba842e5fb4
arena/803721a2-agrisence          cf6ec59634987594c0a07ade0611f405cc4826ee
arena/92fe256e-agrisense          (absent — the misspelled name is never used)
arena/92fe256e-agrisence          0574bfcc… → published (this branch)
```

No merge, no force push, no deployment, no physical actuation, no new parallel lane.

## Remote readback

```
$ git ls-remote origin refs/heads/arena/92fe256e-agrisence
279e86dfc58b23a53b35599a2dbd0632d4e88a0f   refs/heads/arena/92fe256e-agrisence

$ git rev-parse origin/arena/92fe256e-agrisence
279e86dfc58b23a53b35599a2dbd0632d4e88a0f
$ git rev-parse origin/arena/92fe256e-agrisence^{tree}
934eba43b9dc98db51d188b35445b7d3f9221ab8

$ git cat-file -p origin/…/s17-r2/README.md | head -1
# GC-S17-R2 — bounded acceptance correction (additive to `s17-r1/`)

$ git rev-parse HEAD:s17-r2/junit-g01-native.xml  origin/…:s17-r2/junit-g01-native.xml
f3fc09a9c496e0d6c28a5a32e533265bbe8caa3a
f3fc09a9c496e0d6c28a5a32e533265bbe8caa3a
```

Local blob == remote blob for the published evidence; the branch object read back from
`origin` is the commit that was pushed.

## Final readback

The receipt is committed by the publication commit that follows the evidence commit, so the
published HEAD is the commit carrying this file; its exact object ids are what the
authenticated `git ls-remote` / `git rev-parse origin/…` readback returns after the push, and
they are reported to Central in the S17-R2 return block together with the frozen
`44640ff8` / `c12f078d` pair. The readback above proves the published *content* (branch
object, tree and blob correspondence) rather than a self-referential hash.

## Bounded disposition

`F03_ADMITTED_LEDGER_CORRESPONDENCE` closed · `WRONG_LEDGER_OPERATIONAL_CONTROL` closed ·
`A6_ORDERING_GUARD_RECONCILIATION` closed · `G01_MANDATORY_RESIDUALS`: F03 non-gateway
residual closed-bounded (not operational), in-interval refusal bounded by design,
membership exclusion unchanged · `G01_CANDIDATE_READY_FOR_FINAL_ACCEPTANCE=TRUE` ·
`G01_ACCEPTED=FALSE_PENDING_CENTRAL_REVIEW` · `G02_STARTED=FALSE`.

This round stops at Central's final acceptance boundary.
