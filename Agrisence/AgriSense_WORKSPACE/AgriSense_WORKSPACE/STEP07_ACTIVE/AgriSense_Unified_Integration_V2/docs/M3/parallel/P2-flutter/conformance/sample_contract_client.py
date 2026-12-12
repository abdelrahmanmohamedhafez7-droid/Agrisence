"""Explicit loopback-only smoke client for partial read-only mock."""
import argparse
import json
import urllib.request

p = argparse.ArgumentParser()
p.add_argument('--profile', choices=['mock', 'approved_staging_candidate'], required=True)
p.add_argument('--port', type=int, default=8765)
a = p.parse_args()
if a.profile != 'mock' or not 1024 <= a.port <= 65535:
    p.error('only loopback mock is executable; staging requires separate approval')
for path in ('/mock/health', '/api/v1/health', '/api/v1/integration/status', '/api/v1/profiles/crops'):
    with urllib.request.urlopen(f'http://127.0.0.1:{a.port}{path}', timeout=3) as r:
        data = json.load(r)
        assert data['environment'] == 'MOCK_ONLY'
        print(path, r.status, data.get('fixture_id', data.get('contract_version')))
