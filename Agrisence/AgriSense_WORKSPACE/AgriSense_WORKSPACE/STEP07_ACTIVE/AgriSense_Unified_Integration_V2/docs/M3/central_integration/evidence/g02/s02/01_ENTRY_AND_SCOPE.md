# GC-G02 S02 CP00 — entry verification and scope

## 1. Entry

| item | value | verified how |
| --- | --- | --- |
| branch | `arena/92fe256e-agrisence` | `git rev-parse --abbrev-ref HEAD`, `git ls-remote origin` |
| branch base | `cf6ec59634987594c0a07ade0611f405cc4826ee` (`arena/803721a2-agrisence`) | branch note + `git ls-remote` |
| accepted S01 entry | `f73672066b8ea88e525ef21f36035301261dd6f2` / tree `7060f2e4b47f5fa79697061c05869bc47763d4f2` | S01 packet `../s01-cp00` |
| S02 head at packet time | `8cfe535308d1532092c09bd631b96614c6351161` / tree `f4d96a007cbd5ad34f9f19e48549f112440a6e0a` | `git rev-parse HEAD HEAD^{tree}` |
| runtime | `/home/user/p1s17-runtime/venv/bin/python` (reused, not rebuilt) | `fingerprint-*.json` |

Protected references, re-read from the remote at packet time (all unchanged from S01):

```
main                                 d80f903eb4d980c8e21d64447c31fc904f860a86
parallel/central-integration         41db190a46bd7427c0077035df8d13c0ceb34a22
parallel/p1-runtime-recovery         ad830a796473485dc0ca9c15db4dd8ba842e5fb4
parallel/p6-g03-camera-inference     d14cd7a4b8fbd6537912ef7c57d79a3f92d53de1
parallel/p7-g04-alerts-notifications dbad70eb21ea8e12644b78b600b69e34ee35cf97
arena/b7904c38-agrisence             3649cc69e16ecd49d80ca08a0bf806738a1f888f
arena/803721a2-agrisence             cf6ec59634987594c0a07ade0611f405cc4826ee
```

## 2. Runtime identity

| field | value |
| --- | --- |
| fingerprint | `2fcde1483f6fc16b88b3dbe15521e4188fe1a294ddc4ad84a95ae408d300f860` |
| entries | 73,340 |
| broker | `6a11eb95e7608c483f7dcb0cbec56bace32438074efbee982d179ca2c7e16449` |
| identity plugin | `9d3508b7ceab90cf8141f7c44545de1b3c00f807a7582c99a498c4e20b8cf316` |
| measured before / after | identical (`fingerprint-before.json` == `fingerprint-after.json`) |

Nothing was installed, rebuilt or patched in the runtime during S02. Every lane runs with
`PYTHONDONTWRITEBYTECODE=1` and `-p no:cacheprovider`, so the worktree stays clean and the
runtime fingerprint cannot drift as a side effect of running controls.

## 3. Scope taken from S01's own residuals

S01 (`../s01-cp04/README.md` §"What is not qualified") named seven residuals. S02's scope
is exactly those, plus the corrections Central made to S01's semantics:

| S01 residual | S02 disposition |
| --- | --- |
| 1. owner-thread monitoring while the supervised gateway runs | **delivered** — CP04 |
| 2. climate / Rule 3 / dual-window ventilation | **delivered** — CP05 |
| 3. broader soil / nutrition / rule-evaluation handlers | **not delivered**, reason in `06_RESIDUALS.md` §1 |
| 4. scoped status/schedule route in the API census | **delivered** — CP06 |
| 5. sustained soak with all clients closed | **delivered by measurement** — CP07 |
| 6. P7 alerts/notifications interface | **not delivered**, reason in `06_RESIDUALS.md` §2 |
| 7. revocation during a G02 protected execution | **delivered** — CP01–CP03 controls |

## 4. Limits held throughout

* no new identity system, no second device registry, no service-role bypass: authorization
  is the accepted G01 authority, re-read at execution and again at the effect boundary;
* nothing claims acceptance: every token in this packet is FALSE;
* `G03`/`G04` untouched and not started; `PHYSICAL_ENABLEMENT=FALSE`;
* no merge, no force push, no deployment, no physical actuation, no protected-reference
  modification, no parallel lane.
