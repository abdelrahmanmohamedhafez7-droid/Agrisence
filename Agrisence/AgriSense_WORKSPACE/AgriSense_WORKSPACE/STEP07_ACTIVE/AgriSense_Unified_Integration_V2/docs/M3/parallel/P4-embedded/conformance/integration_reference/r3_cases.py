"""Finite R3 synchronous ownership/verification cases, no accepted-model edits."""
import copy,tempfile,subprocess
from pathlib import Path

def git_fixture():
    td=tempfile.TemporaryDirectory(prefix='cp06r3-git-');root=Path(td.name)
    subprocess.run(['git','init','-q',str(root)],check=True,capture_output=True)
    (root/'fixture.txt').write_text('baseline\n')
    subprocess.run(['git','-C',str(root),'add','fixture.txt'],check=True,capture_output=True)
    subprocess.run(['git','-C',str(root),'-c','user.name=Synthetic fixture','-c','user.email=synthetic@example.invalid','commit','-qm','baseline'],check=True,capture_output=True)
    return td,root

def register(base):
    need=base.need;case=base.case;obs=base.OBSERVATIONS;layer='L4_SYNTHETIC_HOST_COMPOSITION'
    def main(x):return base.main(x)
    def camera(x,upload=None):return base.camera(x,upload)
    def remap_main(b,x,r,id='v3-command_pump'):return b.main(*x.vector(id),r.context,1)
    def record(old,current):
        a=old.snapshot();b=current.snapshot();obs.update(old_generation=a['generation'],current_generation=b['generation'],owner_generation=b['current_generation'],current_active=b['active'],same_journal=a['journal_identity']==b['journal_identity'],same_clock=a['clock_identity']==b['clock_identity'],old_hal_requests=a['hal_requests'],current_hal_requests=b['hal_requests'],old_capture_requests=len(a['capture_requests']),current_capture_requests=len(b['capture_requests']),old_upload_requests=len(a['upload_requests']),current_upload_requests=len(b['upload_requests']),journal_states={k:v.get('state',v.get('stage'))for k,v in b['journal_entries'].items()})
    def rejected(x,fn):
        try:fn()
        except x.StaleOperation:return True
        return False
    @case('INT05_MAIN_STALE_HANDLE_AFTER_RESTART',layer)
    def stale_main(x):
        b,old,cmd=main(x);current=b.restart_main();current.protect(cmd.resource,'current generation latch');_,newcmd=remap_main(b,x,current);need(current.admit(newcmd)=='LOCAL_PROTECTION_LATCHED','current protection remains effective')
        blocked=rejected(x,lambda:old.admit(cmd));record(old,current)
        need(blocked and not old.snapshot()['hal_requests'],'main stale handle rejected before HAL')
    @case('INT05_MAIN_STALE_PREMAPPED_COMMAND',layer)
    def premapped(x):
        b,old,cmd=main(x);current=b.restart_main();before=current.snapshot()['journal_entries'];blocked=rejected(x,lambda:current.admit(cmd));record(old,current)
        need(blocked and not current.snapshot()['hal_requests']and current.snapshot()['journal_entries']==before,'stale premapped operation rejected before admission')
    @case('INT05_CAMERA_STALE_CAPTURE_AFTER_RESTART',layer)
    def stalecapture(x):
        b=x.Bridge();old,cmd=x.capture_fixture(b);need(old.admit(cmd)=='RESERVED','setup reserved camera');capture=old.capture;current=b.restart_camera();before=current.snapshot()['journal_entries'];need(current.capture(cmd.capture_id)=='UNRESOLVED','recovered unresolved camera refuses capture');blocked=rejected(x,lambda:capture(cmd.capture_id));record(old,current)
        need(blocked and not old.snapshot()['capture_requests']and current.snapshot()['journal_entries']==before,'stale camera capture cannot mutate recovered journal')
    @case('INT05_CAMERA_STALE_UPLOAD_AFTER_RESTART',layer)
    def staleupload(x):
        b,old,cmd=camera(x);upload=old.upload;current=b.restart_camera();before=current.snapshot()['journal_entries'];blocked=rejected(x,lambda:upload(cmd.capture_id));record(old,current)
        need(blocked and not old.snapshot()['upload_requests']and not current.upload_adapter.requests and current.snapshot()['journal_entries']==before,'stale camera upload rejected before handoff')
    @case('INT05_CAMERA_STALE_RECEIPT_AFTER_RESTART',layer)
    def stalereceipt(x):
        b,old,cmd=camera(x,'handed');claim=base.receipt(b,old,cmd);receipt=old.receipt;current=b.restart_camera();before=current.snapshot()['journal_entries'];blocked=rejected(x,lambda:receipt(claim));record(old,current)
        need(blocked and current.snapshot()['journal_entries']==before,'stale receipt cannot mutate recovered journal')
        status=current.receipt(claim);obs['current_receipt_result']=status
        need(status=='DURABLE_CLAIM','current correlated receipt retains accepted CP05 reconciliation rules')
    @case('INT05_CURRENT_GENERATION_REMAINS_USABLE',layer)
    def current_usable(x):
        b,old,cmd=main(x);old.admit(cmd);current=b.restart_main();_,retry=remap_main(b,x,current);need(current.admit(retry)=='LOCAL_PROTECTION_LATCHED','recovery obligation cannot be bypassed')
        _,window=remap_main(b,x,current,'v3-command_window_b');need(current.admit(window)=='MOCK_HANDOFF_ONLY','current generation independent main resource usable')
        cam,cc=x.capture_fixture(b);cam.admit(cc);recovered=b.restart_camera();raw=x.derived('v3-capture_request',{'boot_id':'camera-boot-1'},{'capture_id':'r3-new-capture'},session='camera-session-1');h,n=b.camera(raw,'f01-msg/3.0',recovered.context,'camera-credential-1',b.c.CAMERA)
        sample=b.c.Sample();h.capture_adapter.sample=b.c.Sample(data=sample.data,declared_length=len(sample.data),declared_digest=b.c.digest(sample.data))
        need(h.admit(n)=='RESERVED'and h.capture(n.capture_id)=='CAPTURED_CLAIM'and h.states[cc.capture_id]=='UNCERTAIN','current camera generation usable without clearing recovery')
        record(cam,h);obs['current_main_handoffs']=sum(a!='LOCAL_PROTECTION_REQUIRED'for _,a,_ in current.hal.requests)
    @case('INT05_NODE_AND_SESSION_ISOLATION',layer)
    def isolation(x):
        b,old,cmd=main(x);cam,cc=x.capture_fixture(b);other,otherref,othercmd=main(x);current=b.restart_main()
        need(cam.admit(cc)=='RESERVED'and otherref.admit(othercmd)=='MOCK_HANDOFF_ONLY','main restart isolates camera and other explicit session')
        b.restart_camera();_,window=remap_main(b,x,current,'v3-command_window_a');need(current.admit(window)=='MOCK_HANDOFF_ONLY','camera restart does not retire main generation')
        record(old,current);obs['independent_camera_generation']=cam.snapshot()['generation'];obs['other_session_handoffs']=len(otherref.hal.requests)
    @case('INT05_MULTIPLE_RESTART_GENERATIONS',layer)
    def multiple(x):
        b,first,cmd=main(x);second=b.restart_main();_,cmd2=remap_main(b,x,second);third=b.restart_main();_,cmd3=remap_main(b,x,third);last=b.restart_main()
        need(all(rejected(x,lambda h=h,c=c:h.admit(c))for h,c in [(first,cmd),(second,cmd2),(third,cmd3)]),'all retired generations remain retired')
        _,fresh=remap_main(b,x,last);need(last.admit(fresh)=='MOCK_HANDOFF_ONLY','only latest generation admits valid independent activity')
        record(first,last);obs['retired_generations']=[h.snapshot()['generation']for h in (first,second,third)]
        cam,cc=x.capture_fixture(b);cam.admit(cc);retired=[]
        for _ in range(3):
            retired.append(cam.capture);cam=b.restart_camera()
        need(all(rejected(x,lambda fn=fn:fn(cc.capture_id))for fn in retired),'all retired camera generations remain retired')
        need(not cam.capture_adapter.requests and not cam.upload_adapter.requests and cam.states[cc.capture_id]=='UNCERTAIN','multiple camera recoveries do not replay')
        obs['current_camera_generation']=cam.snapshot()['generation']
    @case('INT05_FAILED_RESTART_FAIL_CLOSED',layer)
    def failedrestart(x):
        b,old,cmd=main(x);b.fail_next_restart('main')
        try:b.restart_main()
        except x.MappingUnavailable:pass
        else:raise AssertionError('restart fixture did not fail')
        blocked=rejected(x,lambda:old.admit(cmd));record(old,old)
        need(blocked and not old.snapshot()['hal_requests']and not old.snapshot()['active'],'failed restart cannot reactivate retired generation')
        recovered=b.restart_main();_,fresh=remap_main(b,x,recovered);need(recovered.admit(fresh)=='MOCK_HANDOFF_ONLY','explicit later recovery not implicit reactivation')
        cam,cc=x.capture_fixture(b);cam.admit(cc);capture=cam.capture;b.fail_next_restart('camera')
        try:b.restart_camera()
        except x.MappingUnavailable:pass
        else:raise AssertionError('camera restart fixture did not fail')
        before=cam.snapshot()['journal_entries'];need(rejected(x,lambda:capture(cc.capture_id))and cam.snapshot()['journal_entries']==before,'failed camera restart keeps old generation retired')
    @case('PREREQ_INT06_REAL_GIT_CLASSIFICATION','L1_SOURCE_AND_PACKAGE_INTEGRITY')
    def whitespace(x):
        td,root=git_fixture()
        try:
            need(x.checked_git(root,'diff','--check','HEAD')==b'','clean real whitespace check passes')
            (root/'fixture.txt').write_text('baseline  \n');actual=subprocess.run(['git','-C',str(root),'diff','--check','HEAD'],capture_output=True,text=True)
            try:x.checked_git(root,'diff','--check','HEAD')
            except x.VerificationFinding as e:
                obs.update(e.details);need(e.details['exit_code']==actual.returncode==2 and 'trailing whitespace'in e.details['stdout'],'real whitespace is failed verification not blocked')
            else:raise AssertionError('whitespace finding escaped failure classification')
            try:x.checked_git(root,'diff','--check','0'*40)
            except x.PrerequisiteUnavailable:need(True,'missing entry prerequisite remains blocked')
            else:raise AssertionError('missing entry did not block')
        finally:td.cleanup()
