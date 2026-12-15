"""Structural and source-object traceability checks for the CP04 doc package.

These controls check inventory consistency and document structure only. They do
not validate the scientific truth of every prose claim or qualify runtime behavior.
"""
from __future__ import annotations
import hashlib, json, subprocess, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DOCS = ROOT / 'docs/M3/parallel/P8-release-preparation'
BASELINE = '629ea02f6af32b5ebeeaf288c84c258a7fed4a95'
REQUIRED = [
 'CURRENT_BACKEND_ARCHITECTURE.md','TARGET_INTEGRATED_ARCHITECTURE.md','CP04_CANDIDATE_MANIFEST.json',
 'ARCHITECTURE_SOURCE_REGISTER.json','DATA_MODEL_OVERVIEW.md','DATA_MODEL_SOURCE.json',
 'DATA_DICTIONARY.md','API_AND_INTERFACE_REGISTER.md','API_ROUTE_INVENTORY.json',
 'SCIENTIFIC_MODEL_RULE_INVENTORY.md','CP04_TEST_RECONCILIATION.md','CP04_TEST_INVENTORY.json','J1-J6_QUALIFICATION_TEMPLATES.md',
 'MODULARITY_MOD01-MOD12_QUALIFICATION_TEMPLATE.md','FINAL_INTEGRATED_QUALIFICATION_TEMPLATE.md',
 'OPERATIONS_RUNBOOK.md','ACADEMIC_REPORT_AND_DEMONSTRATION_PLAN.md','CLAIM_TRACEABILITY.md',
 'evidence/P8-CP03-R1/INDEPENDENT_CENTRAL_FORMAL_ACCEPTANCE.md',
]
PENDING = ['FINAL_DATABASE_ENGINE','BACKUP_STORAGE_LOCATION','BACKUP_ENCRYPTION_AND_KEY_CUSTODY',
 'BACKUP_RETENTION','RPO','RTO','ACTUAL_BACKUP_SCHEDULE','PRODUCTION_RESTORE_AUTHORIZATION','DEPLOYMENT_PROFILE']
DIAGRAMS = ['A_overall_product.mmd','B_current_backend.mmd','C_target_integrated_architecture.mmd',
 'D_api_authority.mmd','E_models_rules_workflow.mmd','F_autonomous_worker_lifecycle.mmd',
 'G_telemetry_command_result.mmd','H_camera_capture_inference.mmd','I_alert_delivery.mmd',
 'J_deployment_runtime.mmd','K_backup_restore_rollback.mmd','L_F02_registry_ingest_model.mmd',
 'M_F02C_projection_model.mmd','N_F03_command_ledger_model.mmd']

