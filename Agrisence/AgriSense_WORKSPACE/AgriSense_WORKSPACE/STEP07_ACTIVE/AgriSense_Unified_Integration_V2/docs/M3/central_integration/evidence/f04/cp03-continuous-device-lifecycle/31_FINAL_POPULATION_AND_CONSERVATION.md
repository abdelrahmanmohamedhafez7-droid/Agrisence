# CP03 — final population, and the baseline it is conserved against

`PHASE_COMPLETED=false`, `CENTRAL_ENGINEERING_ACCEPTED=false`

---

## A correction to the entry baseline itself

The committed `junit-cp03-correlation-closure.xml` records **336** cases. It is not wrong,
but it is **not the whole entry tree**: it was captured before `test_R13` was added, and
R13 ships in the same commit (`67cc3c2`) that carries that JUnit. So the artifact and the
tree disagree by one node, and the artifact is the one that is early.

That was verified, not argued: a clean worktree at `67cc3c2` collects **337** nodes.

Conserving against 336 would therefore have overstated the result by exactly one node —
it would have let an addition pass as a historical case. The honor is in the smaller
number, so the baseline is restated at **337** and re-measured live at the entry tree.

## The measured baseline (tree `67cc3c2`, live run, full environment)

| | |
|---|---|
| collected | **337** |
| passed | 334 |
| failed | **3** |
| skipped | 0 |
| errors | 0 |
| duration | 1160.44 s |

The three failures are exactly the three historical trust controls:
`test_A3_an_attestation_cannot_authorize_different_bytes`,
`test_A3b_an_attestation_cannot_authorize_a_different_topic`,
`test_T5_exact_bytes_source_topic_and_publisher_arrive_together`.

Recorded as `junit-entry-baseline-337.xml`. Note what this run also proves: at the entry
tree, with the environment as it now stands, there are **no skips**. The broker-dependent
controls executed.

## The final population (this checkpoint)

| | |
|---|---|
| collected | **339** |
| passed | **339** |
| failed | **0** |
| skipped | **0** |
| errors | **0** |
| duration | 1229.57 s |

Recorded as `junit-cp03-recovery.xml`.

## Node-by-node conservation

Computed from the two JUnit files by node identity (`classname::name`), not by count:

| Check | Result |
|---|---|
| Historical nodes absent from the final run | **0** |
| Historical nodes failed/errored/skipped in the final run | **0** |
| Legitimate additions | **2** — R14, R15 |
| Arithmetic | 337 + 2 = **339**, actual **339** |

| Entry failure | Final |
|---|---|
| `test_A3_an_attestation_cannot_authorize_different_bytes` | **PASS** |
| `test_A3b_an_attestation_cannot_authorize_a_different_topic` | **PASS** |
| `test_T5_exact_bytes_source_topic_and_publisher_arrive_together` | **PASS** |

No exclusions, no deselections, no `-k` filters, no markers suppressed. The population is
every `tests/test_f04_*.py` file, named explicitly.

## True runtime identity

`Python 3.11.2 (main, Apr 8 2026, 01:58:00) [GCC 12.2.0]`, executable `/home/user/rt/bin/python`.
Unchanged by this checkpoint. Eight modules declared in `requirements-unified.txt` but
absent from the environment were installed into this **existing** interpreter
(`python-multipart`, `Pillow`, `uvicorn`, `pandas`, `scipy`, `scikit-image`,
`opencv-python-headless`, `requests`) — no interpreter was rebuilt, replaced or recreated.
Their absence was previously forcing collection errors on modules outside the F04 set;
their presence removes an environment exclusion, and changes no F04 result.
