#!/usr/bin/env python3
"""Offline architecture semantics; stdlib only. Never imports API, firmware or broker."""
from pathlib import Path
import argparse,ast,copy,hashlib,json,platform,subprocess,sys
B='ad0ee98dfd76346f7e0e341b0558d8a023cf08d3'
ENTRY='6e12df64ea821703b0d2c5376fa097082bc54d6e'
P=Path(__file__).resolve().parents[1]
ROOT=Path(subprocess.check_output(['git','-C',str(P),'rev-parse','--show-toplevel'],text=True).strip())
R=str(P.relative_to(ROOT)).split('docs/M3/parallel/P4-embedded')[0]
def git(*args):return subprocess.check_output(['git','-C',str(ROOT),*args])
def load(path):return json.loads((P/path).read_text())
def require(v,message):
    if not v:raise AssertionError(message)
def unique(rows,key):
    require(len({r[key] for r in rows})==len(rows),'duplicate '+key)
def hw_validate(x,bom):
    rows=x['components'];unique(rows,'hardware_id')
    require({r['hardware_id'] for r in rows}=={r['id'] for r in bom['components']},'inventory coverage')
    indexed={r['id']:r for r in bom['components']}
    fields=['hardware_id','exact_inventory_name','quantity','intended_role','responsible_firmware_project','interface_or_driver_class','raw_observation_or_control_role','relevant_backend_consumer','required_configuration','required_evidence','calibration_requirement','safe_failure_behavior','current_qualification']
    for r in rows:
        require(all(r.get(k) for k in fields),'hardware required fields')
        c=indexed[r['hardware_id']];require(r['exact_inventory_name']==c['name'] and type(r['quantity']) is int and r['quantity']==c['quantity'],'inventory name/quantity')
        require(r['verified_as_built'] is False and r['current_qualification']=='INTENDED_INVENTORY','physical claim')
        require(r['responsible_firmware_project'] in ('main_node','camera_node'),'hardware owner')
    require(x['verified_as_built_count']==0,'asbuilt count')
    adds=x['unconfirmed_additions'];unique(adds,'id')
    require({r['id'] for r in adds}=={r['id'] for r in bom['engineering_additions_not_confirmed_purchased']},'addition coverage')
    for r in adds:require(r['classification']=='UNCONFIRMED_ENGINEERING_ADDITION' and r['approved'] is False,'addition approval')
def measurement_validate(x,sim,hw,channels):
    require({r['id']:r['unit'] for r in sim['channels']}==channels,'simulator vocabulary')
    require(sim['classification']=='SIMULATION_ONLY_NOT_PHYSICAL_CHANNEL_ASSIGNMENTS','simulation classification')
    rows=x['measurements'];unique(rows,'measurement_id')
    require({r['simulation_channel_reference'] for r in rows}==set(channels),'measurement coverage')
    ids={r['hardware_id'] for r in hw['components']}
    for r in rows:
        require(r['hardware_id']in ids,'measurement hardware reference')
        require(r['simulation_unit']==channels[r['simulation_channel_reference']],'measurement unit')
        expected_hw=next(c['inventory_ids'][0] for c in sim['channels'] if c['id']==r['simulation_channel_reference'])
        require(r['hardware_id']==expected_hw,'sensor hardware binding')
        require(r['physical_channel_id'] is None and r['profile_id'] is None and r['profile_version'] is None and r['method'] is None and r['calibration_approved'] is False,'unapproved physical binding')
        require(r['f01_representation']['value_type']=='finite numeric int/float NOT JSON boolean','wire value type')
        require(r['f01_representation']['quality']==['ok','good','fault','stale','unknown'],'wire quality')
        require(r['responsible_project']=='main_node','sensor project')
    expected=['RAW_TYPED_MEASUREMENT','STRUCTURALLY_VALID_WIRE_MEASUREMENT','BOUND_MEASUREMENT','NORMALIZED_MEASUREMENT','DURABLE_PROJECTION','FRESH_CONSUMER_ELIGIBLE_MEASUREMENT','MODEL_ELIGIBLE_FEATURE','PHYSICALLY_VERIFIED_MEASUREMENT']
    require(x['stages']==expected,'eligibility stages')
