"""CP01-R1 mutation sweep: the 8 CP01 mutants + targeted mutants for the new guards.

Mutations apply to scratch copies only. The accepted worktree and every protected
blob are never mutated.
"""
import json, os, shutil, subprocess, pathlib

SRC = pathlib.Path("/home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/"
                   "STEP07_ACTIVE/AgriSense_Unified_Integration_V2")
WORK = pathlib.Path("/tmp/a3-tmp/f04cp02-mut")
PY = "/home/user/agrisence-a3/runtime/venv/bin/python"
MODULES = ["tests/test_f04_transport.py", "tests/test_f04_authority.py",
           "tests/test_f04_gateway.py", "tests/test_f04_causal_controls.py",
           "tests/test_f04_connected_lifecycle.py",
           "tests/test_f04_broker_verifier.py",
           "tests/test_f04_mqtt_principal.py"]

MUTANTS = [
 # ---- the 8 CP01 mutants, re-executed against the corrected gateway ----
 ("M1_bytes_carrier", "iot/f04_transport.py",
  "if type(self.raw_payload) is not bytes:",
  "if False and type(self.raw_payload) is not bytes:"),
 ("M2_broker_claim", "iot/f04_principal.py",
  "    if context.is_network_authenticated():",
  "    if False and context.is_network_authenticated():"),
 ("M3_sim_env_guard", "iot/f04_transport.py",
  "        if environment != 'sim':\n            raise TransportRefused(\n                'the simulation transport is only usable in the sim environment; '\n                'it is not a production ingress')",
  "        if False:\n            raise TransportRefused('unreachable')"),
 ("M4_cwd_preflight", "iot/f04_gateway.py",
  "            if Path(cwd).resolve() != root.resolve():",
  "            if False and Path(cwd).resolve() != root.resolve():"),
 ("M5_f01_precheck", "iot/f04_gateway.py",
  """            F01.validate_message(delivery.raw_payload,
                                 expected_deployment=F01.Deployment('simulation',
                                                                    self._environment),
                                 expected_protocol_version=F01.PROTOCOL_VERSION_V3)
        except F01.ContractRejected as exc:
            return self._refusal(GatewayRefusal(
                'structure', 'f01_validation_failed', boundary='f01_contracts',
                detail=str(exc)[:200], side_effect_attempted=False))""",
  """            pass
        except F01.ContractRejected as exc:
            return self._refusal(GatewayRefusal(
                'structure', 'f01_validation_failed', boundary='f01_contracts',
                detail=str(exc)[:200], side_effect_attempted=False))"""),
 ("M6_dispatch_bypass", "iot/f04_gateway.py",
  "        if not hasattr(claim, 'command') or not hasattr(claim, 'attempt_no'):",
  "        if False:"),
 ("M7_wrong_kind_routing", "iot/f04_gateway.py",
  "        if delivery.delivery_kind not in ('telemetry', 'heartbeat'):",
  "        if False:"),
 ("M8_principal_environ", "iot/f04_principal.py",
  """        raise PrincipalRefused(
            f'principal environment {context.environment!r} does not match the '
            f'ingress environment {environment!r}')

    principal = SyntheticPrincipal(""",
  """        pass

    principal = SyntheticPrincipal("""),
 # ---- NEW: guards introduced by CP01-R1 ----
 ("R1_receipt_authority", "iot/f04_gateway.py",
  """        try:
            projection = self._coordinator.expected_authority(
                message.body.command_id)
            return self._admit_receipt_ordered(""",
  """        try:
            projection = {'node_id': message.node_id, 'session_id': message.session_id,
                          'boot_id': message.boot_id, 'binding_revision':
                          message.binding_revision, 'missing': [], 'f02_supplied': []}
            return self._admit_receipt_ordered("""),
 ("R2_f02_current_revalidation", "iot/f04_connected_authority.py",
  """        if self._executor is None:
            raise ReconciliationRequired(ReconciliationCharge(
                node_id=node_id, subject='f02_authority_unavailable',""",
  """        if True:  # mutation: pretend authority was established without asking F02
            return AuthorityState(node_id=node_id, session_id=session_id or 's1',
                                  boot_id='b1', credential_version=1,
                                  binding_revision=1, principal_ref='principal',
                                  generation=generation)
        if self._executor is None:
            raise ReconciliationRequired(ReconciliationCharge(
                node_id=node_id, subject='f02_authority_unavailable',"""),
 ("R3_claim_validation", "iot/f04_gateway.py",
  """        if claim.owner_token != owner_token:""",
  """        if False:"""),
 ("R4_issued_wire_binding", "iot/f04_gateway.py",
  """        if digest != row[1] or row[1] != row[2]:""",
  """        if False:"""),
 ("R5_unknown_nonretry", "iot/f04_gateway.py",
  """        except outbox.DispatchInterrupted:""",
  """        except outbox.DispatchFailure:"""),
 ("R6_startup_enforcement", "iot/f04_gateway.py",
  """        if enforce_preflight:""",
  """        if False:"""),
 ("R7_post_consumption_recheck", "iot/f04_connected_authority.py",
  """            if state.evidence() != after.evidence():""",
  """            if False:"""),
 ("R8_topic_correspondence", "iot/f04_gateway.py",
  """        expected_topic = self._up_topic_for(message.node_id)""",
  """        expected_topic = None"""),
 # ---- NEW in CP02: the trust/connected guards ----
 ("C1_lease_ordering", "iot/f04_connected_authority.py",
  """            if state.evidence() != after.evidence():""",
  """            if False:"""),
 ("C2_complete_projection", "iot/f04_gateway.py",
  """        from iot.f04_connected_authority import ReconciliationCharge

        authority = state['authority']""",
  """        from iot.f04_connected_authority import ReconciliationCharge
        return  # mutation: remove the correspondence check entirely
        authority = state['authority']"""),
 ("C3_caller_frame_refused", "iot/f04_gateway.py",
  """        if wire_frame is not None:""",
  """        if False:"""),
 ("C4_attestation_single_use", "iot/f04_broker_verifier.py",
  """            if attestation_id in self._redeemed:""",
  """            if False:"""),
 ("C5_attestation_required", "iot/f04_principal.py",
  """        attestation_id = context.provenance.get(ATTESTATION_KEY)""",
  """        attestation_id = 'att-forged-by-mutation'"""),
 ("C6_broker_decision_required", "iot/f04_broker_verifier.py",
  """        if evidence.broker_authenticated is None:""",
  """        if False:"""),
 ("C7_mutual_tls_required", "iot/f04_broker_verifier.py",
  """        if not evidence.mutual_tls:""",
  """        if False:"""),
 ("C8_enrollment_required", "iot/f04_broker_verifier.py",
  """            if mapping is None:""",
  """            if False:"""),
 ("C9_expiry_is_remaining_lifetime", "iot/f04_transport.py",
  """        if remaining <= 0:""",
  """        if False:"""),
 ("C10_command_kind_is_command", "iot/f04_gateway.py",
  """            frame = OutboundFrame.for_command(
                raw_payload=payload, topic=self._topic,
                expires_at_utc=row[3], now_utc=now_utc)""",
  """            frame = OutboundFrame(raw_payload=payload, topic=self._topic,
                                  delivery_kind='telemetry')"""),
 ("C11_broker_env_separate", "iot/f04_principal.py",
  """        if environment != BROKER_ENVIRONMENT:""",
  """        if False:"""),
 ("C12_journal_username_required", "iot/f04_mqtt_principal.py",
  """        if username is None:""",
  """        if False:"""),
]

