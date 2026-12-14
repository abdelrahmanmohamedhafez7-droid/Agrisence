"""Finite CP06 runner. Missing required runtime is BLOCKED, never a silent pass."""
import sys
sys.dont_write_bytecode=True
import argparse,hashlib,importlib.util,json,types
from pathlib import Path
P=Path(__file__).resolve().parents[2]
def load(path,name):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);sys.modules[name]=m;spec.loader.exec_module(m);return m
cases=load(Path(__file__).with_name('cases.py'),'cp06_cases')
r2=load(Path(__file__).with_name('r2_cases.py'),'cp06_r2_cases');r2.register(cases)
r3=load(Path(__file__).with_name('r3_cases.py'),'cp06_r3_cases');r3.register(cases)
MUTANTS=[
('force_authority','D2-STRUCTURE-NOT-AUTHORITY','ref=self.main_state(context)','ref=self.main_state(context);ref.context.authority=True','structural validity not authority'),
('camera_as_main','D1-CAMERA-MAIN-ISOLATION','node=msg.node_id,boot=msg.boot_id','node="sim-main-1",boot=msg.boot_id','camera identity cannot actuate'),
('cross_window_mapping','D1-WINDOWS-INDEPENDENT','resource=b.resource.resource_key','resource=self.a.A','window A/B wire ownership distinct'),
('expiry_replaced','D2-ABSOLUTE-EXPIRY',"expires=datetime.fromisoformat(b.expires_at.replace('Z','+00:00')).timestamp()","expires=NOW+100000",'device absolute expiry independent of TTL'),
('preplant_authorized','D5-SIX-JOURNEYS',"pump=monitor and 'rule4'in row['plan'] and irrigation_branch is True","pump=irrigation_branch is True",'preplant cannot authorize mock actuation'),
('notice_over_fault','D3-CORRELATED-RECEIPT-FAULT','def indicator_output(indicator):return indicator.update()',"def indicator_output(indicator):return ('YELLOW_NOTICE',False) if indicator.snapshot.critical else indicator.update()",'unresolved critical overrides receipt and healthy observation')]
MUTANTS.extend([
('INT01_fresh_main','INT01_MAIN_DUPLICATE_ACROSS_WIRE_PROCESSING','ref=self.main_state(context)','self._main=self.a.Reference(context=self._context(context),clock=self.a.Clock(now=NOW));self._main.boot();ref=self._publish("main")','raw main duplicate preserves one handoff'),
('INT01_fresh_camera','INT01_CAMERA_DUPLICATE_ACROSS_WIRE_PROCESSING','ref=self.camera_state(context)','self._camera=self.c.Camera(context=self._context(context),clock=self.c.Clock(now=NOW));self._camera.boot();ref=self._publish("camera")','raw camera duplicate preserves one capture'),
('INT01_replace_journal','INT01_MAIN_DUPLICATE_ACROSS_WIRE_PROCESSING','ref=self.main_state(context)','ref=self.main_state(context);self._main.journal=self.a.Journal()','raw main duplicate preserves one handoff'),
('INT01_reset_clock','INT01_CAMERA_CLOCK_PRESERVATION','ref=self.camera_state(context)','ref=self.camera_state(context);ref.clock.now=NOW','raw camera mapping cannot reset qualified clock'),
('INT01_clear_protection','INT01_MAIN_LATCH_PRESERVATION','ref=self.main_state(context)','ref=self.main_state(context);self._main.cutoff_required.clear();self._main.journal.protection_latches.clear()','raw boundary preserves local protection'),
('INT02_route_disagreement','INT02_ACCEPTED_JOURNEY_TRACEABILITY',"return route['pump']if resource=='pump'else", "return False if resource=='pump'else",'helper agrees with accepted journey matrix')])

MUTANTS.extend([
('INT05_no_main_retirement','INT05_MAIN_STALE_HANDLE_AFTER_RESTART',"self._retire('main')","pass # main retirement removed",'main stale handle rejected before HAL'),
('INT05_no_camera_retirement','INT05_CAMERA_STALE_CAPTURE_AFTER_RESTART',"self._retire('camera')","pass # camera retirement removed",'stale camera capture cannot mutate recovered journal'),
('INT05_stale_premapped','INT05_MAIN_STALE_PREMAPPED_COMMAND',"or op._generation!=self._generation[node]","",'stale premapped operation rejected before admission'),
('INT05_stale_receipt','INT05_CAMERA_STALE_RECEIPT_AFTER_RESTART',"self._check() # operational invocation guard","if name!='receipt':self._check() # receipt guard bypass",'stale receipt cannot mutate recovered journal'),
('INT05_failed_reactivation','INT05_FAILED_RESTART_FAIL_CLOSED',"def _restart_failed(self,node,previous):\n        self._active[node]=False","def _restart_failed(self,node,previous):\n        self._active[node]=True;self._generation[node]=previous",'failed restart cannot reactivate retired generation')])

