"""TEST-ONLY authority/prevalidated claim fixtures; never production config."""
from dataclasses import replace
import json
from pathlib import Path

def fixture(m, which='v3-command_pump'):
    p=Path(__file__).resolve().parents[2]
    # Accepted CP02 vector already verified there, NOT a strict validator run here.
    wrapper=json.loads((p/'vectors/valid'/f'{which}.wire').read_bytes())
    c=wrapper['content'];b=c['body']
    command=m.Command(command_id=b['command_id'],operation_id=b['operation_id'],operation_version=b['operation_version'],resource=b['resource_key'],intent=b['intent'],parameters=tuple(b['parameters'].items()),digest=wrapper['sha256'],expires=100.0,parsed_f01_and_digest_verified=True)
    context=m.Context(synthetic_fixture=True,authority=True,recipient=True,configured=True,safe=True,flow_valid=True,tank_valid=True,feedback_valid=True,mechanism_reviewed=True,network=True,sc01=True,sc02=True,sc03=True,sc04=True,ttl=True)
    ref=m.Reference(context=context);ref.boot()
    return ref,command
