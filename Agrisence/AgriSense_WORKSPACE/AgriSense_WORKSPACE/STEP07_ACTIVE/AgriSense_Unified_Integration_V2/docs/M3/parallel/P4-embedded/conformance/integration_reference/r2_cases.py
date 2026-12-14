"""R2 finite boundary regressions; imported with explicit shared test registry."""
import copy,subprocess,importlib.metadata
from unittest.mock import patch
from pathlib import Path

def register(base):
    case=base.case;need=base.need;obs=base.OBSERVATIONS
    layer='L4_SYNTHETIC_HOST_COMPOSITION'
    def main(x):return base.main(x)
    def mapped(b,x,r,id='v3-command_pump',raw=None):return b.main(raw if raw is not None else x.vector(id)[0],x.vector(id)[1],r.context,1)
    def cammap(b,x,r):return b.camera(x.camera_wire(),'f01-msg/3.0',r.context,'camera-credential-1',b.c.CAMERA)
    def handoffs(r):return sum(action!='LOCAL_PROTECTION_REQUIRED'for _,action,_ in r.hal.requests)
    def note(r=None,cam=None,**extra):
        obs.update(extra)
        if r is not None:obs.update(main_handoffs=handoffs(r),main_hal_requests=copy.deepcopy(r.hal.requests))
        if cam is not None:obs.update(camera_capture_requests=len(cam.capture_adapter.requests),camera_upload_requests=len(cam.upload_adapter.requests),camera_entries=len(cam.journal.entries),camera_clock=cam.clock.now)
    @case('INT01_MAIN_DUPLICATE_ACROSS_WIRE_PROCESSING',layer)
    def duplicate(x):
        b,r,c=main(x);first=r.admit(c);q,d=mapped(b,x,r);second=q.admit(d);note(q,first=first,second=second)
        need(first=='MOCK_HANDOFF_ONLY'and second=='DUPLICATE_NO_OUTPUT'and handoffs(r)+ (handoffs(q)if q is not r else 0)==1,'raw main duplicate preserves one handoff')
        need(q is r and q.journal is r.journal,'main reference and journal identity retained')
    @case('INT01_MAIN_CONFLICT_ACROSS_WIRE_PROCESSING',layer)
    def conflict(x):
        b,r,c=main(x);r.admit(c)
        raw=x.derived('v3-command_pump',body_changes={'operation_version':2})
        original=b.validate(*x.vector('v3-command_pump'));changed=b.validate(raw,'f01-msg/3.0')
        need(changed.body.command_id==original.body.command_id and changed.content_sha256!=original.content_sha256,'actual JCS digest changes conflicting command')
        try:b.f.correlate_command_claims(changed,b.validate(*x.vector('v3-result_pump')))
        except b.f.ContractRejected:pass
        else:raise AssertionError('conflicting digest must not correlate')
        q,d=mapped(b,x,r,raw=raw);status=q.admit(d);note(q,status=status)
        need(status=='CONFLICT'and handoffs(q)==1,'raw main conflict preserves one handoff')
    @case('INT01_MAIN_LATCH_PRESERVATION',layer)
    def latch(x):
        b,r,c=main(x);r.admit(c);r.protect(c.resource,'R2 latch');q,d=mapped(b,x,r);status=q.admit(d);note(q,status=status)
        need(status=='LOCAL_PROTECTION_LATCHED'and c.resource in q.cutoff_required and handoffs(q)==1,'raw boundary preserves local protection')
    @case('INT01_MAIN_RESTART_WITH_UNRESOLVED_STATE',layer)
    def restart(x):
        b,r,c=main(x);r.admit(c);before=r.snapshot();q=b.restart_main();q,d=mapped(b,x,q);status=q.admit(d);note(q,status=status)
        need(q is not r and q.snapshot()['journal_identity']==before['journal_identity']and q.snapshot()['clock_identity']==before['clock_identity'] and handoffs(q)==0 and status=='LOCAL_PROTECTION_LATCHED','explicit main recovery no replay')
    @case('INT01_CAMERA_DUPLICATE_ACROSS_WIRE_PROCESSING',layer)
    def camdup(x):
        b=x.Bridge();r,c=x.capture_fixture(b);first=r.admit(c);r.capture(c.capture_id);q,d=cammap(b,x,r);second=q.admit(d);q.capture(d.capture_id);note(cam=q,first=first,second=second)
        need(q is r and q.journal is r.journal and second=='DUPLICATE_NO_OUTPUT'and len(q.capture_adapter.requests)==1 and len(q.journal.entries)==1,'raw camera duplicate preserves one capture')
    @case('INT01_CAMERA_REFUSAL_HISTORY',layer)
    def refusal(x):
        b,r,c=base.camera(x,'refused');saved=copy.deepcopy(r.journal.entries);q,d=cammap(b,x,r);status=q.admit(d);receipt_status=q.receipt(base.receipt(b,r,c));note(cam=q,status=status,receipt_status=receipt_status)
        need(status=='DUPLICATE_NO_OUTPUT'and receipt_status=='CONTRADICTORY_RECEIPT'and q.journal.entries[c.capture_id]['upload_outcome']=='refused'and len(q.upload_adapter.requests)==1,'raw camera refusal survives repeated wire')
        need(saved[c.capture_id]['attempt_history']==q.journal.entries[c.capture_id]['attempt_history'],'refusal attempt history preserved')
    @case('INT01_CAMERA_CLOCK_PRESERVATION',layer)
    def clock(x):
        b=x.Bridge();r,c=x.capture_fixture(b);r.clock.now=1767348061;need(r.admit(c)=='EXPIRED','setup expired camera request')
        q,d=cammap(b,x,r);status=q.admit(d);note(cam=q,status=status)
        need(q.clock is r.clock and q.clock.now==1767348061 and status=='EXPIRED','raw camera mapping cannot reset qualified clock')
        q.clock.now=1767348059;z,e=cammap(b,x,q);need(z.admit(e)=='CLOCK','raw camera rollback cannot renew eligibility')
    @case('INT01_CAMERA_RESTART_WITH_UNRESOLVED_STATE',layer)
    def camrestart(x):
        b,r,c=base.camera(x,'handed');saved=copy.deepcopy(r.journal.entries);before=r.snapshot();q=b.restart_camera();q,d=cammap(b,x,q);status=q.admit(d);note(cam=q,status=status)
        need(q is not r and q.snapshot()['journal_identity']==before['journal_identity']and q.snapshot()['clock_identity']==before['clock_identity'] and not q.capture_adapter.requests and not q.upload_adapter.requests and q.journal.entries==saved and q.states[c.capture_id]=='UNCERTAIN','explicit camera recovery no replay')
    @case('INT01_RESOURCE_ISOLATION',layer)
    def resources(x):
        b,r,c=main(x);r.admit(c)
        for id in ('v3-command_window_a','v3-command_window_b'):
            q,d=mapped(b,x,r,id);need(q is r and q.admit(d)=='MOCK_HANDOFF_ONLY','all resources share main session journal')
        r.protect(b.a.A,'A only');q,d=mapped(b,x,r,'v3-command_window_b');status=q.admit(d);note(q,status=status)
        need(handoffs(q)==3 and set(q.journal.entries)=={'sim-c-p','sim-c-a','sim-c-b'}and b.a.A in q.cutoff_required and b.a.B not in q.cutoff_required,'pump A B independent state')
        cam,cc=x.capture_fixture(b);need(cam.journal is not r.journal and not cam.journal.entries and handoffs(r)==3,'main camera journals independent')
    @case('INT01_SESSION_ISOLATION',layer)
    def sessions(x):
        b,r,c=main(x);r.admit(c);r.protect(c.resource,'isolated');other,s,d=main(x);status=s.admit(d);note(s,status=status)
        need(s is not r and s.journal is not r.journal and s.clock is not r.clock and status=='MOCK_HANDOFF_ONLY'and c.resource in r.cutoff_required and not s.cutoff_required,'explicit independent sessions not recovery')
    @case('INT01_CONTEXT_CHANGE_NO_RESET',layer)
    def context(x):
        uninit=x.Bridge()
        for action in (lambda:uninit.main(*x.vector('v3-command_pump'),x.main_context(uninit.a),1),lambda:uninit.camera(x.camera_wire(),'f01-msg/3.0',x.camera_context(uninit.c),'camera-credential-1',uninit.c.CAMERA),uninit.restart_main,uninit.restart_camera):
            try:action()
            except x.MappingUnavailable:pass
            else:raise AssertionError('uninitialized state cannot become permissive')
        b,r,c=main(x);r.admit(c);r.protect(c.resource,'retain');journal=r.journal
        try:b.main(*x.vector('v3-command_pump'),x.main_context(b.a),1)
        except x.MappingUnavailable:pass
        else:raise AssertionError('replacement context must be refused')
        for action in (lambda:b.initialize_main(x.main_context(b.a),b.a.Clock(now=x.NOW)),lambda:b.main(*x.vector('v3-command_pump'),None,1)):
            try:action()
            except x.MappingUnavailable:pass
            else:raise AssertionError('missing context or reinit must be refused')
        q,d=mapped(b,x,r);need(q is r and q.journal is journal and q.admit(d)=='LOCAL_PROTECTION_LATCHED','context injection cannot erase obligations')
        cam,cc=x.capture_fixture(b);cam.admit(cc);cj=cam.journal
        try:b.camera(x.camera_wire(),'f01-msg/3.0',x.camera_context(b.c),'camera-credential-1',b.c.CAMERA)
        except x.MappingUnavailable:pass
        else:raise AssertionError('camera replacement context must be refused')
        z,e=cammap(b,x,cam);note(q,z);need(z is cam and z.journal is cj and z.admit(e)=='DUPLICATE_NO_OUTPUT','camera context injection cannot reset history')
    @case('INT02_ACCEPTED_JOURNEY_TRACEABILITY',layer)
    def journeys(x):
        rows=json_load(x.P/'evidence/CP01_R3_JOURNEY_ROUTING_MATRIX.json')['rows'];design=json_load(x.P/'safety/JOURNEY_ACTUATION_ELIGIBILITY_MATRIX.json')['rows']
        need({r['journey']for r in rows}=={'J1','J2','J3','J4','J5','J6'},'six accepted journey identities')
        need({(r['environment'],r['scenario'])for r in rows}=={(e,s)for e in ('open_field','greenhouse')for s in ('plant_selected_crop','recommend_crop','monitor_existing_crop')},'all material environment scenario distinctions')
        for row,d in zip(rows,design):
            need((row['journey'],row['environment'],row['scenario'],row['plan'])==(d['journey'],d['environment'],d['scenario'],d['accepted_plan']),'immutable census design agreement')
            j=row['journey'];monitor=row['scenario']=='monitor_existing_crop'
            for irrigation,climate in ((False,False),(True,False),(False,True),(True,True)):
                route=x.journey_route(j,irrigation_branch=irrigation,climate_branch=climate)
                pump=monitor and 'rule4'in row['plan'] and irrigation;window=monitor and row['environment']=='greenhouse'and 'rule3'in row['plan']and climate
                need(route['pump']==pump and route['windows']==window,'route agrees with accepted independent rule applicability')
                need(x.journey_permits_mock(j,'pump',irrigation)==pump and x.journey_permits_mock(j,'window_a',climate)==window,'helper agrees with accepted journey matrix')
                b,r,c=main(x);r.context.authority=route['pump'];status=r.admit(c);need(status==('MOCK_HANDOFF_ONLY'if pump else'AUTHORITY'),'journey route only synthetic local predicate')
                route2=x.journey_route(j,irrigation_branch=irrigation,climate_branch=climate,image=True,model_evidence={'crop':'tomato','registered':True,'model_version':'fixture-only','provenance':'explicit_synthetic_fixture'})
                need((route2['pump'],route2['windows'])==(pump,window),'optional disease never grants control')
            need(not x.disease_applicable(j,'tomato')and not x.disease_applicable(j,'pepper',{'crop':'pepper','registered':True,'model_version':'x','provenance':'explicit_synthetic_fixture'}),'no universal disease registry inferred')
            need(not route['physical_authorized']and not d['physical_authorized'],'journey never physical authority')
            for crop in ('tomato','cucumber','pepper'):
                fixture={'crop':crop,'registered':True,'model_version':'conditional-fixture','provenance':'explicit_synthetic_fixture'}
                supported=monitor and 'rule5'in row['plan']and crop in row['models'].split(' only where registered;',1)[0].split('/')
                need(x.disease_applicable(j,crop,fixture)==supported,'crop scope tied to immutable model census not universal registry')
        obs['journeys_compared']=6;obs['independent_branch_combinations']=24
    def prereq_case(id,inject,expected,message):
        @case('PREREQ_'+id,'L1_SOURCE_AND_PACKAGE_INTEGRITY')
        def test(x):
            with inject(x):
                try:x.bootstrap()
                except expected(x) as e:need(message in str(e),'structured prerequisite '+id);obs['actual_exception']=type(e).__name__;obs['actual_message']=str(e)
                else:raise AssertionError('control did not discriminate '+id)
    def missing_import(x):
        import builtins
        orig=builtins.__import__
        def call(name,*a,**kw):
            if name=='rfc8785':raise ModuleNotFoundError('finite missing RFC control')
            return orig(name,*a,**kw)
        return patch('builtins.__import__',side_effect=call)
    prereq_case('MISSING_RFC8785',missing_import,lambda x:x.PrerequisiteUnavailable,'rfc8785 missing')
    prereq_case('WRONG_RFC8785_VERSION',lambda x:patch.object(x.importlib.metadata,'version',return_value='0.0-control'),lambda x:x.PrerequisiteUnavailable,'version unsupported')
    def missing_git(x):return patch.object(x.subprocess,'check_output',side_effect=FileNotFoundError('finite Git control'))
    prereq_case('MISSING_GIT_EXECUTABLE',missing_git,lambda x:x.PrerequisiteUnavailable,'Git executable unavailable')
    def git_error(x,match):
        orig=x.subprocess.check_output
        def call(argv,*a,**kw):
            if match(argv):raise subprocess.CalledProcessError(128,argv,stderr=b'finite missing object/context control')
            return orig(argv,*a,**kw)
        return patch.object(x.subprocess,'check_output',side_effect=call)
    prereq_case('INVALID_REPOSITORY',lambda x:git_error(x,lambda a:'--show-toplevel'in a),lambda x:x.PrerequisiteUnavailable,'Git context/object unavailable')
    prereq_case('MISSING_BASE_OBJECT',lambda x:git_error(x,lambda a:any(s.startswith(x.BASE+':')for s in a)),lambda x:x.PrerequisiteUnavailable,'Git context/object unavailable')
    prereq_case('MISSING_ACCEPTED_ENTRY',lambda x:git_error(x,lambda a:any(s.startswith('ace3699447c407981b04b54a3f88ece5f962dd09:')for s in a)),lambda x:x.PrerequisiteUnavailable,'Git context/object unavailable')
    def source_fault(x,missing):
        orig=Path.read_bytes
        def call(path):
            if str(path).endswith('/iot/f01_contracts.py'):
                if missing:raise FileNotFoundError('finite missing source control')
                return orig(path)+b'\n# finite tamper control\n'
            return orig(path)
        return patch.object(Path,'read_bytes',call)
    prereq_case('MISSING_WORKTREE_SOURCE',lambda x:source_fault(x,True),lambda x:x.PrerequisiteUnavailable,'worktree source unavailable')
    prereq_case('SOURCE_MISMATCH',lambda x:source_fault(x,False),lambda x:x.IntegrityMismatch,'validator mismatch')

def json_load(path):
    import json
    return json.loads(path.read_text())
