"""Loopback-only explicit mock client. Executes incomplete read-only journey prefixes."""
import argparse
import json
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
ROOT = Path(__file__).resolve().parent.parent

def get(base, path, method='GET', headers=None, body=None):
    h = dict(headers or {})
    raw = None
    if body is not None:
        h['Content-Type'] = 'application/json'; raw = json.dumps(body).encode()
    try:
        with urlopen(Request(base + path, data=raw, headers=h, method=method), timeout=4) as r:
            return r.status, json.load(r)
    except HTTPError as e:
        return e.code, json.load(e)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--profile',choices=['mock','approved_staging_candidate'],required=True)
    p.add_argument('--port',type=int,default=8765)
    p.add_argument('--journey',choices=['all','J1','J2','J3','J4','J5','J6'],default='all')
    a=p.parse_args()
    if a.profile != 'mock' or not 1024 <= a.port <= 65535: p.error('only explicit loopback mock profile is executable; staging requires separate approval')
    base='http://127.0.0.1:'+str(a.port)
    try:
        code, health = get(base,'/mock/health')
        if code != 200 or health.get('environment') != 'MOCK_ONLY': raise ValueError('target is not explicitly mock-only')
        print('health',json.dumps(health,sort_keys=True))
        code, replay = get(base,'/api/v1/health',headers={'X-Mock-Replay':'observed'})
        if code != 200 or replay.get('provenance') != 'OBSERVED_CURRENT_FIXTURE_REPLAY': raise ValueError('fixture replay failed')
        print('replay',replay['fixture_id'])
        scenarios=json.loads((ROOT/'mock/scenarios.json').read_text())['journeys']
        contracts={c['contract_id']:c for c in json.loads((ROOT/'contracts/proposed/contract-index.json').read_text())['contracts']}
        for j in scenarios:
            if a.journey not in ('all',j['id']): continue
            for fid in j['fixtures']:
                f=json.loads((ROOT/'fixtures/proposed'/f'{fid}.json').read_text());req=f['request'];c=contracts[f['contract_id']];path=c['path']
                for k,value in req['path_params'].items(): path=path.replace('{'+k+'}',value)
                if req['query']: path+='?'+urlencode({k:(str(v).lower() if isinstance(v,bool) else v) for k,v in req['query'].items()})
                headers=dict(req['headers'], **{'X-Mock-Fixture':fid,'X-Mock-Journey':j['id']})
                code,data=get(base,path,c['method'],headers,req.get('body'))
                if code != f['expected_status'] or data.get('contract',{}).get('classification') != 'PROPOSED_MOCK_ONLY': raise ValueError('mock fixture failed: '+fid+' '+str(code))
                print(j['id'],fid,code)
            print(j['id'],'INCOMPLETE:',j['missing'])
        return 0
    except (OSError, URLError, ValueError, KeyError) as e:
        print('mock client failed:',e,file=sys.stderr);return 1
if __name__=='__main__': sys.exit(main())
