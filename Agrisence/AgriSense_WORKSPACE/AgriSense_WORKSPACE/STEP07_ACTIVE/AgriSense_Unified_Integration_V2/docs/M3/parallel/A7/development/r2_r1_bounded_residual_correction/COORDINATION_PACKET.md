# A7-CP01-R2-R1 — bounded residual correction: independent review coordination packet

Assignment: `A7_CP01_R2_R1_BOUNDED_RESIDUAL_CORRECTION`. Status: **candidate controls pass; awaiting
Central independent review.** Not a closure claim — see §11.

```
CORRECTIVE_CANDIDATE   96c705efe98dcbc111cdc2c3e58fa1834c48361e
CANDIDATE_TREE         792d79cc118702a826bf9e6b38d53c06431564f1
CANDIDATE_PARENT       3c97b7aff965891523c30e75c8a7ba626af25ca6   (= published tip before this packet)
STAGE1_PARENT          ec40f678f59d83355daeaeedef7867e540249a71   (= entry published tip)
FOCUSED_EXECUTION      9 passed / 0 failed, 11.97 s, pytest exit 0
EVIDENCE_PACKAGE       28 entries, manifest 04863c5410956abff899f434089d4bac5cfc7aa8965a437198db60230b8ac981
PUBLICATION_TARGET     refs/heads/arena/2992a1da-agrisence
STRAY_REF              refs/heads/arena/2992a1da-agrisense @ 1cabc3467dbad731953261027defbb72712413ab (contained, unmodified)
AUTHORITATIVE_RUNNER   DISABLED — exit 69 preserved; nothing here is an authoritative result
```

Scope: `docs/M3/parallel/A7/**` only. Out-of-scope changed paths in every publication gate: **0**.
R1 remains closed and un-reopened. R3/R4 not started. Property mode not enabled.

---

## 1. Entry verification (re-performed, not assumed)

| Item | Measured at entry |
|---|---|
| Approved ref | `refs/heads/arena/2992a1da-agrisence` @ `ec40f678f59d83355daeaeedef7867e540249a71` — matches Central |
| Stray ref | `refs/heads/arena/2992a1da-agrisense` @ `1cabc3467dbad731953261027defbb72712413ab` — matches Central |
| Ancestry | `1cabc34` is the direct parent of `ec40f67`; `rev-list 1cabc34..ec40f67` = 1, reverse = 0 |
| Original checkout `/home/user/Agrisence` | HEAD `d57dfd05`, no parent, 87 untracked → anomalous; **left untouched**, not built, not committed |
| Working checkout | clean private clone, branch `arena/2992a1da-agrisence`, non-destructive |

The additive containment correction is in
`publication_target_containment/R2_INCIDENT_ADDITIVE_CORRECTION.md`. It states plainly that the
earlier note's "identical tips" wording is **outdated**, and it does not modify that published note.

## 2. G01 — real structural ingress (established)

Live, on the selected TLS broker (Mosquitto 2.0.23, TLS built against private OpenSSL 3.0.22) with a
mandatory selected receiver attached. The three unparsable canonical vectors were published as the
exact canonical bytes and reached the receiver byte-for-byte:

| Vector | Canonical bytes | Raw SHA-256 | Delivered | Decision stage | Admitted |
|---|---|---|---|---|---|
| `duplicate_keys` | 13 B `{"x":1,"x":2}` | `d38245cf…e50b44` | yes, 13 B | `trusted_context.raw_json_parse` | **false** |
| `underflow` | 13 B `{"x":1e-9999}` | `380f9527…5c2979` | yes, 13 B | `trusted_context.raw_json_parse` | **false** |
| `malformed` | 5 B `{"x":` | `aced72cf…b6a901` | yes, 5 B | `trusted_context.raw_json_parse` | **false** |

* Rejection reasons are the accepted strict parser's own words: `duplicate JSON object key`,
  `invalid JSON or Unicode`.
* `payload_preserved_byte_for_byte: true` and `downstream_synthetic_effect: false` for all three.
* A valid message **and** a later liveness sentinel were admitted (`trusted_context.accepted`), so the
  refusals are not a dead subscription.
* **`PUBACK` semantics recorded explicitly**: `0` = SUCCESS, `135` = NOT_AUTHORIZED, `16` =
  NO_MATCHING_SUBSCRIBERS. No `16` was ever treated as a refusal.
