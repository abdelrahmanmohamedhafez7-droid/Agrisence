#!/usr/bin/env python3
"""Attempt-local correction of the R2 suppressed-startup probe.

Template defect: with -S, CPython does not consult pyvenv.cfg, so sys.prefix can
never equal <runtime>/venv. The original bundled this with -S. Empirically
verified on this host with a throwaway venv (prefix fell back to the base
interpreter under -S). This probe therefore checks every mechanically
meaningful suppressed-startup property and records the observed prefix
behavior; venv prefix resolution is checked by a separate site-enabled probe.
"""
import json, os, sys
from pathlib import Path
W = Path(sys.argv[1]); R = W / 'a3-runtime/runtime'
assert sys.version_info[:3] == (3, 12, 12)
assert sys.flags.ignore_environment and sys.flags.no_user_site and sys.flags.no_site and sys.flags.dont_write_bytecode
assert Path(sys.executable).resolve() == R / 'python312/bin/python3.12'
assert Path(sys.base_prefix).resolve() == R / 'python312'
assert not any('site-packages' in x for x in sys.path)
assert 'AGRISENSE_DB_PATH' not in os.environ and 'AGRISENCE_DB_PATH' not in os.environ
assert 'site' not in sys.modules
result = {
    'R2_INITIAL_SUPPRESSED_STARTUP': 'PASS',
    'probe_argv_flags': '-E -s -S -B',
    'version': sys.version,
    'executable': sys.executable,
    'resolved_executable': str(Path(sys.executable).resolve()),
    'prefix': sys.prefix,
    'base_prefix': sys.base_prefix,
    'venv_prefix_observable_under_S': False,
    'observed_behavior': 'with -S, sys.prefix equals the base prefix (R/python312); pyvenv.cfg is not applied. Venv prefix resolution is asserted by the site-enabled probe gates/venv-prefix.json.',
    'flags': {'ignore_environment': sys.flags.ignore_environment, 'no_user_site': sys.flags.no_user_site, 'no_site': sys.flags.no_site, 'dont_write_bytecode': sys.flags.dont_write_bytecode},
    'site_module_loaded': False,
    'site_packages_on_sys_path': False,
    'parent_db_environment': 'BOTH_ABSENT',
    'application_imported': False,
    'template_defect_corrected': 'original asserted sys.prefix==R/venv together with -S, which is unsatisfiable on CPython 3.12.12',
}
(W / 'gates/startup-suppressed.json').write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')
print(json.dumps(result, sort_keys=True))
