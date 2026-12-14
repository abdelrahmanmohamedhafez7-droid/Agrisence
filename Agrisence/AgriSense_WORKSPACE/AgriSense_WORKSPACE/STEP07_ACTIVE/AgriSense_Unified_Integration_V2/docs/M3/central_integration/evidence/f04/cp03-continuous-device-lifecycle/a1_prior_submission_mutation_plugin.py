"""Test-only mutation: restore the entry revision's submit function in memory."""
import ast
import subprocess


def pytest_configure(config):
    import iot.f03_ledger as ledger
    path = ('Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/'
            'AgriSense_Unified_Integration_V2/iot/f03_ledger.py')
    source = subprocess.check_output(['git', 'show', '7aa0f607:' + path], text=True)
    tree = ast.parse(source)
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'submit')
    module = ast.Module(body=[fn], type_ignores=[])
    ast.fix_missing_locations(module)
    namespace = dict(vars(ledger))
    exec(compile(module, '<prior-submit-mutation>', 'exec'), namespace)
    ledger.submit = namespace['submit']
