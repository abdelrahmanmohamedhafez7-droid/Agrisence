
"""V1.4: evidence integrity and guidance class coverage; does NOT certify field accuracy."""
from agrisense.rules_bridge import guidance_coverage
from agrisense.registry import ROOT
import json, hashlib
p=ROOT/'agrisense/guidance_v1_4.json'
d=json.loads(p.read_text(encoding='utf-8'))
report=guidance_coverage()
assert len(d['classes'])==16
assert d['specialist_signoff'] is False
assert all(row['guidance_present'] and row['reference_matched'] and not row['specialist_reviewed']
           for crop in report.values() for row in crop)
for label,item in d['classes'].items():
    assert item['source_urls'] and item['research_evidence_checked'] and item['actions']
    assert not item['reviewed'] and not item['specialist_reviewed']
print(json.dumps({'guidance_version':d['guidance_version'],
                  'guidance_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),
                  'research_sources_checked':True,
                  'cucumber_classes':len(report['cucumber']),
                  'tomato_classes':len(report['tomato']),
                  'local_specialist_signoff':False,
                  'model_accuracy_certified':False,'automatic_treatment':False},indent=2))