def modules_validate(x,hw,kinds):
    rows=x['modules'];unique(rows,'module_id');ids={r['module_id'] for r in rows};hids={r['hardware_id'] for r in hw['components']}
    keys=['module_id','responsible_project','responsibility','inputs','outputs','owned_state','dependencies','configuration_requirements','failure_contract','verification_strategy','source_contract_reference']
    for r in rows:
        require(set(keys)<=r.keys() and all(r[k] for k in keys if k!='dependencies'),'module fields')
        require(r['responsible_project']in ('main_node','camera_node','shared'),'module project')
        require(set(r['dependencies'])<=ids,'module dependency')
        require(set(r['hardware_ids'])<=hids,'module hardware')
        require(set(r['wire_kinds'])<=kinds,'wire vocabulary')
        require(r['physical_acceptance'] is False and r['qualification']=='PROPOSED_TEAM_IMPLEMENTATION_NOT_TARGET_CODE','module physical claim')
        if r['responsible_project']=='camera_node':
            require(not(set(r['hardware_ids'])&{'HW-617','HW-619','HW-623'}),'camera actuator')
            require(not(set(r['dependencies'])&{m['module_id'] for m in rows if m['responsible_project']=='main_node'}),'camera main coupling')
        if r['responsible_project']=='shared':
            require(r['owned_state'] in ('none','none shared between devices','per-test isolated state'),'shared mutable state')
        for ref in r['source_contract_reference']:require((P/ref).is_file(),'module contract reference')
    require(x['shared_mutable_device_state'] is False,'shared mutable state')
    require(x['actual_target_build']=='NOT_EXECUTED' and x['physical_acceptance'] is False,'target build claim')
    # Dependencies must be acyclic, not simply present.
    graph={r['module_id']:r['dependencies'] for r in rows}
    def visit(n,stack):
        require(n not in stack,'dependency cycle')
        for d in graph[n]:visit(d,stack|{n})
    for n in graph:visit(n,set())
def templates_validate(asbuilt,pins,cal,hw):
    for t in (asbuilt,pins,cal):require(t['template_class']=='UNRESOLVED_NOT_APPROVED','template approved')
    require(asbuilt['verified_as_built']is False and asbuilt['physical_operation_authorized']is False,'template physical')
    require({r['hardware_id'] for r in asbuilt['components']}=={r['hardware_id'] for r in hw['components']},'asbuilt coverage')
    unique(asbuilt['components'],'hardware_id')
    for r in asbuilt['components']:
        require(all(r[k] is None for k in ['actual_part','actual_board_or_part_revision','actual_quantity','serial_or_asset_reference','schematic_reference','netlist_reference','manual_reference','changes_from_intended','specialist_review','approval']) and not r['annotated_photo_references'] and r['status']=='UNRESOLVED','asbuilt fabricated')
    require(pins['default_gpio']is None and pins['default_bus_address']is None and pins['default_polarity']is None,'numeric pin default')
    require(pins['physical_operation_authorized']is False,'pin physical')
    require({r['project'] for r in pins['boards']}=={'main_node','camera_node'},'board template coverage')
    for r in pins['boards']:require(not r['pins'] and not r['buses'] and r['approval'] is None,'unreviewed pin map')
    record=cal['record'];required={'device_id','hardware_id','channel_id','profile_id','profile_version','measurement_method','reference_instrument','raw_unit','canonical_unit','sample_records','coefficient_or_approved_transformation','uncertainty','measurement_date','operator','approval','limitations'}
    require(set(record)==required,'calibration fields')
    require(all(record[k]is None for k in required-{'sample_records','limitations'}) and record['sample_records']==[],'fabricated calibration')
    require(cal['physically_verified']is False,'calibration claim')
