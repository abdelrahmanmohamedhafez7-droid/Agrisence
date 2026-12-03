#!/usr/bin/env python3
"""Site-enabled venv prefix resolution, single .pth inventory, no user site, no app imports."""
import hashlib, json, os, site, sys
from pathlib import Path
W = Path(sys.argv[1]); R = W / 'a3-runtime/runtime'
app_roots = {'api', 'agrisense', 'services', 'component_registry', 'controllers', 'rules', 'models', 'config', 'data_collection'}
assert sys.version_info[:3] == (3, 12, 12)
assert sys.flags.ignore_environment and sys.flags.no_user_site and not sys.flags.no_site and sys.flags.dont_write_bytecode
assert Path(sys.prefix).resolve() == (R / 'venv').resolve()
assert Path(sys.base_prefix).resolve() == (R / 'python312').resolve()
assert Path(sys.executable).resolve() == R / 'python312/bin/python3.12'
assert site.ENABLE_USER_SITE is False and 'sitecustomize' not in sys.modules and 'usercustomize' not in sys.modules
assert not [m for m in sys.modules if m.split('.')[0] in app_roots]
pth = []
for entry in sys.path:
    if entry and os.path.isdir(entry):
        for name in sorted(os.listdir(entry)):
            if name.endswith('.pth'):
                p = Path(entry) / name
                pth.append({'path': str(p), 'sha256': hashlib.sha256(p.read_bytes()).hexdigest()})
assert len(pth) == 1 and pth[0]['sha256'] == '2638ce9e2500e572a5e0de7faed6661eb569d1b696fcba07b0dd223da5f5d224', pth
result = {'R2_VENV_PREFIX_RESOLUTION': 'PASS', 'prefix': str(Path(sys.prefix).resolve()), 'base_prefix': str(Path(sys.base_prefix).resolve()), 'executable': sys.executable, 'resolved_executable': str(Path(sys.executable).resolve()), 'user_site_enabled': site.ENABLE_USER_SITE, 'sitecustomize_loaded': False, 'usercustomize_loaded': False, 'pth_inventory': pth, 'application_imports': 'NONE'}
(W / 'gates/venv-prefix.json').write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')
print(json.dumps(result, sort_keys=True))
