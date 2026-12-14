import ast
import inspect
import textwrap

def pytest_configure(config):
    import iot.f04_mqtt_adapter as m
    source = textwrap.dedent(inspect.getsource(m.MqttTransport._classify_forwarded))
    tree = ast.parse(source)
    fn = tree.body[0]
    matches = [n for n in fn.body if isinstance(n, ast.If) and
               "validated.direction != 'up'" in ast.unparse(n.test)]
    assert len(matches) == 1
    fn.body.remove(matches[0])
    ast.fix_missing_locations(tree)
    namespace = dict(vars(m))
    exec(compile(tree, '<SC05 direction-gate mutation>', 'exec'), namespace)
    m.MqttTransport._classify_forwarded = namespace['_classify_forwarded']