def gates_validate(x,plan):
    rows=x['plan_gates'];unique(rows,'gate_id')
    expected={f'M4-A0{i}'for i in range(1,6)}|{f'M4-C0{i}'for i in range(1,7)}|{f'5.0{i}'for i in range(1,6)}
    require({r['gate_id']for r in rows}==expected,'plan gate coverage')
    for r in rows:
        require(r['source_quote']==plan.splitlines()[r['source_reference']['line']-1] and r['source_meaning']in r['source_quote'],'plan gate definition')
        require(r['current_status']=='OPEN_NOT_SATISFIED_BY_CP03','gate acceptance claim')
        require(all(r[k] for k in ['owner','required_deliverable','required_evidence','prerequisites','blocked_capabilities','acceptance_authority']),'gate fields')
    deps={r['gate_id']:r for r in x['dependencies']}
    for id,status in {'SC01':'OPEN_COMPLETE_OUTBOUND_WRAPPER','SC02':'OPEN_OPERATION_VERSION_PROJECTION','SC03':'OPEN_OUTCOME_AND_EVIDENCE_QUALIFICATION','SC04':'OPEN_OPERATION_EVIDENCE_INTEGRATION','TTL-01':'OPEN_SHARED_TRANSPORT_REVIEW','G03':'PENDING','G04':'PENDING','F05':'PENDING'}.items():
        require(deps[id]['current_status']==status and deps[id]['fail_closed']is True,'shared dependency closed')
    require(x['physical_qualification']=='NOT_ACCEPTED' and x['target_build']=='NOT_EXECUTED' and x['CP04_authorized']is False,'gate physical claim')
def persistence_validate(x):
    require(x['separate_device_namespaces']is True and x['resume_old_operation_on_restart']is False,'unsafe resume or shared identity')
    rows=x['records'];unique(rows,'state_id')
    require({r['state_id']for r in rows}=={'P_CONFIG','P_IDENTITY','P_BOOT_STREAM','P_EXECUTION','P_CAMERA_CAPTURE','P_DIAGNOSTICS','V_CLOCK','V_NETWORK','V_SAMPLES','V_IMAGE_BUFFER'},'persistence coverage')
    for r in rows:require(r['approved']is False and all(r[k]for k in ['owner','durability','contents','integrity_atomicity','power_loss_recovery','secrets_policy','flash_wear']),'persistence fields')
