#!/usr/bin/env python3
"""Read-only final P8 G/M5/J/MOD traceability and boundary validator."""
import json,sys
from pathlib import Path
P=Path(__file__).resolve().parents[3];D=P/'docs/M3/parallel/P8-release-preparation'
def main():
 hand=(D/'FINAL_CENTRAL_HANDOFF.md').read_text();template=(D/'FINAL_INTEGRATED_QUALIFICATION_TEMPLATE.md').read_text();inv=json.loads((D/'SOURCE_INVENTORY.json').read_text());manifest=json.loads((D/'HANDOFF_MANIFEST.json').read_text()) if (D/'HANDOFF_MANIFEST.json').exists() else None
 checks={}
 checks['G01_durable_scope_corrected']='G01 — durable scoped storage and authorization' in template and 'central architecture and shared contract integration' not in template
 checks['G01_through_G06_present']=all(f'| G{i:02d} |' in hand for i in range(1,7))
 checks['M5_01_through_05_present']=all(f'| M5-0{i} |' in hand for i in range(1,6))
 checks['MOD01_through_12_present']=all(f'MOD-{i:02d}' in (D/'MODULARITY_MOD01-MOD12_QUALIFICATION_TEMPLATE.md').read_text() for i in range(1,13))
 checks['J1_through_6_present']=all(f'J{i}' in (D/'J1-J6_QUALIFICATION_TEMPLATES.md').read_text() for i in range(1,7))
 checks['acceptance_nonclaims_preserved']=all(x in hand for x in ['CP04_FORMAL_ACCEPTANCE=FALSE','CP05_FORMAL_ACCEPTANCE=FALSE','M5_ACCEPTED=FALSE','GATE_SW_ACCEPTED=FALSE','GATE_FULL_ACCEPTED=FALSE'])
 checks['15_exclusions_retained']=len(inv['test_exclusions'])==15
 checks['153_test_nodes_in_inventory']=len(inv['test_inventory'])==153 and len({x['node_id'] for x in inv['test_inventory']})==153
 checks['manifest_not_claiming_acceptance']=manifest is None or (bool(manifest.get('acceptance')) and all(v is False for v in manifest['acceptance'].values()))
 report={'status':'PASS' if all(checks.values()) else 'FAIL','checks':checks,'test_inventory_nodes':len(inv['test_inventory']),'test_exclusions':len(inv['test_exclusions']),'limits':'Static document/matrix validation only; no integrated gates accepted.'}
 print(json.dumps(report,indent=2,sort_keys=True));return 0 if report['status']=='PASS' else 1
if __name__=='__main__':raise SystemExit(main())
