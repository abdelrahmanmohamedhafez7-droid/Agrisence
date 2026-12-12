"""Loopback-only fixture adapter. Python standard library, no backend connection."""
import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = {}
for file in (ROOT / 'fixtures/current').glob('*.json'):
    fixture = json.loads(file.read_text())
    if 'response' in fixture and fixture.get('method') == 'GET' and fixture.get('http_status') == 200:
        FIXTURES[fixture['path']] = fixture

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = self.path.split('?', 1)[0]
        if path == '/mock/health':
            return self.send_json(200, {'environment': 'MOCK_ONLY', 'contract_version': 'cp02b-partial', 'scenario': self.server.scenario, 'production_approved': False})
        if path in FIXTURES:
            f = FIXTURES[path]
            return self.send_json(200, {'environment': 'MOCK_ONLY', 'provenance': 'OBSERVED_CURRENT_FIXTURE_REPLAY', 'fixture_id': f['fixture_id'], 'data': f['response']})
        return self.send_json(404, {'environment': 'MOCK_ONLY', 'error': 'UNKNOWN_ROUTE'})

    def do_POST(self):
        return self.send_json(403, {'environment': 'MOCK_ONLY', 'error': 'MUTATIONS_NOT_IMPLEMENTED'})

    def send_json(self, status, obj):
        data = json.dumps(obj).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--scenario', choices=['fixture-replay'], default='fixture-replay')
    args = parser.parse_args()
    if args.host != '127.0.0.1' or not 1024 <= args.port <= 65535:
        parser.error('mock requires 127.0.0.1 and a port from 1024 to 65535')
    httpd = ThreadingHTTPServer((args.host, args.port), Handler)
    httpd.scenario = args.scenario
    try:
        httpd.serve_forever()
    finally:
        httpd.server_close()
