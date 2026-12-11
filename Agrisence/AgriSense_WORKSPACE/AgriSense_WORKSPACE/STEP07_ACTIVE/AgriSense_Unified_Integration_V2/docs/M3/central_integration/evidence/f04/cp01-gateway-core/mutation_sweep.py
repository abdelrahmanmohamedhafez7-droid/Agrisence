"""Apply targeted mutations to the NEW F04 guards on a scratch copy only."""
import json, os, shutil, subprocess, sys, pathlib

SRC = pathlib.Path("/home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/"
                   "STEP07_ACTIVE/AgriSense_Unified_Integration_V2")
WORK = pathlib.Path("/tmp/a3-tmp/f04-mut")
PY = "/home/user/agrisence-a3/runtime/venv/bin/python"

MUTANTS = [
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
 ("M6_dispatch_outcome", "iot/f04_gateway.py",
  """        try:
            result = self._transport.dispatch(frame)
        except TransportError as exc:
            return {'outcome': 'unavailable', 'reason': str(exc)[:200],
                    'verdict_class': 'transport', 'physical_delivery': False}
        return {'outcome': result.outcome, 'reason': result.reason,""",
  """        try:
            result = self._transport.dispatch(frame)
            return {'outcome': 'dispatched', 'reason': '', 'verdict_class': 'transport',
                    'physical_delivery': False}
        except TransportError as exc:
            return {'outcome': 'unavailable', 'reason': str(exc)[:200],
                    'verdict_class': 'transport', 'physical_delivery': False}
        return {'outcome': result.outcome, 'reason': result.reason,"""),
 ("M7_wrong_kind_routing", "iot/f04_gateway.py",
  "        if delivery.delivery_kind not in ('telemetry', 'heartbeat'):",
  "        if False:"),
 ("M8_principal_environ", "iot/f04_principal.py",
  "    if context.environment != environment:",
  "    if False and context.environment != environment:"),
]

results = []
for name, rel, old, new in MUTANTS:
    if WORK.exists(): shutil.rmtree(WORK)
    shutil.copytree(SRC, WORK, ignore=shutil.ignore_patterns('__pycache__','.git','node_modules'))
    f = WORK / rel
    text = f.read_text()
    if old not in text:
        results.append({"mutant": name, "file": rel, "status": "NOT_APPLIED",
                        "note": "anchor not found"}); continue
    f.write_text(text.replace(old, new, 1))
    env = dict(os.environ, AGRISENSE_DB_PATH="/tmp/f04-mut-probe.sqlite3",
               TMPDIR="/tmp/a3-tmp", PYTHONDONTWRITEBYTECODE="1")
    p = subprocess.run([PY, "-B", "-m", "pytest", "-p", "no:cacheprovider", "-q",
                        "tests/test_f04_transport.py", "tests/test_f04_authority.py",
                        "tests/test_f04_gateway.py", "tests/test_f04_causal_controls.py"],
                       cwd=WORK, capture_output=True, text=True, env=env, timeout=600)
    tail = p.stdout.strip().splitlines()[-1] if p.stdout.strip() else "(no output)"
    status = "KILLED" if p.returncode != 0 else "SURVIVED"
    results.append({"mutant": name, "file": rel, "status": status,
                    "exit_code": p.returncode, "summary": tail})

print(json.dumps(results, indent=2))
killed = sum(1 for r in results if r['status']=='KILLED')
print(f"\nTOTAL={len(results)} KILLED={killed} SURVIVED={sum(1 for r in results if r['status']=='SURVIVED')} NOT_APPLIED={sum(1 for r in results if r['status']=='NOT_APPLIED')}")
