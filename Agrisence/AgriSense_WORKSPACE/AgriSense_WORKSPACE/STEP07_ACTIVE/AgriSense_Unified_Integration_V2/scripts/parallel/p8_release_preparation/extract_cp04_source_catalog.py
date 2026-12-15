#!/usr/bin/env python3
"""Generate source-derived CP04 schema, API and source-identity catalogs.

No application import, server, path-backed database, external service or model is
used. SQLite DDL is inspected only in ephemeral :memory: connections. Persistence
CREATE TABLE literals are extracted via AST and applied to a disposable :memory:
connection; this is schema extraction, not a production migration test.
"""
from __future__ import annotations
import argparse, ast, hashlib, json, re, subprocess, sqlite3
from pathlib import Path


def git(root, *args):
    return subprocess.check_output(['git', '-C', str(root), *args], text=True).strip()


def source_identity(root, rel):
    raw = subprocess.check_output(['git', '-C', str(root), 'show', f'HEAD:{rel}'])
    return {'path': rel, 'blob': git(root, 'rev-parse', f'HEAD:{rel}'),
            'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw)}


def schema_tables(ddl):
    conn = sqlite3.connect(':memory:')
    try:
        for statement in ddl:
            conn.execute(statement)
        result = []
        for (name,) in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"):
            cols = []
            for cid, cname, decl, notnull, default, pk in conn.execute(f'PRAGMA table_info("{name}")'):
                cols.append({'name': cname, 'declared_type': decl, 'not_null': bool(notnull),
                             'primary_key_position': pk, 'default_sql': default})
            fks = [{'column': r[3], 'references_table': r[2], 'references_column': r[4],
                    'on_update': r[5], 'on_delete': r[6]}
                   for r in conn.execute(f'PRAGMA foreign_key_list("{name}")')]
            result.append({'table': name, 'columns': cols, 'foreign_keys': fks})
        return result
    finally:
        conn.close()


def persistence_tables(path):
    tree = ast.parse(path.read_text(encoding='utf-8'))
    statements = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            value = node.value
            if value.lstrip().upper().startswith('CREATE TABLE'):
                statements.append((node.lineno, value))
    conn = sqlite3.connect(':memory:')
    included = []
    for line, sql in sorted(statements):
        try:
            conn.execute(sql)
            name = re.search(r'CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?([\w"]+)', sql, re.I).group(1).strip('"')
            included.append((name, line))
        except sqlite3.Error:
            continue
    tables = []
    for name, line in sorted(set(included)):
        cols = [{'name': r[1], 'declared_type': r[2], 'not_null': bool(r[3]),
                 'primary_key_position': r[5], 'default_sql': r[4]}
                for r in conn.execute(f'PRAGMA table_info("{name}")')]
        fks = [{'column': r[3], 'references_table': r[2], 'references_column': r[4],
                'on_update': r[5], 'on_delete': r[6]}
               for r in conn.execute(f'PRAGMA foreign_key_list("{name}")')]
        tables.append({'table': name, 'source_line': line, 'columns': cols, 'foreign_keys': fks})
    conn.close()
    return tables


def api_routes(path, prefix=''):
    tree = ast.parse(path.read_text(encoding='utf-8'))
    result = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for dec in node.decorator_list:
            if not isinstance(dec, ast.Call) or not isinstance(dec.func, ast.Attribute):
                continue
            base = dec.func.value
            if not isinstance(base, ast.Name) or base.id not in ('app', 'router'):
                continue
            if dec.func.attr not in ('get', 'post', 'put', 'patch', 'delete', 'options', 'head') or not dec.args:
                continue
            try: route = ast.literal_eval(dec.args[0])
            except Exception: continue
            result.append({'method': dec.func.attr.upper(), 'path': prefix + route,
                           'handler': node.name, 'module_source': str(path),
                           'line': dec.lineno, 'registration': 'direct decorator; static source only'})
    return sorted(result, key=lambda x:(x['path'],x['method']))


def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--project',type=Path,required=True); ap.add_argument('--docs',type=Path,required=True)
    a=ap.parse_args(); root=Path.cwd().resolve(); project=a.project.resolve(); docs=a.docs.resolve(); docs.mkdir(parents=True,exist_ok=True)
    import sys
    sys.path.insert(0,str(project))
    from iot import f02_schema, f02c_schema, f03_schema
    modules={'F02 simulation admission':('iot/f02_schema.py',f02_schema.DDL),
             'F02-C status projection':('iot/f02c_schema.py',f02c_schema.DDL),
             'F03 isolated command ledger':('iot/f03_schema.py',f03_schema.DDL)}
    persistence=project/'services/persistence.py'
    identities=[source_identity(root, project.relative_to(root).as_posix()+'/'+r) for r in
                ['iot/f02_schema.py','iot/f02c_schema.py','iot/f03_schema.py','services/persistence.py','api/app.py','api/unified_workflow.py','config/workflow_graph.json','config/core_component_registry.json','config/crop_models.json','agrisense/component_lifecycle.py','agrisense/component_registry.py','model_registry.json']]
    schemas={name:{'source':source_identity(root,project.relative_to(root).as_posix()+'/'+rel),
                   'tables':schema_tables(ddl)} for name,(rel,ddl) in modules.items()}
    schemas['Backend GreenhouseStore literal DDL']={'source':source_identity(root,project.relative_to(root).as_posix()+'/services/persistence.py'),
        'extraction':'AST string literals beginning CREATE TABLE executed individually on ephemeral SQLite :memory:; no GreenhouseStore object initialized',
        'tables':persistence_tables(persistence)}
    (docs/'DATA_MODEL_SOURCE.json').write_text(json.dumps({'baseline_commit':git(root,'rev-parse','HEAD'),'schemas':schemas},indent=2,sort_keys=True)+'\n',encoding='utf-8')
    lines=['# Source-derived data dictionary','',f"Baseline commit: `{git(root,'rev-parse','HEAD')}`. Exact source blob/SHA-256 and extraction method are in `DATA_MODEL_SOURCE.json`.",'',
      '**Scope:** source DDL inspection only, with all DDL applied only to disposable in-memory SQLite connections. No application was initialized and no owner database opened. The F02/F02-C/F03 tables below are full DDL sets from their source modules. Backend GreenhouseStore entries include only SQL string-literal CREATE TABLE definitions statically extractable from `services/persistence.py`; dynamic/altered/runtime columns may be omitted, so it is a bounded subset and not the complete application schema. F02/F02-C/F03 are separate databases/contracts: no shared physical schema or cross-database foreign keys are implied. Names/types/PK/nullability/FK are source-derived; column business semantics are intentionally not guessed.','']
    for domain,item in schemas.items():
      lines += [f"## {domain}", '', f"Source: `{item['source']['path']}` · blob `{item['source']['blob']}` · SHA-256 `{item['source']['sha256']}`.",'']
      for table in item['tables']:
        cols=', '.join(f"`{c['name']}` {c['declared_type'] or '(no declared type)'}{' NOT NULL' if c['not_null'] else ''}{' PK'+str(c['primary_key_position']) if c['primary_key_position'] else ''}" for c in table['columns'])
        fk=', '.join(f"{x['column']} → {x['references_table']}.{x['references_column']}" for x in table['foreign_keys'])
        lines += [f"### `{table['table']}`", '', cols+'.', ('Foreign keys: '+fk+'.') if fk else 'Foreign keys: none declared.', '']
    (docs/'DATA_DICTIONARY.md').write_text('\n'.join(lines),encoding='utf-8')
    apis=[]
    for rel in ['api/app.py','api/unified_workflow.py','agrisense/api.py']:
      p=project/rel; prefix='/api/v1/workflow' if rel.endswith('unified_workflow.py') else ''
      routes=api_routes(p,prefix)
      for r in routes:r['source']=source_identity(root,project.relative_to(root).as_posix()+'/'+rel)
      apis+=routes
    apiobj={'baseline_commit':git(root,'rev-parse','HEAD'),'extraction':'AST decorator inventory; no import, OpenAPI construction or server startup',
      'notes':['Only direct literal route decorators are included. Mounted disease routes are individually present as a separate app and only the explicit allow-listed path subset is appended by api/app.py; this static table does not infer middleware transfer.',
       'Workflow router prefix is /api/v1/workflow in api/app.py; local route fragments are prefixed for readability.',
       'Request/response schemas, authentication behavior, runtime reachability and success semantics must be reviewed at the handler lines; they are not inferred from path strings.',
       'CP04 did not start API, broker, device or worker.'], 'routes':apis}
    (docs/'API_ROUTE_INVENTORY.json').write_text(json.dumps(apiobj,indent=2,sort_keys=True)+'\n',encoding='utf-8')
    print('tables',sum(len(x['tables']) for x in schemas.values()),'routes',len(apis))
if __name__=='__main__':main()