class CP04DocumentationTests(unittest.TestCase):
    def test_required_docs_and_diagrams_present(self):
        for name in REQUIRED:
            with self.subTest(path=name): self.assertTrue((DOCS/name).is_file(), name)
        for name in DIAGRAMS:
            with self.subTest(diagram=name): self.assertTrue((DOCS/'diagrams'/name).is_file(), name)

    def test_baseline_and_source_git_blobs_are_reproducible(self):
        register=json.loads((DOCS/'ARCHITECTURE_SOURCE_REGISTER.json').read_text())
        self.assertEqual(register['baseline_commit'], BASELINE)
        for src in register['sources']:
            raw=subprocess.check_output(['git','-C',str(ROOT),'show',f"{BASELINE}:{src['path']}"])
            blob=subprocess.check_output(['git','-C',str(ROOT),'rev-parse',f"{BASELINE}:{src['path']}"],text=True).strip()
            self.assertEqual(blob,src['blob'],src['path'])
            self.assertEqual(hashlib.sha256(raw).hexdigest(),src['sha256'],src['path'])
            self.assertEqual(len(raw),src['bytes'],src['path'])

    def test_candidate_manifest_enumerates_scope_and_hashes(self):
        manifest=json.loads((DOCS/'CP04_CANDIDATE_MANIFEST.json').read_text())
        scope=manifest['scope']
        current=subprocess.check_output(['git','-C',str(ROOT),'branch','--show-current'],text=True).strip()
        self.assertEqual(manifest['execution_ref'],'refs/heads/'+current)
        self.assertEqual(manifest['branch_entry_subject']['commit'],BASELINE)
        self.assertEqual(manifest['branch_entry_subject']['tree'],subprocess.check_output(['git','-C',str(ROOT),'rev-parse',BASELINE+'^{tree}'],text=True).strip())
        self.assertEqual(scope['candidate_file_count'],scope['listed_file_count'])
        self.assertGreater(scope['candidate_file_count'],200)
        allowed=tuple(scope['allowed_namespaces'])
        seen=set()
        for row in scope['files']:
            rel=row['path']; self.assertTrue(rel.startswith(allowed),rel)
            self.assertNotIn(rel,seen); seen.add(rel)
            path=ROOT/rel; raw=path.read_bytes()
            self.assertEqual(len(raw),row['bytes'],rel)
            self.assertEqual(hashlib.sha256(raw).hexdigest(),row['sha256'],rel)
        ignored={r['path'] for r in scope['ignored_evidence_included']}
        self.assertTrue(ignored)
        for rel in ignored:
            self.assertIn(rel,seen)
        self.assertEqual(len(manifest['manifest_exclusions']),2)
        self.assertFalse(manifest['official_ref']['advance_authorized'])

    def test_schema_inventory_is_exactly_source_baselined(self):
        data=json.loads((DOCS/'DATA_MODEL_SOURCE.json').read_text())
        self.assertEqual(data['baseline_commit'],BASELINE)
        expected={'F02 simulation admission':22,'F02-C status projection':6,
                  'F03 isolated command ledger':8,'Backend GreenhouseStore literal DDL':22}
        for name,count in expected.items():
            item=data['schemas'][name]
            self.assertEqual(len(item['tables']),count,name)
            self.assertEqual(len({t['table'] for t in item['tables']}),count,name+' duplicate table')
            self.assertTrue(item['source']['blob'])
        self.assertEqual(sum(len(x['tables']) for x in data['schemas'].values()),58)

    def test_api_route_records_have_exact_source_bindings(self):
        data=json.loads((DOCS/'API_ROUTE_INVENTORY.json').read_text())
        self.assertEqual(data['baseline_commit'],BASELINE)
        self.assertEqual(len(data['routes']),61)
        for route in data['routes']:
            self.assertIn(route['method'],{'GET','POST','PUT','PATCH','DELETE','OPTIONS','HEAD'})
            self.assertTrue(route['path'].startswith('/'))
            self.assertGreater(route['line'],0)
            source=route['source']
            raw=subprocess.check_output(['git','-C',str(ROOT),'show',f"{BASELINE}:{source['path']}"])
            self.assertEqual(hashlib.sha256(raw).hexdigest(),source['sha256'])

    def test_traceability_links_resolve_within_package(self):
        for md in [p for p in DOCS.rglob('*.md') if p.name not in ('README.md',)]:
            text=md.read_text(encoding='utf-8')
            for target in __import__('re').findall(r'\[[^]]+\]\(([^)]+)\)',text):
                if target.startswith(('https://','http://','#')): continue
                rel=target.split('#',1)[0]
                if not rel: continue
                with self.subTest(document=md.name,target=target):
                    self.assertTrue((md.parent/rel).resolve().is_file(),target)

    def test_all_nine_owner_decisions_explicit_and_cp04_limits_present(self):
        text='\n'.join(p.read_text(encoding='utf-8') for p in DOCS.glob('*.md'))
        for decision in PENDING:self.assertIn(decision,text)
        self.assertIn('NOT_EXECUTED',text)
        self.assertIn('NOT_QUALIFIED',text)
        self.assertIn('does not establish',text.lower())
        self.assertIn('CP05 is not authorized',text)

    def test_modularity_matrix_and_journeys_are_complete_templates(self):
        mods=(DOCS/'MODULARITY_MOD01-MOD12_QUALIFICATION_TEMPLATE.md').read_text()
        journeys=(DOCS/'J1-J6_QUALIFICATION_TEMPLATES.md').read_text()
        for i in range(1,13): self.assertIn(f'MOD-{i:02d}',mods)
        for i in range(1,7): self.assertIn(f'J{i}',journeys)
        self.assertIn('NOT_RUN',mods)
        self.assertIn('NOT_EXECUTED',journeys)

if __name__=='__main__': unittest.main()