results = []
for name, rel, old, new in MUTANTS:
    if WORK.exists(): shutil.rmtree(WORK)
    shutil.copytree(SRC, WORK, ignore=shutil.ignore_patterns('__pycache__', '.git'))
    f = WORK / rel
    text = f.read_text()
    if old not in text:
        results.append({"mutant": name, "file": rel, "status": "NOT_APPLIED",
                        "note": "anchor not found"}); continue
    f.write_text(text.replace(old, new, 1))
    env = dict(os.environ, AGRISENSE_DB_PATH="/tmp/f04r1-mut-probe.sqlite3",
               TMPDIR="/tmp/a3-tmp", PYTHONDONTWRITEBYTECODE="1",
               PYTHONPATH=str(WORK) + ":/home/user/f04-broker-venv/lib/python3.12/site-packages")
    try:
        p = subprocess.run([PY, "-B", "-m", "pytest", "-p", "no:cacheprovider", "-q",
                            *MODULES], cwd=WORK, capture_output=True, text=True,
                           env=env, timeout=900)
        rc, out = p.returncode, p.stdout
    except subprocess.TimeoutExpired:
        rc, out = 124, "TIMEOUT"
    tail = out.strip().splitlines()[-1] if out.strip() else "(no output)"
    # ANTI-FALSE-KILL. A non-zero exit caused by a collection error kills every
    # mutant for the wrong reason and would be reported as a full sweep. Kills only
    # count when tests actually RAN and failed; a run that collected nothing is a
    # harness defect and is reported as such, never as a killed mutant.
    import re as _re
    ran = _re.search(r"(\d+) (?:passed|failed)", out)
    collection_error = ('no tests ran' in out) or ('ERROR collecting' in out) \
        or ('file or directory not found' in out)
    if rc == 0:
        status = "SURVIVED"
    elif collection_error or ran is None:
        status = "INVALID_FAILURE"
    else:
        status = "KILLED"
    results.append({"mutant": name, "file": rel, "status": status,
                    "exit_code": rc, "summary": tail})

pathlib.Path("/tmp/f04cp02_mutation_results.json").write_text(json.dumps(results, indent=2))
from collections import Counter
c = Counter(r['status'] for r in results)
print(f"\nTOTAL={len(results)} " + " ".join(f"{k}={v}" for k, v in sorted(c.items())))
