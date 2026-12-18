"""GC-S16 CP01 probe — exercise the correspondence requirement on THIS interpreter.

Why this exists
---------------
The qualified runtime is absent from this sandbox (no /home/user/p1s10-{runtime,broker,
evidence}, no rfc8785/paho/fastapi on the host interpreter), and reconstruction or
dependency installation is prohibited. That blocks *qualification*, not arithmetic: the
correspondence requirement is a pure function with no imports at module scope, so the
production code path can be exercised here and the result reported for exactly what it is.

Every result below is stamped NON_QUALIFIED_INTERPRETER. It is not G01/S16 evidence of a
qualified run and must not be counted as one.

Run: /usr/bin/python3 _scratch/s16_cp01_probe.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

BACKEND = Path(__file__).resolve().parents[1] / (
    'Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/'
    'AgriSense_Unified_Integration_V2')
sys.path.insert(0, str(BACKEND))

from services.g01.connected_ingress import (  # noqa: E402
    ConnectedIngressRefused,
    require_authoritative_correspondence,
)

NODE = 'node-1'


def receipt(**over):
    value = {'node_id': NODE, 'device_id': 'principal', 'principal_ref': 'principal',
             'credential_version': 2, 'authority_revision': 4, 'binding_revision': 2,
             'farm': 'farm-1', 'plot': 'plot-1',
             'admission': {'boot_id': 'b2', 'session_id': 's2'}}
    value.update(over)
    return value


def frame(**over):
    claim = {'node_id': NODE, 'boot_id': 'b2', 'session_id': 's2', 'binding_revision': 2}
    claim.update(over)
    return SimpleNamespace(**claim)


def f02(**over):
    authority = {'node_id': NODE, 'boot_id': 'b2', 'session_id': 's2',
                 'credential_version': 2, 'binding_revision': 2}
    authority.update(over)
    return SimpleNamespace(**authority)


def refused(call):
    try:
        call()
    except ConnectedIngressRefused as exc:
        return exc
    return None


CASES = []


def case(name, *, expect, field=None, wire=None, **kwargs):
    CASES.append((name, expect, field, wire or {}, kwargs))


case('matched_delivery', expect='admit', f02_authority=f02())
case('s15_mismatched_revision', expect='refuse', field='binding_revision',
     wire={'binding_revision': 1})
case('wire_revision_ahead', expect='refuse', field='binding_revision',
     wire={'binding_revision': 3})
case('another_node', expect='refuse', field='node_id', wire={'node_id': 'node-two'})
case('superseded_session', expect='refuse', field='session_id', wire={'session_id': 's1'})
case('superseded_boot', expect='refuse', field='boot_id', wire={'boot_id': 'b1'})
case('f02_revision_disagrees', expect='refuse', field='binding_revision',
     f02_authority=f02(binding_revision=1))
case('f02_session_disagrees', expect='refuse', field='session_id',
     f02_authority=f02(session_id='s9'))
case('f02_credential_version_disagrees', expect='refuse', field='credential_version',
     f02_authority=f02(credential_version=1))
case('contradictory_scope', expect='refuse', field='resource_scope',
     f02_authority=f02(), f02_scope=('t1', 'farm-2', 'plot-1'))
case('matched_scope', expect='admit', f02_authority=f02(),
     f02_scope=('t1', 'FARM-1', 'Plot-1'))
case('scope_unavailable', expect='admit', f02_authority=f02())

results = []
for name, expect, field, wire, kwargs in CASES:
    call = lambda: require_authoritative_correspondence(  # noqa: E731
        receipt(), frame(**wire), **kwargs)
    refusal = refused(call)
    if expect == 'refuse':
        ok = refusal is not None and refusal.stage == 'correspondence' and (
            field is None or refusal.reason.startswith(field))
        detail = getattr(refusal, 'reason', 'ADMITTED (no refusal)')
    else:
        compared = call()
        if name == 'scope_unavailable':
            ok = compared['scope'] == 'NOT_COMPARED'
            detail = f"scope={compared['scope']}"
        elif name == 'matched_scope':
            ok = compared['scope'] == 'MATCHED'
            detail = f"scope={compared['scope']}"
        else:
            ok = refusal is None and 'f02.binding_revision' in compared['fields']
            detail = f"fields={len(compared['fields'])} scope={compared['scope']}"
    results.append({'case': name, 'expected': expect, 'passed': bool(ok),
                    'observed': detail})

summary = {
    'campaign': 'GC-S16 CP01 probe',
    'qualification': 'NON_QUALIFIED_INTERPRETER',
    'why': ('/home/user/p1s10-{runtime,broker,evidence} are absent and dependency '
            'installation is prohibited; this exercises the production function, it does '
            'not qualify the runtime'),
    'interpreter': sys.executable,
    'python_version': sys.version.split()[0],
    'backend_root': str(BACKEND),
    'cases': len(results),
    'passed': sum(1 for r in results if r['passed']),
    'failed': sum(1 for r in results if not r['passed']),
    'results': results,
}
print(json.dumps(summary, indent=2))
Path(__file__).with_name('s16_cp01_probe.json').write_text(
    json.dumps(summary, indent=2) + '\n', encoding='utf-8')
raise SystemExit(0 if summary['failed'] == 0 else 1)
