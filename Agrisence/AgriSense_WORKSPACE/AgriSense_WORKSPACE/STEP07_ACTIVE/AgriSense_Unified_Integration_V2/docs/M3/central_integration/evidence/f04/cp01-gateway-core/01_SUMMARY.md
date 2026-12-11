# F04 CP01 — Gateway Core and Transport Boundary

**Checkpoint:** `F04_CP01_GATEWAY_CORE_AND_TRANSPORT_BOUNDARY`
**Entry HEAD:** `707770e34266013ded1527aa445a7dd9e883b6ac`
**Entry tree:** `1aec5fc45c23b93fd86c25ff9ad8b4fe0cda0169`
**Entry parent:** `e6919b3ab8a1a78d55086db641801951557c0721`
**Disposition:** `F04_CP01_GATEWAY_CORE_ACCEPTANCE_CANDIDATE`

---

## 1. What was built

Nine new files. Nothing existing was modified — `git status` at completion shows
only untracked additions inside the authorized allowlist, and every protected blob
is byte-identical to its pin.

| Path | Role |
|---|---|
| `iot/f04_transport.py` | Stable transport interface + simulation-only double |
| `iot/f04_principal.py` | Transport context → F02 `SyntheticPrincipal` |
| `iot/f04_stages.py` | Rejection-stage vocabulary, attributable refusals |
| `iot/f04_gateway.py` | Gateway core over real F02 + real F03 |
| `tests/f04_test_support.py` | Real F02 provisioning / F03 assignment helpers |
| `tests/test_f04_transport.py` | 34 interface controls |
| `tests/test_f04_authority.py` | 14 preflight / principal / F03 controls |
| `tests/test_f04_gateway.py` | 14 ingress + receipt consumption controls |
| `tests/test_f04_causal_controls.py` | 11 mutation-targeted controls |

## 2. The authority chain is not reimplemented

The gateway **calls** the frozen boundaries; it does not mirror them.

```
transport (untrusted)          gateway                 frozen boundary
--------------------           -------                 ---------------
raw_payload          ──►  F01.validate_message  ──►  F01 precheck (structure)
principal_context    ──►  derive_f02_principal ──►  SyntheticPrincipal
                                                        │
                             SimulationExecutor.submit_ingest
                                                        │
                                                   IngressSession.accept
                                                        │
                                            f02_ingest._consume
                                              ├─ BEGIN IMMEDIATE
                                              ├─ _load_authority  ◄── durable
                                              ├─ channel/node scope
                                              ├─ replay / duplicate / conflict
                                              └─ persist + commit
                                                        │
                             IngressOutcome ◄────────────┘
```

`_load_authority` is **never** called by F04 code. It runs inside `_consume`'s
managed transaction, on the connection that transaction owns. No parallel
authorization query set exists anywhere in the new modules — verified by grep in
§7.

## 3. Transport interface identity

`siot/f04_transport.py` declares:

- `AuthenticatedPrincipalContext` — the **only** trusted identity input
- `TransportDelivery` — exact `bytes` payload + trusted context + **explicitly
  untrusted** observed fields
- `OutboundFrame`, `DispatchResult`, `TransportPort` (`receive`/`dispatch`/`close`)
- `SimulationTransport` — non-network, `sim`-only, refuses other environments
- `UnavailableTransport` — a port that can never carry, for fail-closed controls

The trust boundary is written into the type, not into a docstring alone:
`TransportDelivery.raw_payload` must be exactly `bytes` (a `bytearray` is refused,
because a mutable buffer would make the exact-bytes claim false later), and
`untrusted_identity_claims()` exposes topic/client-id/user-properties as a
separate object that no code path reads for identity.

`AuthenticatedPrincipalContext.is_network_authenticated()` returns `True` only for
`broker_authenticated_channel`. The simulation factory produces
`server_owned_isolated_simulation`, so no CP01 evidence can be presented as
broker-authenticated. A context *labelled* broker-authenticated is **refused** in
CP01 (see finding F-1), because no broker exists here that could have verified it.

## 4. The CP01 correction found by its own controls

**F-1 — a self-labelled broker context was initially accepted.**
`test_broker_context_type_exists_but_is_refused_in_simulation` failed on the first
run: `derive_f02_principal` validated the environment but trusted
`assertion_source`. Since any in-process caller can construct that dataclass, the
label was an assertion, not a mechanism. Fixed by refusing
`is_network_authenticated()` contexts outright in CP01 with the reason
"unverifiable". The control that caught it is retained.

