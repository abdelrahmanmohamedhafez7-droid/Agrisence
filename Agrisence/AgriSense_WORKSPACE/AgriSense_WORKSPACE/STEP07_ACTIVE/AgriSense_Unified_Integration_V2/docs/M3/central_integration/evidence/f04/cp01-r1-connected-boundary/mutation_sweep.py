"""CP01-R1 mutation sweep: the 8 CP01 mutants + targeted mutants for the new guards.

Mutations apply to scratch copies only. The accepted worktree and every protected
blob are never mutated.
"""
import json, os, shutil, subprocess, pathlib

SRC = pathlib.Path("/home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/"
                   "STEP07_ACTIVE/AgriSense_Unified_Integration_V2")
WORK = pathlib.Path("/tmp/a3-tmp/f04r1-mut")
PY = "/home/user/agrisence-a3/runtime/venv/bin/python"
MODULES = ["tests/test_f04_transport.py", "tests/test_f04_authority.py",
           "tests/test_f04_gateway.py", "tests/test_f04_causal_controls.py",
           "tests/test_f04_connected_lifecycle.py"]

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
  "    if context.environment != environment:",
  "    if False and context.environment != environment:"),
 # ---- NEW: guards introduced by CP01-R1 ----
 ("R1_receipt_authority", "iot/f04_gateway.py",
  """        try:
            before = self._revalidate_receipt_authority(derived, message=message,
                                                        phase='pre_consumption')
        except ReceiptAuthorityRefused as exc:
            return self._refusal(exc.refusal)""",
  """        before = None"""),
 ("R2_f02_current_revalidation", "iot/f04_gateway.py",
  """        if self._executor is None:""",
  """        if True:  # mutation: pretend F02 authority was established
            _fake = type('S', (), {'node_id': message.node_id,
                                   'session_id': message.session_id,
                                   'boot_id': message.boot_id,
                                   'credential_version': 1,
                                   'binding_revision': message.binding_revision,
                                   'principal_ref': derived.principal.principal_ref})()
            return ReceiptAuthoritySnapshot(
                node_id=_fake.node_id, session_id=_fake.session_id,
                boot_id=_fake.boot_id, credential_version=1,
                binding_revision=_fake.binding_revision,
                principal_ref=_fake.principal_ref)
        if self._executor is None:"""),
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
 ("R7_post_consumption_recheck", "iot/f04_gateway.py",
  """        if before.evidence() != after.evidence():""",
  """        if False:"""),
 ("R8_topic_correspondence", "iot/f04_gateway.py",
  """        expected_topic = self._up_topic_for(message.node_id)""",
  """        expected_topic = None"""),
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
               PYTHONPATH=str(WORK))
    try:
        p = subprocess.run([PY, "-B", "-m", "pytest", "-p", "no:cacheprovider", "-q",
                            *MODULES], cwd=WORK, capture_output=True, text=True,
                           env=env, timeout=900)
        rc, out = p.returncode, p.stdout
    except subprocess.TimeoutExpired:
        rc, out = 124, "TIMEOUT"
    tail = out.strip().splitlines()[-1] if out.strip() else "(no output)"
    status = "KILLED" if rc != 0 else "SURVIVED"
    results.append({"mutant": name, "file": rel, "status": status,
                    "exit_code": rc, "summary": tail})

print(json.dumps(results, indent=2))
k = sum(1 for r in results if r['status'] == 'KILLED')
s = sum(1 for r in results if r['status'] == 'SURVIVED')
na = sum(1 for r in results if r['status'] == 'NOT_APPLIED')
print(f"\nTOTAL={len(results)} KILLED={k} SURVIVED={s} NOT_APPLIED={na}")