def run():
    results=[]
    def test(id,fn):
        try:fn();results.append({'check':id,'outcome':'passed'})
        except Exception as e:results.append({'check':id,'outcome':'failed','error':str(e)})
    def mutation(id,original,mutate,validator,reason):
        def act():
            x=copy.deepcopy(original);mutate(x)
            try:validator(x)
            except AssertionError as e:require(str(e)==reason,'negative control wrong refusal: '+str(e))
            else:raise AssertionError('mutation survived')
        test('negative-control:'+id,act)
    preserved=load('evidence/CP01_HARDWARE_INVENTORY.json');bom=json.loads(git('show',B+':'+preserved['source_path']))
    hw=load('hardware/HARDWARE_RESPONSIBILITY_MATRIX.json');meas=load('hardware/MEASUREMENT_BINDING_MATRIX.json');sim=load('hardware/SIMULATION_VOCABULARY_REFERENCE.json');modules=load('architecture/FIRMWARE_MODULE_RESPONSIBILITY_MATRIX.json')
    config=load('CONTRACT_MANIFEST.json');kinds=set(config['structural_kinds']['f01-msg/3.0'])
    node=ast.parse(git('show',B+':'+R+'iot/f04_main_node.py').decode());channels=ast.literal_eval(next(n.value for n in node.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='SUPPORTED_CHANNELS'for t in n.targets)))
    asbuilt=load('hardware/AS_BUILT_INVENTORY_TEMPLATE.json');pins=load('hardware/PIN_AND_BUS_MAP_TEMPLATE.json');cal=load('hardware/CALIBRATION_RECORD_TEMPLATE.json');gates=load('architecture/HARDWARE_AND_FIRMWARE_GATE_REGISTER.json');trace=load('architecture/ARCHITECTURE_TRACEABILITY.json');persistence=load('architecture/PERSISTENCE_AND_RECOVERY_MATRIX.json')
    plan=git('show',B+':'+R+'docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md').decode()
    test('inventory-26-name-quantity-ownership',lambda:hw_validate(hw,bom))
    test('measurement-15-binding-and-simulation-vocabulary',lambda:measurement_validate(meas,sim,hw,channels))
    test('module-ownership-dependency-DAG-wire-types',lambda:modules_validate(modules,hw,kinds))
    test('unresolved-template-contracts',lambda:templates_validate(asbuilt,pins,cal,hw))
    test('source-defined-plan-gates-and-open-dependencies',lambda:gates_validate(gates,plan))
    test('persistence-fail-closed',lambda:persistence_validate(persistence))
    model=json.loads(git('show',B+':'+R+'config/model_config.json'))
    test('climate-exact-input-order-cadence-horizon',lambda:require(meas['climate_reference']['input']==model['input'],'climate changed'))
    accepted_c=load('evidence/CP01_R3_SCIENCE_AND_FRESHNESS_CENSUS.json')['climate']
    test('accepted-model-feature-counts-and-tolerance',lambda:require(all(meas['climate_reference'][k]==accepted_c[k] for k in ['tomato_engineered_features','cucumber_engineered_features']) and meas['climate_reference']['cadence_tolerance_seconds']==accepted_c['interval_tolerance_seconds'],'model constraints changed'))
    test('simulation-hardware-associations',lambda:require(sim['channels']==load('evidence/CP01_R2_MEASUREMENT_AND_BINDING_CENSUS.json')['simulator_channels'],'sim hardware associations changed'))
    test('trace-module-total-unique',lambda:(unique(trace['module_trace'],'module_id'),require({r['module_id']for r in trace['module_trace']}=={r['module_id']for r in modules['modules']},'trace coverage')))
    test('trace-plan-gates-complete',lambda:require({r['gate_id']for r in trace['plan_gate_mapping']}=={r['gate_id']for r in gates['plan_gates']},'trace gate coverage'))
    for p in trace['sources']+[hw['source'],sim['source']]:
        def source(p=p):
            raw=git('show',p['subject']+':'+p['path']);require(hashlib.sha256(raw).hexdigest()==p['sha256'] and git('rev-parse',p['subject']+':'+p['path']).decode().strip()==p['blob'],'source identity')
        test('source-pin:'+p['path'],source)
    for row in meas['measurements']:
        test('binding-fields:'+row['measurement_id'],lambda r=row:require(r['binding_requirements']==load('evidence/CP01_R2_MEASUREMENT_AND_BINDING_CENSUS.json')['binding_metadata'],'binding fields drift'))
    for f in sorted(P.rglob('*.json')):
        test('json:'+str(f.relative_to(P)),lambda f=f:json.loads(f.read_text()))
    allowed={'STATUS.json','STATUS.md','README.md','RECOVERY.md','CHANGELOG.md','CENTRAL_REVIEW_PACKET.md','HANDOFF_MANIFEST.json'}
    old=git('ls-tree','-r','--name-only',ENTRY,'--',str(P.relative_to(ROOT))).decode().splitlines()
    for name in old:
        if str(Path(name).relative_to(P.relative_to(ROOT)))not in allowed:
            test('preserved:'+name,lambda n=name:require((ROOT/n).read_bytes()==git('show',ENTRY+':'+n),'accepted file changed'))
    test('binary-vector-exact',lambda:require((P/'vectors/invalid/invalid-utf8.wire').read_bytes()==bytes.fromhex('ff') and hashlib.sha256((P/'vectors/invalid/invalid-utf8.wire').read_bytes()).hexdigest()=='a8100ae6aa1940d0b663bb31cd466142ebbdbd5187131b92d93818987832eb89','invalid UTF8 vector changed'))
    mutation('inventory-missing',hw,lambda x:x['components'].pop(),lambda x:hw_validate(x,bom),'inventory coverage')
    mutation('quantity',hw,lambda x:x['components'][0].update(quantity=99),lambda x:hw_validate(x,bom),'inventory name/quantity')
    mutation('physical-claim',hw,lambda x:x['components'][0].update(verified_as_built=True),lambda x:hw_validate(x,bom),'physical claim')
    mutation('addition-approval',hw,lambda x:x['unconfirmed_additions'][0].update(approved=True),lambda x:hw_validate(x,bom),'addition approval')
    mutation('sim-unit',sim,lambda x:x['channels'][0].update(unit='ppm'),lambda x:measurement_validate(meas,x,hw,channels),'simulator vocabulary')
    mutation('physical-channel',meas,lambda x:x['measurements'][0].update(physical_channel_id='guessed'),lambda x:measurement_validate(x,sim,hw,channels),'unapproved physical binding')
    mutation('unknown-hardware',meas,lambda x:x['measurements'][0].update(hardware_id='HW-NOT-EXIST'),lambda x:measurement_validate(x,sim,hw,channels),'measurement hardware reference')
    mutation('valid-but-wrong-sensor-hardware',meas,lambda x:x['measurements'][0].update(hardware_id='HW-615'),lambda x:measurement_validate(x,sim,hw,channels),'sensor hardware binding')
    mutation('duplicate-module',modules,lambda x:x['modules'].append(copy.deepcopy(x['modules'][0])),lambda x:modules_validate(x,hw,kinds),'duplicate module_id')
    mutation('unresolved-module-dep',modules,lambda x:x['modules'][0]['dependencies'].append('MISSING'),lambda x:modules_validate(x,hw,kinds),'module dependency')
    cam=next(i for i,r in enumerate(modules['modules'])if r['module_id']=='C_HAL')
    mutation('camera-actuator',modules,lambda x:x['modules'][cam]['hardware_ids'].append('HW-617'),lambda x:modules_validate(x,hw,kinds),'camera actuator')
    mutation('unknown-wire-kind',modules,lambda x:x['modules'][0]['wire_kinds'].append('servo_angle'),lambda x:modules_validate(x,hw,kinds),'wire vocabulary')
    mutation('module-cycle',modules,lambda x:x['modules'][0]['dependencies'].append('M_CONFIG'),lambda x:modules_validate(x,hw,kinds),'dependency cycle')
    mutation('numeric-GPIO',pins,lambda x:x.update(default_gpio=12),lambda x:templates_validate(asbuilt,x,cal,hw),'numeric pin default')
    mutation('coefficient',cal,lambda x:x['record'].update(coefficient_or_approved_transformation=1.5),lambda x:templates_validate(asbuilt,pins,x,hw),'fabricated calibration')
    mutation('template-approved',asbuilt,lambda x:x.update(template_class='APPROVED'),lambda x:templates_validate(x,pins,cal,hw),'template approved')
    mutation('SC01-closed',gates,lambda x:x['dependencies'][0].update(current_status='CLOSED'),lambda x:gates_validate(x,plan),'shared dependency closed')
    mutation('TTL-open-but-not-fail-closed',gates,lambda x:next(r for r in x['dependencies']if r['gate_id']=='TTL-01').update(fail_closed=False),lambda x:gates_validate(x,plan),'shared dependency closed')
    mutation('plan-meaning',gates,lambda x:x['plan_gates'][0].update(source_meaning='invented gate'),lambda x:gates_validate(x,plan),'plan gate definition')
    mutation('restart-resume',persistence,lambda x:x.update(resume_old_operation_on_restart=True),persistence_validate,'unsafe resume or shared identity')
    return {'checkpoint':'P4_CP03_R1_HARDWARE_AND_FIRMWARE_ARCHITECTURE','verification_class':'STDLIB_HOST_ARCHITECTURE_SEMANTICS_NOT_TARGET_BUILD','runtime':{'executable':sys.executable,'python':sys.version,'dependencies':'standard library only'},'command':'python3 conformance/verify_architecture_package.py --results /tmp/cp03-results.json','executed':len(results),'passed':sum(r['outcome']=='passed'for r in results),'failed':sum(r['outcome']=='failed'for r in results),'skipped':0,'blocked':0,'negative_controls':sum(r['check'].startswith('negative-control:')for r in results),'checks':results,'target_build':'NOT_EXECUTED','physical_qualification':'NOT_ACCEPTED','preserved_categories':{'CP01_host':628,'CP02_Arena_package':91,'Central_independent_schema':28}}
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--results',type=Path);args=a.parse_args();r=run();s=json.dumps(r,indent=2)+'\n'
    if args.results:args.results.write_text(s)
    print(s,end='');sys.exit(1 if r['failed']else 0)