**F-2 — the F01 precheck's first justification was wrong.**
Mutation `M5` (remove the precheck) **survived** the initial control set: F02 maps
malformed bytes to the same `structure` stage, so attribution alone did not
distinguish them. This is recorded as a real survival, not omitted. The control was
then rewritten to assert the precheck's actual load-bearing property — that
malformed bytes never reach the owner thread, measured by counting real
`submit_ingest` calls (must be zero). M5 is now KILLED.

## 5. Test populations and results

All runs through the A3 wrapper (`a3_run.py`, suppressed launch), qualified
runtime, fresh isolated stores.

| Population | Collected | Passed | Failed | Error | Skipped | xfail | Exit |
|---|---|---|---|---|---|---|---|
| F04 CP01 (4 modules) | 73 | 73 | 0 | 0 | 0 | 0 | 0 |
| F03 full regression (4 modules) | 225 | 225 | 0 | 0 | 0 | 0 | 0 |
| F02 affected (ingest + A06) | 53 | 53 | 0 | 0 | 0 | 0 | 0 |

The 225-node F03 population is byte-for-byte the same module set as the accepted
EP-01-R1 baseline and passes identically. The F02 population is the ingest suite
(41 nodes) that the gateway's consuming path exercises, plus A06 (12 nodes).

## 6. Causal controls

8 targeted mutations of **new F04 guards only**, applied to scratch copies. The
accepted worktree and all protected blobs were never mutated.

| Mutant | Guard removed | Verdict |
|---|---|---|
| M1 | exact-`bytes` carrier check | KILLED |
| M2 | unverifiable broker-claim refusal | KILLED |
| M3 | simulation-transport environment guard | KILLED |
| M4 | cwd = backend-root preflight | KILLED |
| M5 | F01 structural precheck | KILLED (after control rewrite, see F-2) |
| M6 | transport dispatch outcome honesty | KILLED |
| M7 | wrong-delivery-kind routing | KILLED |
| M8 | principal/environment equality | KILLED |

**8 applied, 8 killed, 0 survived, 0 not applied.**

## 7. Startup preflight (the cwd hazard, closed)

`rules/common.py::load_json` resolves relative profile names against the process
working directory. Run from elsewhere, the domain silently fails to load its
scientific profile and returns `blocked: Profile file not found` — a *domain*
noise that a transport negative control could mistake for a transport pass.

`Gateway.preflight` now asserts, before any message is handled:

1. the backend root exists and contains `component_registry.json`, `agrisense/api.py`, `config`
2. `cwd` resolves to that root
3. `load_json('profiles_dynamic_draft.json')` returns a non-empty dict
4. the environment is the isolated `sim`
5. the clock returns a tz-aware UTC `datetime`

`rules/common.py` was **not** modified. The guard lives in the new F04 boundary, as
authorized.

## 8. Schema ownership decision

`F04_SCHEMA_POSTURE = REFUSE_INCOMPATIBLE_SCHEMA_NO_AUTOMATIC_MIGRATION` — unchanged.

CP01 introduced **no** persistent objects. The gateway owns no database: it borrows
the caller's live F02 executor lease and the caller's admitted F03 handle, so it
cannot become a second owner of either store. No transport-owned store was
justified, because the gateway persists nothing of its own — delivery context is
transient, and the durable record of every accepted message already lives in F02's
ingress tables or F03's ledger/inbox.

F03 ledger version stays **9**. No schema constant changed.

## 9. Ventilation investigation

See `VENTILATION_FINDING.md`. Summary: **no contract violation in the rule, and no
blanket nighttime prohibition.** Night target ranges are genuinely lower
(cucumber fruiting: night `[17,22]` vs day `[24,29]`), the rule *does* detect a
night-time cooling demand and reports it, and `services/vent_controller.py`
contains exactly one occurrence of the word "night" — the daypart label itself. The
misleading artifact is a docstring in an accepted test citing
`test_B_nighttime_ventilation_is_not_forced_open`, which does not exist. No
production code, profile or existing test was changed.

## 10. History

EP-01-R1 (accepted) is not repeated here. This checkpoint begins at `707770e3` and
adds only the nine files above.
