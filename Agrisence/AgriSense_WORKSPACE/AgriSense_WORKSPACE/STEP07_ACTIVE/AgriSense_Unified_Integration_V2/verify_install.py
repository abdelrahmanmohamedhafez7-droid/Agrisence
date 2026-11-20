"""Lightweight preflight; reports dependencies and checksums, not model accuracy."""
import importlib.util
import json
from agrisense.registry import read_registry, ensure_artifact

def main():
    result={'dependencies':{},'artifacts':{},'guidance':{}}
    for package in ('fastapi','uvicorn','PIL','torch','torchvision','ultralytics'):
        result['dependencies'][package]=bool(importlib.util.find_spec(package))
    data=read_registry()
    for crop,ver in data['active'].items():
        entry=data['models'][crop][ver]
        for key in ('weights','detector'):
            if key in entry:
                try:
                    ensure_artifact(entry[key],entry[key+'_sha256'])
                    state='sha256_ok'
                except (OSError,ValueError,RuntimeError) as exc:
                    state=str(exc)
                result['artifacts'][f'{crop}/{ver}/{key}']=state
    from agrisense.rules_bridge import guidance_coverage
    result['guidance']={crop:{'total_classes':len(items),
                              'mapped_unreviewed':sum(x['guidance_present'] and not x['specialist_reviewed'] for x in items),
                              'unmapped':sum(not x['guidance_present'] for x in items)}
                        for crop,items in guidance_coverage().items()}
    result['ready_for_full_cucumber_inference']=(result['dependencies']['ultralytics'] and
        all(v=='sha256_ok' for k,v in result['artifacts'].items() if k.startswith('cucumber')))
    print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