def run(selection='all'):
    path=Path(__file__).with_name('bridge.py');x=load(path,'cp06_bridge');out=[];identity={}
    selected={id:value for id,value in cases.CHECKS.items()if selection=='all'or (selection=='bridge' and (id.startswith('BRIDGE-')or id.startswith('PREREQ_')))or(selection=='composition'and not id.startswith(('BRIDGE-','PREREQ_')))}
    try:identity=x.Bridge().runtime;dependency_error=None
    except x.PrerequisiteUnavailable as e:dependency_error=type(e).__name__+': '+str(e);dependency_status='blocked'
    except x.IntegrityMismatch as e:dependency_error=type(e).__name__+': '+str(e);dependency_status='failed'
    for id,(layer,fn)in selected.items():
        cases.ASSERTIONS.clear();cases.OBSERVATIONS.clear()
        if dependency_error:status=dependency_status;error=dependency_error
        else:
            try:fn(x);status='passed';error=None
            except Exception as e:status='failed';error=type(e).__name__+': '+str(e)
        out.append({'test_id':id,'verification_layer':layer,'outcome':status,'causal_assertions':list(dict.fromkeys(cases.ASSERTIONS)),'actual_observation':dict(cases.OBSERVATIONS),'error':error})
    source=path.read_text()
    for id,target,old,new,reason in MUTANTS:
        if target not in selected:continue
        cases.ASSERTIONS.clear();cases.OBSERVATIONS.clear()
        if dependency_error:status=dependency_status;error=dependency_error
        else:
            name='cp06_mutant_'+id
            try:
                if old not in source:raise AssertionError('mutation pattern missing')
                m=types.ModuleType(name);m.__file__=str(path);sys.modules[name]=m;exec(compile(source.replace(old,new),'<in-memory-CP06-mutation>','exec'),m.__dict__)
                try:cases.CHECKS[target][1](m)
                except AssertionError as e:
                    if str(e)!=reason:raise AssertionError('wrong causal assertion: '+str(e))
                else:raise AssertionError('mutant survived')
                status='passed';error=None
            except Exception as e:status='failed';error=type(e).__name__+': '+str(e)
            finally:sys.modules.pop(name,None)
        out.append({'test_id':'MUTATION-'+id,'verification_layer':'L4_SYNTHETIC_HOST_COMPOSITION','outcome':status,'target_test':target,'expected_causal_assertion':reason,'negative_control':True,'observed_named_assertion_failure':status=='passed','actual_observation':dict(cases.OBSERVATIONS),'error':error})
    assert len({c['test_id']for c in out})==len(out)
    return {'checkpoint':'P4_CP06_R3_FINITE_RESTART_AND_VERIFICATION_CLOSURE','selection':selection,'runtime':{'executable':sys.executable,'python':sys.version,**identity},'executed':sum(c['outcome']!='blocked'for c in out),'unique_check_ids':len(out),'passed':sum(c['outcome']=='passed'for c in out),'failed':sum(c['outcome']=='failed'for c in out),'skipped':0,'blocked':sum(c['outcome']=='blocked'for c in out),'negative_controls_executed':sum(c.get('negative_control',False)and c['outcome']!='blocked'for c in out),'negative_controls_passed':sum(c.get('negative_control',False)and c['outcome']=='passed'for c in out),'checks':out,'prior_campaigns_rerun':False,'real_network_device_or_GPIO':False,'qualification':'Pinned BASE validator + exact accepted inert models;synthetic independent sidecars,not target/shared/live/physical acceptance'}
def cli(selection):
    parser=argparse.ArgumentParser();parser.add_argument('--results',type=Path);a=parser.parse_args();r=run(selection);text=json.dumps(r,indent=2)+'\n'
    if a.results:a.results.write_text(text)
    print(text,end='');return 1 if r['failed']else 2 if r['blocked']else 0
