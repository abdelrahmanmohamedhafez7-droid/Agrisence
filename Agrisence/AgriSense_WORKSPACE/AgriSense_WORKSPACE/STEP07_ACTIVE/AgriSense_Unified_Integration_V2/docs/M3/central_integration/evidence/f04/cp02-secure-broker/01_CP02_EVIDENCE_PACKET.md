# F04 CP02 — Secure Broker Delivery: Evidence Packet

**Checkpoint:** CP02 (secure broker delivery)
**Repository HEAD at packet time:** `cea62253`
**Authorized publication target:** `refs/heads/arena/b7904c38-agrisence`
**Authorized entry commit (remote, independently verified):** `9c7f748259ee19f7634b79a1fe3b891a67b5bbf0`

---

## 1. Publication identity — held to Central's constraint

Central constrained publication to exactly one ref, and independently verified that
`refs/heads/arena/b7904c38-agrisence` remained at `9c7f7482`. Local state is consistent with
that constraint and was re-verified at the start of this stretch:

| Fact | Value |
|---|---|
| Displayed Arena execution branch | `arena/803721a2-agrisence` |
| Local HEAD | `6d66f706` → `cea62253` after this stretch's commit |
| `git merge-base HEAD 9c7f7482` | `9c7f7482` — **exact** |
| Is `9c7f7482` an ancestor of HEAD? | **YES** |
| Remote `refs/heads/arena/b7904c38-agrisence` (authorized) | `9c7f7482` — unchanged |
| New remote branches created | **none** |
| PRs opened / merges / force-pushes | **none** |

`arena/803721a2-agrisence` is an **Arena-generated local execution branch**. It is not a
publication target and has not been pushed. It descends linearly from the authorized entry
with no rebase, no merge and no rewrite — the entry commit is its ancestor, so a fast-forward
publication to the authorized ref remains mechanically possible and requires no history
surgery.

**Not published in this stretch.** Publication is withheld pending Central acceptance of this
packet, per the standing instruction that publication must satisfy every original acceptance
predicate.

## 2. Scope of the changed-line population

Central asked about a `+24180 / -2` figure. That figure is **not** the CP02 population — it is
the entire branch delta from the Arena execution branch point `a3d19838`
(`develop`-era entry, 2026-12-05):

```
git diff --shortstat a3d19838..HEAD
 142 files changed, 23968 insertions(+), 2 deletions(-)
```

That population contains EP-01-R1, F04 CP01, CP01-R1 and CP02 together. Measured against the
**authorized entry** `9c7f7482`, CP02's own population is:

```
git diff --shortstat 9c7f7482..HEAD      (at 6d66f706)
 22 files changed, 5699 insertions(+), 256 deletions(-)
```

CP02 scope by commit:

| Commit | Subject | Files | +/− |
|---|---|---|---|
| `3767eba5` | stage A: authority ordering, complete projection, real `issue_command`, framing | 10 | +2933 / −120 |
| `5afe09e2` | stage C: real broker harness + MQTT adapter controls | 5 | +781 / −0 |
| `8b3d2b2d` | stages A1/A2/A4/D: ordering, TLS/ACL, reuse predicates | 12 | +1362 / −139 |
| `6d66f706` | stage E: P1–P10, R1–R8 against a real broker | 2 | +628 / −2 |
| `cea62253` | stage E2: resumption controls, 3.1.1 connect path, ACL flush | 3 | +259 / −19 |

Every changed path is inside the pinned allowlist: `iot/f04_*.py`, `scripts/f04_broker/`,
`tests/`, and evidence under `docs/M3/central_integration/evidence/f04/`.

## 3. Test populations — measured, not asserted

Each population was run in its own process. Machine-readable JUnit is committed beside this
document; the counts below are read back from those files, not transcribed from console output.

| Population | JUnit | tests | failures | errors | skipped |
|---|---|---|---|---|---|
| F04 isolated (no paho on path) | `junit-isolated.xml` | **153** | 0 | 0 | **0** |
| F04 broker-dependent (real broker) | `junit-broker.xml` | **39** | 0 | 0 | **0** |
| F03 population | `junit-f03.xml` | **225** | 0 | 0 | **0** |
| F02 affected population | `junit-f02.xml` | **53** | **1** | 0 | 0 |

Timings: isolated 6.80 s · broker 73.02 s · F03 4.85 s · F02 8.03 s.

### 3.1 Zero skips is a claim with teeth