* Correction to history: the earlier "structural rejection" claim was **unsupported**; it is now
  supported, but by *payload* rejection at `raw_json_parse` inside a well-formed adapter envelope —
  not by outer-envelope rejection.

## 3. G01b — the twelve `135` cases get an active observer

12/12 denied vectors returned `PUBACK 135` = `NOT_AUTHORIZED` from the broker ACL, with the observer
verified live: a positive control through the same observer was admitted
(`637b16f6…d8ab66`), and absence was checked over a bounded 1.5 s window. The prior attempt's
`135` result was never a statement about delivery, because no receiver was running; it is now a
statement about **broker authorization** with an active validated observer present.

## 4. G02 — reconciled 51-vector matrix (separately attributable)

New file `evidence/g02_reconciled_matrix.{json,csv}` + `g02_summary.json`. The historical
`PREDICTED` matrix is untouched and still attributed to `a5e26bba`; this one is attributed to
`96c705ef`, row by row, with `RECONCILIATION_STATUS` distinguishing corrective observation from
reused observation. **No field is left `PREDICTED_ONLY`.**

| Classification | Count |
|---|---|
| `POSITIVE_SELECTED_ROUTE_APPLICABLE` | 31 |
| `NEGATIVE_MQTT_CAPABILITY_PROBE` | 5 |
| `STRUCTURAL_INGRESS_EXPERIMENT` | 3 |
| `BROKER_AUTHORIZATION_DENIAL` | 12 |
| `GENUINELY_NONAPPLICABLE_ROUTE` | **0** |
| **Total** | **51** |

| Reconciliation status | Count |
|---|---|
| `CORRECTIVE_CANDIDATE_OBSERVATION` (this candidate) | 15 |
| `REUSED_PRIOR_OBSERVATION` (attributed to `a5e26bba`) | 36 |
| `NOT_RUN` | **0** |

Corpus identity: `contracts/f01/vectors/v2/vectors.json`,
sha256 `2574c4c2128c9a9427952db2538d91d8b5d438e3acfd7f95547439284e215848`; 54 canonical / 51
selected v3 / 32 accept-expected / 19 reject-expected. `GENUINELY_NONAPPLICABLE = 0` is a real
finding, not a placeholder: every selected v3 vector is either a positive selected-route publish, an
adverse MQTT probe, a structural probe, or an ACL denial — none is transport-impossible.

**Camera `image_upload` stays HTTPS-canonical.** The five `image_upload*` vectors are recorded as
adverse MQTT capability probes only; their `POSITIVE_SELECTED_ROUTE_APPLICABILITY` is `false` and the
matrix asserts that no upload vector is counted as a positive route. This defect was caught and
corrected inside this checkpoint (§10, attempt 03) — it would otherwise have re-asserted exactly the
unsupported claim Central asked us to retire.

## 5. G03A — the *originating device's* publisher reconnect

Distinct from the accepted receiver-reconnect result, and driven by a real device client
(`a7-r2r1-pub`) on the selected listener:

| Phase | Payload | Stage | Admitted |
|---|---|---|---|
| current context before reconnect | `1ba4018a…136bcc` | `trusted_context.accepted` | **true** |
| superseded session, before | distinct bytes | `trusted_context.session_binding` | false |
| *(TLS + principal re-established on reconnect)* | — | connect reason 0, TLS verified | — |
| current context after reconnect | `37198047…bf966c` | `trusted_context.accepted` | **true** |
| superseded session, after | same class | `trusted_context.session_binding` | false |
| authorized new session | `ca36f139…7c76` | `trusted_context.accepted` | **true** |
| previous session after rotation | `26bf0c60…634b1` | `trusted_context.session_binding` | false |

Transport reconnection carries **no** application authority: the superseded context stays refused on
both sides, and only an authorized server-side session transition changes what is admitted.

## 6. G03B — selected-receiver lifecycle for late subscribers (retained cases, correctly named)

| Case | Retain flag (broker-derived) | Delivered | Stage | Admitted | Subscriber-visible retain |
|---|---|---|---|---|---|
| current-context retained | true | yes | `trusted_context.transport_policy_retain` | false | **false** |
| superseded-**session** retained | true | yes | `trusted_context.session_binding` | false | false |
| superseded-**boot** retained | true | yes | `trusted_context.boot_binding` | false | false |
| current **live non-retained** | false | yes | `trusted_context.accepted` | **true** | false |
| later sentinel (live) | false | yes | `trusted_context.accepted` | **true** | false |

