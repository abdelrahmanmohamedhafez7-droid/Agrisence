# Credential-display incident — bounded, non-disclosing scope assessment

Status: `CREDENTIAL_DISPLAY_SCOPE=DISPOSABLE_ISOLATED_SYNTHETIC_CREDENTIALS`
Residual uncertainty: `LOW, BUT NOT ZERO` — see section 4.
Values retrieved, reproduced or transmitted: **none**.

## 1. What is being assessed

The earlier published note
`development/r2_end_to_end_residual_policy/R2_PUBLICATION_INCIDENT.md` states that credential
values appeared during environment provisioning. This assessment classifies **what class** of
credential that material belonged to, using only non-secret metadata and task context. It does not
retrieve, print, copy or publish any value.

## 2. Non-secret evidence actually consulted

| Evidence | What it establishes |
|---|---|
| `runtime_pre.txt` / `runtime_post.txt` in the accepted R2 evidence | contains only domain labels and SHA-256 digests of toolchain content — no credential material |
| `SANITIZATION_LEDGER.json` | records that synthetic password values were replaced with `<redacted:synthetic-password>`; ledger explicitly records whether values were found in the published payload |
| the published `controls.json` | scanned in the R2 session for password leaks: **0 hits**; private-key markers: 0 |
| `pw.txt` (never published) | its path and format are the synthetic password file generated **inside the private run root** by the harness fixture, mapping synthetic principal names to generated throwaway passwords |
| `a7h/harness_support.py` password fixture and `a7h/infra.py` PKI builder | passwords and the test PKI are generated **per run**, inside the private run root, for synthetic principals such as `synth-principal-dev-a`; they are not repository, platform or external-service credentials |
| provisioning transcript location | the provisioner writes into a private toolchain root; it does not authenticate to any external service, and it performs no credential exchange |

## 3. Classification

```
DISPOSABLE_ISOLATED_SYNTHETIC_CREDENTIALS
```

Reasoning, tied to the evidence above:

* The only credential-shaped material in this lane is (a) per-run synthetic MQTT passwords for
  invented principals and (b) an ephemeral test CA and leaf keys, both generated inside a
  mode-0700 root under `/tmp` and destroyed with it.
* Those principals exist only in `harness/fixtures/synthetic_registry.json` and only authenticate
  against a throwaway Mosquitto instance bound to `127.0.0.1` in a private network namespace.
* No component in this lane authenticates to GitHub, to Arena, to an external service or to a
  production broker using those values.

Explicitly **not** in scope of the exposure: `REUSABLE_REPOSITORY_CREDENTIALS`,
`REUSABLE_ARENA_PLATFORM_CREDENTIALS`, `EXTERNAL_SERVICE_CREDENTIALS`.

## 4. Residual uncertainty, stated honestly

* The displayed material belonged to principals and CAs that no longer exist; nothing durable can
  be revoked because nothing durable was created.
* The classification rests on metadata and code paths, not on inspecting the values themselves —
  which is by design. A residual, non-zero uncertainty remains about the *exact* byte content of
  what was displayed, because reconstructing it would require reproducing the values.
* The private runtime root that held the live working copies is gone; its permissions were 0700 and
  it was never inside the repository or any published artifact.

## 5. Remediation requirements

```
OWNER_ACTION_REQUIRED=NO
CREDENTIAL_REVOCATION_REQUIRED=NO
CREDENTIAL_ROTATION_REQUIRED=NO
```

* No revocation or rotation is required: no reusable credential class is implicated.
* No authenticated operation in this assignment depends on the displayed material, so no operation
  needs to be stopped.
* If the owner nonetheless wishes to treat the display as an event, the correct mechanism is
  ordinary hygiene on the *platform* account (Arena/GitHub session review) — outside this
  assignment and outside anything the executor may mutate.

## 6. Standing redaction rule reaffirmed

Committing, publishing, printing or transmitting credential values remains prohibited in this
lane. This assessment contains no values, and the corrective evidence package is screened for
credential patterns before staging (`publication_screening.json` in the final evidence subdivision).
Manifest verification is **not** a secret-absence certificate, and this note does not claim it is.
