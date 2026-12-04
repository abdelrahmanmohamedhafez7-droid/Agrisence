"""C03 causal control: the SAME fault must discriminate old vs new boundary.

Nothing here is asserted on trust: the pre-fix body is extracted from the
committed Git object, not retyped, and both versions are executed against the
identical raising authority.
"""
import ast, subprocess, sys, textwrap
import iot.f02_ingest as ingest

HEAD_SRC = subprocess.run(['git', 'show', 'HEAD:Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/iot/f02_ingest.py'],
                           capture_output=True, text=True, check=True).stdout
tree = ast.parse(HEAD_SRC)
node = next(n for n in tree.body
            if isinstance(n, ast.FunctionDef) and n.name == '_normalization')
prefix_src = textwrap.dedent(ast.get_source_segment(HEAD_SRC, node))
delta_src = textwrap.dedent(ast.get_source_segment(
    open('Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/iot/f02_ingest.py').read(),
    next(n for n in ast.parse(open('Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/iot/f02_ingest.py').read()).body
         if isinstance(n, ast.FunctionDef) and n.name == '_normalization')))

class _Boom(RuntimeError):
    pass

class _Faulty:
    def historical_profile(self, i, v):
        raise _Boom('authority backend unavailable')
    def historical_state(self, i, v):
        raise AssertionError('unreachable')

match = {'profile_id': 'p', 'profile_version': 1, 'wire_unit': u'\u00b0C',
         'declared_unit': u'\u00b0C', 'wire_value': 21.5,
         'measurement_type': 'air_temperature'}

def run(src, label):
    ns = dict(ingest.__dict__)
    ns['_profile_authority'] = lambda: _Faulty()
    ns['MeasurementRejected'] = ingest.MeasurementRejected
    exec(compile(src, f'<{label}>', 'exec'), ns)
    try:
        out = ns['_normalization'](match)
    except _Boom as exc:
        print(f'  {label:10s} -> RAISED _Boom ({exc})')
        return 'raised'
    print(f"  {label:10s} -> RETURNED status={out['normalization_status']!r} "
          f"profile_id={out['profile_id']!r}")
    return 'swallowed'

print('=== same internal fault, two exception boundaries ===')
old = run(prefix_src, 'PRE-FIX')
new = run(delta_src, 'POST-FIX')
print()
print('  pre-fix  swallows the internal fault :', old == 'swallowed')
print('  post-fix propagates the same fault   :', new == 'raised')
print('  C03 DISCRIMINATES                    :', old == 'swallowed' and new == 'raised')
sys.exit(0 if (old == 'swallowed' and new == 'raised') else 1)