The three refused cases are named for the authority that actually refused them. A current-context
*retained* message is refused by the retention policy itself
(`REFUSE_UNLESS_EXPLICIT_ACCEPTED_CLASS_AUTHORITY_EXISTS`), while superseded session and superseded
boot are refused *before* the retention stage. Live non-retained traffic is admitted normally.

## 7. G03C — expiry: causal result obtained, with the mechanism named

```
CLASSIFICATION = EXPIRY_CAUSAL_VERIFICATION_ESTABLISHED
causal_isolation_achieved = true
expiring_class_delivered_live = true
expiring_class_present_for_late_receiver = false
non_expired_class_present_for_late_receiver = true
```

The adapter (`a7_identity_forward.c`) rewrites the topic to `trusted_prefix + source` and preserves
only `MQTT_PROP_MESSAGE_EXPIRY_INTERVAL`; the retained value the broker stores is therefore the
rewritten envelope on the rewritten topic, so only the most recent retained publish per rewritten
topic survives. The negative control (`non_expired_class_present = true`) is what makes this causal
rather than coincidental. Early delivery was correctly refused at
`trusted_context.transport_policy_retain`.

## 8. G04 — policy reconciliation with Central

* `A7_SELECTED_UPSTREAM_RETAIN_POLICY = REFUSE_UNLESS_EXPLICIT_ACCEPTED_CLASS_AUTHORITY_EXISTS`,
  stage `trusted_context.transport_policy_retain`, scope "synthetic A7 selected inbound transport
  only".
* **Admission ordering corrected with a real observation**: a retained message carrying a superseded
  session was decided at `trusted_context.session_binding`, i.e. *before* the retention stage. The
  earlier documentation claim that retention always precedes identity/session/freshness is wrong and
  is corrected here. Ladder as enforced:
  `principal_present → principal_mapping → credential_lifecycle → source_topic_binding →
  raw_json_parse → f01_validation → identity_claim → session_binding → boot_binding →
  binding_revision → stream_capability → channel_capability → resource_capability →
  transport_policy_retain → accepted`.
* Version policy: `SELECTED_PROTOCOL_VERSION = f01-msg/3.0`; unauthorized versions refused; silent
  downgrade prohibited; `FORWARD_VERSION_AUTHORITY = NOT_ESTABLISHED` (no forward version invented).
* Wrapper-version contradiction: **source-derived non-applicable**. The accepted wrapper carries
  exactly `["content","session_id","sha256"]`; there is no wrapper version field, so the
  contradiction cannot be constructed without inventing one.
* Temporal inventory: all 54 vectors classified by timestamp presence and stream class.
  `freshness_adjudicated_rows = 0`; 51 carry `content.sent_at` (39 up-direction); 3 unparsable carry
  none. `A7_PRODUCTION_FRESHNESS_AUTHORITY = NOT_ESTABLISHED`;
  `F02_C_PRODUCTION_FRESHNESS_CLOSURE = MANDATORY_DOWNSTREAM_REQUIREMENT`. Presence of a canonical
  timestamp is not a freshness policy, and no threshold was invented.

## 9. G05 — prospective original-evidence completeness

* `original_r2_evidence_recovery/RECOVERY_DISPOSITION.md` — 19 inspected paths; the 42-entry
  published R2 package is re-verified by digest (0 mismatches against `36ca8fd1…0796`), and the
  Domain A/B historical digests are recorded as **un-recomputable** rather than guessed.
* `unavailable_original_artifacts/unavailable_artifacts.json` — 11 unavailable artifacts, each with
  its published corroboration, and `reconstruction_performed_to_recover_history: false`.
* `corrective_execution/` — this candidate's repo/source identity, provisioning and runtime identity,
  execution transcript, and screening results, with every manifest-listed digest recomputed below.

Digest domains for the new runtime, **measured, not inherited**:

