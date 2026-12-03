# R2-R2 focused execution — PASSED (attempt 09)

Candidate `196838422483c7360e7959bc8a801877cbbf9418`, tree `17d75ef9b1ae352be4dccfd98baff4c541ff8dd6`,
parent `2dc0b61473451fa5d92007384dd263d5fbff4d97`.

Result: pytest exit 0 — 4 collected, **4 passed**, 21.43 s.

| control | status |
|---|---|
| `A7-R2R2-G03C` causal expiry | PASS — `EXPIRY_CAUSAL_VERIFICATION_ESTABLISHED` |
| `A7-R2R2-G06` camera ACL | PASS — 6/6 denied at PUBACK 135 |
| `A7-R2R2-G02` emitted fields | PASS — 51 rows |
| `A7-R2R2-G04` temporal attribution | PASS |

Repository identical before and after (`repo_pre.txt` = `repo_post.txt`: same `HEAD`, `tree`,
`parent`, `status_lines=0`). Both subject brokers exited 0. Isolation: inner namespace
`net:[4026532577]` vs host `net:[4026531840]`, only `lo`, no listeners before the run.

## G03C — the causal property, as measured

Both arms were measured by the same instrument: a mandatory selected receiver started **after** that
arm's publication, so the broker could only serve the retained copy. Each receiver's subscription
readiness was asserted from its own journal before any read.

```json
{"expiring_value_present_early": true, "expiring_value_absent_late": true,
 "comparison_value_present_late": true, "late_reader_positive_control": true,
 "no_intervening_publish": true, "late_receiver_admitted_sentinel": true}
```

* Expiring arm `…/telemetry`, `MessageExpiryInterval=8`, published retained once at monotonic
  1083.89. Read out of the retained store by `r1-r2r2-expiry-early` as a retained delivery
  (`retain=true`, `raw_sha256 05874609…`, 538 B).
* Comparison arm `…/heartbeat`, same principal, same TLS route, no expiry, published retained at
  1084.15. Read out of the retained store by `r1-r2r2-expiry-comparison` (`retain=true`,
  `raw_sha256 320ce486…`, 434 B).
* Late read at 1093.96, i.e. 10.06 s after the expiring publish and past the 8 s interval. The late
  receiver `r1-r2r2-expiry-late` received the **comparison** value retained (`retain=true`) — the
  positive control — and nothing retained for the expiring topic. `expiring_occurrences_in_bounded_window=0`
  over 2.0 s.
* Then a **live** sentinel (different payload `6a10bd4d…`) was published to the same expiring topic and
  was `admitted: true` at `trusted_context.accepted` by that same late receiver — so the channel and
  the receiver were live, and the earlier silence was not a dead instrument.
* Exactly one publish to the expiring topic before the late read (`publication_history`), so absence
  cannot be attributed to overwrite or replacement. No clear was sent.

The comparison arm is what licenses the conclusion. A non-expiring equivalent retained value in the
same session survived while the expiring one did not, and the late receiver demonstrably *could* see
retained values. Expiry is therefore attributable to the Message Expiry Interval, not to disconnect,
replacement, or observer blindness.

## Retained-inbound refusal — unchanged, and worth stating precisely

Every retained delivery produced by this experiment was refused at
`trusted_context.transport_policy_retain`, in both arms, at the early, comparison and late readers.
The live sentinel was admitted at `trusted_context.accepted`.

One nuance recorded honestly rather than smoothed over: the receiver journals on
`r1-r2r2-expiry-early` and `r1-r2r2-expiry` also show the original live publication of the retained
message refused at the same retain stage with the wire `retain` flag clear. The refusal is keyed to the
**retained class of the message**, which the published plugin records in the envelope as `a7_retain`
(the broker log shows `retain=1` for that envelope at plugin rewrite time), not to the per-delivery MQTT
flag. So "retained inbound is refused" holds for retained-class messages whether or not the delivery
itself carries the flag; the flag alone is not the admission criterion. This is an observation about
the accepted component's existing behaviour, not a change to it, and no threshold or authority was
invented on the basis of it.

## G06 — six exact denials with a permitted positive

Six down-stream vectors were published by the real synthetic camera principal
`synth-principal-vec-cam`: `capture_request`, `image_receipt`, `image_receipt_0`, `image_receipt_1`,
`image_receipt_15728640`, `image_receipt_15728641`. Each was denied with PUBACK 135, `delivered:false`,
`boundary_records:0`, and each carries its own immutable wire SHA-256 and length.

The permitted positive is the one stream the accepted ACL actually grants the camera principal,
`image_upload` (`PUBACK 0`, `wire_sha256 613b8c53…`, 569 B). The broker accepted the write; the
selected boundary then refused it at `trusted_context.stream_capability` because camera upload is
HTTPS — consistent with the frozen G02 disposition, not a contradiction of it. Observer liveness after
the six denials was confirmed by an admitted subsequent message.

## G02 / G04

`evidence/g02_corrected_matrix.json|csv` hold the 51-row corrected matrix with `EXPECTED_*` and
`ACTUAL_*` fields and `PREDICTED` preserved; `evidence/g02_corrected_summary.json` and
`evidence/g04_corrected_temporal.json` hold the summary and the reconciled temporal population. The
field-level assertions in `test_19` verify these exported artifacts, not in-memory structures.

## Provenance and limits

Raw broker logs, subject ACLs, broker configs and all receiver journals are preserved under
`subjects/`. Run-root and runtime-root absolute paths are sanitized to `<run_root>` / `<runtime_root>`;
derivatives are therefore attributable but not byte-identical to the on-host originals, and the
originals are not recomputable from the derivatives. Sanitization blanks path strings only; digests,
lengths, reason codes and decisions are unmodified.

All principals, credentials, certificates and payloads are synthetic and inert. This establishes
behaviour of the selected synthetic transport profile. It does not establish production session,
replay, clock, freshness, command or storage authority, and it is not a claim about real cameras,
hardware or production infrastructure.
