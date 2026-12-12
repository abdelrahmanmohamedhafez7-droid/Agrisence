"""Loopback-only deterministic development fixture adapter; never contacts a backend."""
import argparse
import copy
import json
import re
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'conformance'))
from validate_cp02b_r1b import Context

CTX = Context(ROOT)
INDEX = json.loads((ROOT / 'contracts/proposed/contract-index.json').read_text())['contracts']
PROPOSED = {}
for path in (ROOT / 'fixtures/proposed').glob('*.json'):
    x = json.loads(path.read_text())
    if 'fixture_id' in x:
        PROPOSED[x['fixture_id']] = x
CURRENT = {}
for path in (ROOT / 'fixtures/current').glob('*.json'):
    x = json.loads(path.read_text())
    if 'fixture_id' in x:
        CURRENT[(x['method'], x['path'])] = x

ROUTES = []
for c in INDEX:
    parts = re.split(r'(\{[^}]+\})', c['path'])
    pattern = ''.join('(?P<%s>[^/]+)' % p[1:-1] if p.startswith('{') else re.escape(p) for p in parts)
    ROUTES.append((c, re.compile('^' + pattern + '$')))

class Handler(BaseHTTPRequestHandler):
    server_version = 'AgriSenseLocalMock/2'
    def log_message(self, *args):
        pass
    def send_json(self, status, body):
        data = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('X-AgriSense-Environment', 'MOCK_ONLY')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)
    def fail(self, status, code, detail):
        self.send_json(status, {'environment':'MOCK_ONLY','production_approved':False,'error':{'code':code,'detail':detail}})
    def body(self):
        try:
            size = int(self.headers.get('Content-Length', '0'))
        except ValueError:
            self.fail(400,'INVALID_LENGTH','invalid content length'); return False, None
        if size < 0 or size > 1024 * 1024 or self.headers.get('Transfer-Encoding'):
            self.fail(400,'INVALID_LENGTH','unsupported body length or transfer encoding'); return False, None
        if not size: return True, None
        raw = self.rfile.read(size)
        if self.headers.get('Content-Type','').split(';')[0].strip().lower() != 'application/json':
            self.fail(415,'UNSUPPORTED_CONTENT_TYPE','application/json required'); return False, None
        try: return True, json.loads(raw)
        except (ValueError, UnicodeError):
            self.fail(400,'MALFORMED_JSON','body must be valid JSON'); return False, None
    def dispatch(self):
        u = urlsplit(self.path)
        if u.path == '/mock/health' and self.command == 'GET':
            return self.send_json(200,{'environment':'MOCK_ONLY','contract_version':'1.0.0','checkpoint':'CP02B-R2-PARTIAL','production_approved':False,'mode':'fixture-replay'})
        if u.path == '/mock/reset' and self.command == 'POST':
            if self.headers.get('X-Mock-Reset') != 'reset-local-only': return self.fail(403,'RESET_DENIED','explicit reset header required')
            with self.server.lock: self.server.operations.clear()
            return self.send_json(200,{'environment':'MOCK_ONLY','reset':'local-only'})
        ok, body = self.body()
        if not ok: return
        fixture = CURRENT.get((self.command,u.path))
        if fixture:
            if self.headers.get('X-Mock-Replay') != 'observed': return self.fail(403,'REPLAY_MODE_REQUIRED','set X-Mock-Replay: observed')
            if u.query or (self.command == 'POST' and body != fixture['request']) or (self.command == 'GET' and body is not None):
                return self.fail(422,'REPLAY_REQUEST_MISMATCH','only the recorded request can be replayed')
            return self.send_json(fixture['http_status'],{'environment':'MOCK_ONLY','provenance':'OBSERVED_CURRENT_FIXTURE_REPLAY','fixture_id':fixture['fixture_id'],'data':fixture['response']})
        matches = [(c,m) for c,p in ROUTES if (m:=p.fullmatch(u.path))]
        if not matches: return self.fail(404,'UNKNOWN_ROUTE','no registered mock route')
        allowed = [(c,m) for c,m in matches if c['method'] == self.command]
        if not allowed: return self.fail(405,'METHOD_NOT_ALLOWED','method does not match registered mock route')
        c, match = allowed[0]
        fid = self.headers.get('X-Mock-Fixture', c['contract_id']+'__success__happy_path')
        f = PROPOSED.get(fid)
        if not f or f['contract_id'] != c['contract_id']: return self.fail(400,'UNKNOWN_FIXTURE','fixture is not registered for this route')
        # Fixture selection is explicit; never infer success from an arbitrary request.
        template = f['request']
        raw_query = parse_qs(u.query,keep_blank_values=True)
        if any(len(v)!=1 for v in raw_query.values()): return self.fail(422,'INVALID_QUERY','duplicate query keys')
        query = {}
        for k, values in raw_query.items():
            v = values[0]; example = template['query'].get(k)
            if isinstance(example,bool): query[k] = {'true':True,'false':False}.get(v,v)
            elif isinstance(example,int):
                try: query[k] = int(v)
                except ValueError: query[k] = v
            else: query[k] = v
        headers = {k:self.headers[k] for k in ('x-request-id','x-correlation-id','authorization','x-idempotency-key') if self.headers.get(k) is not None}
        req = {'path_params':match.groupdict(),'query':query,'headers':headers}
        if body is not None: req['body'] = body
        if c['authentication_required'] and headers.get('authorization') != 'Bearer mock-access-token-0001':
            return self.fail(401,'UNAUTHENTICATED','synthetic token required')
        path_params = req['path_params']
        unit = path_params.get('unit_id')
        if unit and unit not in ('unit-greenhouse-01','unit-open-field-01'):
            return self.fail(403,'UNAUTHORIZED_SCOPE','unit not in synthetic scope')
        if path_params.get('farm_id') and path_params['farm_id'] != 'farm-nile-delta-01':
            return self.fail(403,'UNAUTHORIZED_SCOPE','farm not in synthetic scope')
        if c['contract_id'].startswith('G02-VENT') and unit == 'unit-open-field-01':
            return self.fail(403,'OPEN_FIELD_VENTILATION_FORBIDDEN','greenhouse ventilation is not permitted')
        if c['contract_id'].startswith(('G02-PUMP','G02-VENT')):
            journey = self.headers.get('X-Mock-Journey')
            if journey in ('J1','J2','J4','J5'):
                return self.fail(403,'PREPLANT_ACTUATION_FORBIDDEN','preplant actuation is not permitted')
            if (journey, unit) not in (('J3','unit-open-field-01'), ('J6','unit-greenhouse-01')):
                return self.fail(403,'EXPLICIT_CULTIVATION_REQUIRED','synthetic existing-cultivation journey and matching unit required')
        error = CTX.first_error(f['schema_refs']['request'], req)
        if error: return self.fail(422,'INVALID_INPUT',str(error))
        # Responses are only valid for the recorded semantic input; correlation headers may vary.
        if any(req.get(k)!=template.get(k) for k in ('path_params','query','body')):
            return self.fail(422,'FIXTURE_INPUT_MISMATCH','no verified fixture for the supplied parameters')
        if f['scenario'] == 'INVALID_INPUT': return self.fail(422,'INVALID_INPUT','intentionally invalid fixture request')
        response = copy.deepcopy(f['response']['body'])
        data = response.get('data', {})
        if c['contract_id'] == 'G02-VENT-INTENT-V1' and data.get('window') and (data['window']['window_id'] != path_params.get('window_id') or data['window']['requested_target'] != body.get('target')):
            return self.fail(409,'INCONSISTENT_FIXTURE','window identity or requested target does not match input')
        if c['contract_id'] == 'G02-PUMP-INTENT-V1' and data.get('intent') and data['intent']['trigger'] != body.get('trigger'):
            return self.fail(409,'INCONSISTENT_FIXTURE','pump trigger does not match input')
        if c['contract_id'] in ('G03-CAMERA-CAPTURE-STATUS-V1','G03-DISEASE-JOB-V1'):
            entity, key = ('capture','capture_id') if 'CAPTURE-STATUS' in c['contract_id'] else ('job','job_id')
            if data.get(entity) and data[entity][key] != path_params.get(key):
                return self.fail(409,'INCONSISTENT_FIXTURE','response resource differs from requested resource')
        if c['contract_id'] == 'G03-IMAGE-UPLOAD-V1' and data.get('upload') and any(data['upload'][k] != body[k] for k in ('capture_id','crop_session_id','crop_id','content_type','content_length_bytes','sha256')):
            return self.fail(409,'INCONSISTENT_FIXTURE','receipt does not match uploaded metadata')
        response['request_id'] = headers.get('x-request-id',response['request_id'])
        response['correlation_id'] = headers.get('x-correlation-id',response['correlation_id'])
        error = CTX.first_error(f['schema_refs']['response'],response)
        if error: return self.fail(500,'INVALID_MOCK_RESPONSE',str(error))
        key = headers.get('x-idempotency-key')
        if key and c['idempotent']:
            fingerprint = json.dumps([c['contract_id'],path_params,query,body],sort_keys=True)
            with self.server.lock:
                previous = self.server.operations.get(key)
                if previous:
                    return self.fail(409,'DUPLICATE_OPERATION' if previous == fingerprint else 'CONFLICT','idempotency key already used')
                if f['variant'] in ('success','pending'): self.server.operations[key] = fingerprint
        self.send_json(f['response']['status'],response)
    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = dispatch

if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--host',default='127.0.0.1')
    p.add_argument('--port',type=int,default=8765)
    p.add_argument('--scenario',choices=['fixture-replay'],default='fixture-replay')
    a = p.parse_args()
    if a.host != '127.0.0.1' or not 1024 <= a.port <= 65535: p.error('mock requires 127.0.0.1 and a port from 1024 to 65535')
    server = ThreadingHTTPServer((a.host,a.port),Handler)
    server.operations = {}; server.lock = threading.Lock()
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()