| Domain | Definition | Value |
|---|---|---|
| A | sha256 of `runtime_identity.json` bytes | `be5ad9be426c932bfb83de4f7403489532833788d51f84054211fc9ddb4eecdc` |
| B | sha256 of the complete entry inventory (673 entries, files **and** symlinks, full link targets) | `10ea039af803885bd1626d6684c0f6e916244d5c821900802dcdd7cc60637848` |
| C | source archives | openssl `3ece7b95…4c52`, mosquitto `8edc7c2a…df42` (both re-verified against the provisioner's pins) |

Domain B is stated with an explicit caveat: a path-only listing is order- and symlink-dependent
(671 vs 673 entries depending on `find`/`rglob` and symlink handling), so the durable definition is
the **complete inventory including symlink targets**, whose digest is stable pre/post execution.

## 10. Runtime reconstruction — exactly one, and it qualified

```
reconstructions_this_assignment = 1
PROVISION_EXIT = 0   (single attempt, no rebuild cycle)
OpenSSL 3.0.22 (static, private prefix) | Mosquitto 2.0.23 (WITH_TLS=yes, no cJSON/websockets/systemd)
Python 3.11.2 | complete inventory 12 distributions | declared pins paho-mqtt 2.1.0, pytest 8.3.4, jsonschema 4.23.0, rfc8785 0.1.4
libmosquitto.so.1 resolves inside the private root; plugin NEEDED {libmosquitto.so.1, libc.so.6}, no RUNPATH
```

Isolation is claimed narrowly and accurately: execution ran inside a verified user+network namespace
(`inner_netns=net:[4026532085]` ≠ `host_netns=net:[4026531840]`, only `lo` present), with
synthetic-only principals and material. This is **not** a claim of universal isolation; host-loopback
binding alone would not be proof.

**Attempt history, all preserved with their evidence:**
`attempt_01_failed` (4/9 — per-digest occurrence indexing; `f01.vectors` is a tuple attribute),
`attempt_02_failed` (5/9 — temporal `summary()` read a key its own rows don't carry),
`attempt_03_failed` (6/9 — **camera upload double-classified**; `G04` referenced an unconnected
publisher; `G02`/`G04c` asserted keys the emitters never return), `corrective_execution` (9/9). Each
attempt directory carries its pytest output, controls, isolation and repo/runtime pre-post records.
No attempt re-ran an observation to obtain a different number.

## 11. What is **not** claimed

```
A7 authoritative closure                        NOT CLAIMED
production readiness / deployment               NOT CLAIMED
production freshness/replay/clock authority     NOT ESTABLISHED (F02-C owns it)
forward protocol version authority              NOT ESTABLISHED
universal network isolation                     NOT CLAIMED (namespace-scoped only)
original R2 historical byte-level reproducibility  NOT CLAIMED (Domains A/B un-recomputable)
stray-ref deletion or mutation                  NOT PERFORMED (owner-authorized only)
R1 reopening / general R2 restart / R3 / R4     NOT PERFORMED
```

Every non-executed cell is `NOT_RUN`, `NOT_APPLICABLE` or `UNRESOLVED` — stated as such, never as a
pass. The single `NOT_APPLICABLE` that could look like a shortcut (wrapper-version contradiction) is
backed by a source-derived field inventory, not by policy preference.

## 12. Durable evidence paths

```
development/r2_r1_bounded_residual_correction/
  corrective_execution/            ← 9/9 run: evidence/, transcripts, manifest
  attempt_01_failed/ attempt_02_failed/ attempt_03_failed/   ← preserved failures
  original_r2_evidence_recovery/RECOVERY_DISPOSITION.md
  unavailable_original_artifacts/unavailable_artifacts.json
  incident_assessment/CREDENTIAL_DISPLAY_SCOPE_ASSESSMENT.md
  publication_target_containment/R2_INCIDENT_ADDITIVE_CORRECTION.md
harness/a7h/r2r1_temporal.py  r2r1_structural.py  r2r1_reconcile.py
harness/tests/test_16_r2r1_residual_correction.py  test_17_r2r1_evidence_emission.py  r2r1_emit_evidence.py
```

Preserved unchanged (BINDING A7-REC-01): `development/r2_end_to_end_residual_policy/**` including
the accepted `candidate_a5e26bba_execution/` package (`36ca8fd1…0796`) and the PREDICTED matrix.

## 13. Publication record

Seven non-force pushes, each gated on the eight conditions of `publication_target_containment` §4
(branch, literal destination ref, approved remote head, fast-forward ancestry, scope, stray ref
still `1cabc34`, clean worktree), each reconciled against the returned SHA:

`5cd9312` → `e8065bc` → `3c97b7a` → `96c705e` (candidate) → this packet.

At no point did this assignment write, push, rename or delete the stray ref. Git exit codes were 0
on every operation; gate transcripts are kept under `corrective_execution/publication_gate/`.