The `requires_broker` gate could silently skip every broker test and a console line of
"39 skipped" would still exit 0. The JUnit readback shows `skipped=0` for all four
populations, and section 5 shows the mutants that only a *running* broker test can kill.
Skips are recorded separately and are never counted as passes.

### 3.2 The one F02 failure — characterized, not explained away

`tests/test_f02_b4_ingest.py::test_repository_database_is_never_created_by_ingress` fails when
the F02 population runs in the **same pytest process** as the F03 population. This is
**pre-existing** and **not** caused by CP02. It was characterized by running the identical
command on both trees:

| Configuration | Current tree | Pristine `9c7f7482` |
|---|---|---|
| `test_f02_b4_ingest.py` **alone** | **41 passed** | **41 passed** |
| `test_f02_b4_ingest.py` + `test_f02_b3_2_s3_r18_a06.py` | **1 failed, 52 passed** | **1 failed, 52 passed** |
| F03 (4 modules) + F02 (2 modules) in one process | **1 failed, 277 passed** | **1 failed, 276 passed** |

Identical on both trees in every configuration. The mechanism: the F02 control asserts that
ingress never creates the repository database at `data/agrisense_state.sqlite3`; an earlier
F03 module leaves that path occupied, so the control correctly reports a violation that the
test order, not F04, produced. The database file is gitignored and untracked. The artifact was
removed after each run, and the file's own policy — "stop and report, never delete" — was
honoured: the condition was reported here rather than suppressed by deleting the file inside
the test.

