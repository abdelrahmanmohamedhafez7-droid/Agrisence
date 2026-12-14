"""Test-only mutation: restore unsafe fallback after expiry property failure."""
import ast
import inspect
import textwrap


def pytest_configure(config):
    import iot.f04_mqtt_adapter as module
    tree = ast.parse(textwrap.dedent(inspect.getsource(module.MqttTransport.dispatch)))
    targets = [node for node in ast.walk(tree) if isinstance(node, ast.ExceptHandler)
               and any(isinstance(stmt, ast.Raise) and 'expiry property unavailable'
                       in ast.unparse(stmt) for stmt in node.body)]
    assert len(targets) == 1
    targets[0].body = [ast.Assign(targets=[ast.Name(id='properties', ctx=ast.Store())],
                                  value=ast.Constant(value=None))]
    ast.fix_missing_locations(tree)
    namespace = dict(vars(module))
    exec(compile(tree, '<TTL01 unsafe fallback mutation>', 'exec'), namespace)
    module.MqttTransport.dispatch = namespace['dispatch']
