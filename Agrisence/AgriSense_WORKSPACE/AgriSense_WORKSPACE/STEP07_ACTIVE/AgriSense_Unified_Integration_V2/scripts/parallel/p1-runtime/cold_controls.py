"""Disposable cold protocol discriminators. No native runtime is installed."""
import json
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace

from cold_recovery import BASE, IDS, Cold, atomic, executable, predecessor, protect
from recover_runtime import Blocked, ROOT, assert_freeze, require_storage, verified
from verified_wheels import parse_candidate


def main():
    results={}
    def check(name,fn,match=None):
        try:
            outcome=fn()
            results[name]={'pass':match is None and bool(outcome),'actual':str(outcome)}
        except (Blocked,OSError,ValueError) as exc:
            results[name]={'pass':match is not None and match in str(exc),'actual':str(exc)}
    with tempfile.TemporaryDirectory(prefix='p1-cold-controls-') as tmp:
        t=Path(tmp); dirs=[t/x for x in ('runtime','broker','evidence')]
        for d in dirs:
            d.mkdir(mode=0o700)
        r,q,e=dirs
        repo=next(p for p in ROOT.parents if (p/'.git').exists())
        args=SimpleNamespace(prefix=r,broker=q,evidence=e,entry=BASE,input_cache=None,operation='recover')
        c=Cold(args,repo); c.scratch=t; c.stage='C05'; c.logs=[]
        c.env=dict(PATH='/usr/bin:/bin',HOME=tmp); c.deadline=time.monotonic()+20
        check('exact_order',lambda:all(predecessor(stage,IDS[:i]) is None for i,stage in enumerate(IDS)))
        check('missing_prerequisite',lambda:predecessor('C03',['C01']),'missing prerequisite')
        check('wrong_target',lambda:protect([r,r/'inside']),'overlaps')
        check('working_runtime_protection',lambda:protect([Path('/home/user/p1-runtime/candidate-p102/venv')]),'overlaps')
        check('insufficient_storage',lambda:require_storage(r,1<<90),'insufficient storage')
        (r/'archive').write_bytes(b'fixture'); (r/'escape').symlink_to('/dev/null')
        check('input_digest_mismatch',lambda:verified(r,'archive','0'*64),'identity mismatch')
        check('cache_symlink_rejected',lambda:verified(r,'escape','0'*64),'unexpected symlink')
        check('wheel_origin_rejected',lambda:parse_candidate({'pin':'demo==1.0','url':'https://example.org/packages/ab/w.whl','filename':'w.whl','sha256':'0'*64}),'unapproved wheel origin')
        check('incorrect_freeze',lambda:assert_freeze(b'bad',{'freeze':'expected'}),'freeze mismatch')
        (r/'marker').write_text('PASS\n')
        check('invalid_completion_marker',lambda:c.write_marker(r,'marker'),'invalid stage marker')
        (r/'venv/bin').mkdir(parents=True); (r/'venv/bin/python').symlink_to('/usr/bin/python3')
        check('historical_interpreter_substitution',lambda:executable(r),'does not resolve into this target')
        check('failed_stage_exit_propagates',lambda:c.call('/usr/bin/false'),'exit 1')
        check('actual_nonzero_recorded',lambda:c.logs[-1]['exit']==1)
        stub=r/'deps'; stub.mkdir(); (stub/'incomplete').touch()
        check('unclaimed_outputs_preserved',lambda:c.quarantine('C05',r,('deps',),None),'unclaimed outputs')
        atomic(e/'C05.attempt.json',dict(attempt_started=True,contract=c.contract,status='FAIL'))
        pending=c.stage_receipt('C05.attempt')
        check('interrupted_stage_is_not_complete',lambda:c.stage_receipt('C05') is None and pending['status']=='FAIL')
        saved=c.quarantine('C05',r,('deps',),pending)
        check('quarantine_rollback_preserves_bytes',lambda:not stub.exists() and (Path(saved[0])/'0-deps/incomplete').exists())
        check('resume_selects_first_missing_stage',lambda:predecessor('C05',IDS[:4]) is None)
        # Actual successful command is reused by the stage only after its live check.
        c.build_tools_live=lambda:c.call('/usr/bin/true')
        check('resume_reuse_validates_live',lambda:c.execute('C04',{'status':'PASS'},{})=={'action':'REUSE'} and c.logs[-1]['exit']==0)
        for p in c.broker_paths():
            p.parent.mkdir(parents=True,exist_ok=True); p.touch()
        c.call=lambda *args,**kw:'mosquitto version 1.0' if args[1:]==('-h',) else ''
        check('broker_version_mismatch',c.broker_live,'version mismatch')
        c.call=lambda *args,**kw:'mosquitto version 2.0.23' if args[1:]==('-h',) else 'libssl.so.3 => /usr/lib/system.so'
        check('broker_native_linkage_mismatch',c.broker_live,'linkage mismatch')
        c.p=r/'venv/bin/python'; c.lock['freeze']='\n'.join(f'fixture{i}==1' for i in range(123))+'\n'
        c.call=lambda *args,**kw:c.lock['freeze']
        import cold_recovery
        real=cold_recovery.executable
        try:
            cold_recovery.executable=lambda prefix:c.p
            pth=r/'venv/lib/python3.12/site-packages/distutils-precedence.pth'; pth.parent.mkdir(parents=True); pth.write_text('wrong')
            check('wrong_pth',c.packages_live,'identity mismatch')
        finally:
            cold_recovery.executable=real
        atomic(e/'target.json',dict(runtime=str(r),broker=str(q),entry='0'*40,contract=c.contract))
        c.a.operation='resume'
        check('historical_target_identity_substitution_rejected',c.run,'resume target/contract mismatch')
    print(json.dumps(results,indent=2))
    return 0 if all(x['pass'] for x in results.values()) else 1


if __name__=='__main__':
    raise SystemExit(main())