**Disposition:** recorded as a pre-existing order-dependency in the accepted F03/F02 suites.
Not fixed in CP02 (fixing an accepted F02 control is outside this checkpoint's authorization),
and not counted as a CP02 pass.

## 4. Runtime identity — A3 left intact

The qualified A3 runtime was never modified. `paho-mqtt` and Mosquitto live outside it and are
injected through `PYTHONPATH` only:

```
canonical interpreter : /home/user/agrisence-a3/runtime/venv/bin/python
paho injected from    : /home/user/f04-broker-venv/lib/python3.12/site-packages
mosquitto             : /tmp/mqbuild/mosquitto-2.0.23/src/mosquitto  (via F04_MOSQUITTO)
```

Verification, `pip freeze --all` (the command the recorded pin was taken with):

| Check | Expected | Measured |
|---|---|---|
| Entry count | 123 | **123** |
| SHA-256 | `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597` | **identical** |
| `paho` / `mqtt` / `mosquitto` in freeze | absent | **absent** |
| `pip check` | clean | **No broken requirements found** |
| `import paho` without injection | must fail | **ModuleNotFoundError** |

Freeze captured at `a3-pip-freeze-all.txt`.

An earlier re-verification in this stretch used `pip list --format=freeze`, which is a
**different command** and produced a different digest. That was a measurement error, not a
runtime drift; it is recorded here so the discrepancy is not rediscovered as a mystery.

## 5. Mutation sweep — 31 mutants, 31 killed

Mutations are applied to scratch copies under `/tmp`; the accepted worktree and every
protected blob are never mutated. A kill is only credited when the summary line carries a real
`N failed, M passed`, so a collection error or an import failure cannot masquerade as a kill.

`/tmp/f04cp02_mutation_results.json` → `mutation_sweep_cp02.json` (**31 mutants, 31 KILLED,
0 survived, 0 invalid**), e.g.:

| Mutant | Summary |
|---|---|
| `M1_bytes_carrier` | 4 failed, 135 passed |
| `C12_journal_username_required` | 1 failed, 138 passed |
| `S1_mqtt311_connect_kwargs` | 1 failed, 7 passed |
| `S3_acl_device_read_scope` | 1 failed, 12 passed |
| `S4_acl_device_write_scope` | 1 failed, 12 passed |
| `A2_absent_executor_guard` | 1 failed, 8 passed |

The last four were added this stretch and are recorded with their rationale:

- **S1** reverts the 3.1.1 connect path to forwarding the MQTT 5-only `clean_start`
  keyword. paho raises *"Clean start only applies to MQTT V5"*, so the 3.1.1 broker control
  fails. The branch is real and enforced.
- **S3 / S4** widen the harness's per-identity ACL to a fleet wildcard, in the read and write
  directions. The ACL tests catch both — S3 by d1 receiving d2's command, S4 by the broker
  ceasing to record a denial for a cross-namespace publish.
- **A2** disables the absent-executor guard. The test fails because authority that cannot be
  established then surfaces as `OrderingRefused` — a clean-looking rejection — instead of
  non-retryable reconciliation. That is precisely the failure mode A6 cares about.

### 5.1 One rejected mutant, stated because it is instructive

An attempted mutant deleted the *assertion* for the positive control in the ACL negative test.
It "survived" — necessarily, because removing an assertion never makes a test fail. That is a
category error, not a surviving gap: assertion-deletion is not a mutation of behaviour.
It was discarded rather than recorded as a survivor, and the behaviour was mutated instead
(S3/S4).

## 6. Defects found and fixed this stretch

Each was found by a control failing for a real reason. None was found by inspection.

### 6.1 MQTT 3.1.1 connections were impossible

`clean_start` is an MQTT 5 CONNECT property and paho **rejects** it for a 3.1.1 client
regardless of value. The adapter forwarded it on both protocol paths, so every 3.1.1
connection failed with a protocol error unrelated to the semantics under test. The 3.1.1 path
now omits the MQTT 5-only keyword. Mutant-verified (S1).

This mattered beyond the 3.1.1 path: it was *masking* the fact that the only 3.1.1 control was
failing for the wrong reason, which would have made a later "pass" unreliable.

### 6.2 The ACL negative test was passing vacuously — the significant finding

`test_a_device_cannot_subscribe_to_another_devices_down_topic` published with QoS 1 and then
called `disconnect()` immediately. If the publish had not left the client, **nothing reached
the broker**, d1 saw nothing, and the test *passed* — "no message" is also what an unsent
command looks like. The test could not distinguish a denial from a dropped publish.

Both ACL tests now wait for `is_published()`, and the negative test asserts a **positive
control**: d2, the rightful reader, must actually receive the command before d1's silence is
credited as a denial. S3 confirms the hardened test now catches a real scope leak that the
old version was not guaranteed to catch.

### 6.3 Flaky positive fleet-read test

The same missing flush made `test_the_gateway_can_read_every_devices_up_topic` flake. It now
waits for both publishes to leave and polls for delivery with a bounded deadline, and asserts
payload equality per topic rather than mere topic presence.

## 7. What CP02 proves — and what it does not

**Proven, with the carrying control named in §3 and §5:**

- Broker-authenticated delivery works end to end against a real Mosquitto 2.0.23 over mutual
  TLS with per-identity ACLs, TLS 1.2 floor, anonymous access disabled.
- Identity comes from the **certificate**, not from client id or topic.
- A device cannot publish into a foreign namespace, and the denial is a **broker-recorded
  fact** in the journal, not an inference.
- A retained or unattributable delivery is refused by name; a retained message is not a live
  observation.
- Resumption is claimed only when the broker actually resumes; `session_expiry_s=0` cannot
  resume.
- A broker killed mid-dispatch is an **interruption**, never a refusal.
- Authority that cannot be established is non-retryable reconciliation, never a clean
  rejection.

**Not proven, and not claimed:** see `06_A5_A6_APPLICABILITY.md` §3.2 and §8. In particular
`A6_INT_01` remains `OPEN_BLOCKING_APPLICABLE_REUSE` and A5 lane acceptance remains a PENDING
governance act. F04 overall acceptance is not claimed.

## 8. Remaining operations

| Item | State |
|---|---|
| CP02 code complete (stages A, A1, A2, A4, C, D, E, E2) | **done**, committed |
| Mutation sweep | **done** — 31/31 killed |
| Evidence packet | **this document** + `06_A5_A6_APPLICABILITY.md` + JUnit + freeze |
| Publication to authorized ref | **withheld** — awaiting Central acceptance |
| `A6_INT_01` | OPEN, carried |
| Pre-existing F02/F03 order-dependency | recorded, not fixed (out of scope) |

## 9. Artifacts in this directory

```
01_CP02_EVIDENCE_PACKET.md     this document
06_A5_A6_APPLICABILITY.md      A5/A6 applicability, corrected attribution discipline
junit-isolated.xml             153 tests, 0 failures, 0 skips
junit-broker.xml               39 tests, 0 failures, 0 skips
junit-f03.xml                  225 tests, 0 failures, 0 skips
junit-f02.xml                  53 tests, 1 pre-existing failure, 0 skips
mutation_sweep_cp02.json       31 mutants, 31 killed
mutation_sweep_cp02.py         the sweep, as executed
a3-pip-freeze-all.txt          A3 runtime identity, digest 75d305cf99…
```
