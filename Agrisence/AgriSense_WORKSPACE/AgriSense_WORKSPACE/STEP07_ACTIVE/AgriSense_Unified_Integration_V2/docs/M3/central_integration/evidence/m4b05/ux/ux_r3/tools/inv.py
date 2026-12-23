import hashlib,json,sys
from pathlib import Path
P='Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2'
T=Path('/home/user/uxr3/trees')
sha=lambda p: hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None
base='docs/M3/evidence/f02-b3-2-s3-r25/g01-g02-independent-source-inventory.json'
ad='docs/M3/central_integration/evidence/cp01-b/r4-r3-r4-r3-s3-reconciliation/source-adoption/candidate-source-adoption.json'
cp='docs/M3/central_integration/evidence/cp00-r1/cp01_protected_identities.json'
out={}
for c in('6758e12','256afac'):
    R=T/c/P
    inv=json.load(open(R/base))['source_files']; rec=json.load(open(R/ad)); prot=json.load(open(R/cp))
    o=out[c]={}
    o['docs']={k:sha(R/k) for k in(base,ad,cp)}
    o['r25_population']=len(inv)
    o['r25_drift']={p:{'recorded':d,'live':sha(R/p)} for p,d in inv.items() if sha(R/p)!=d}
    o['adoption_drift']={r['path']:{'disposition':r['disposition'],'adopted':r['adopted_digest'],'live':sha(R/r['path'])} for r in rec['sources'] if sha(R/r['path'])!=r['adopted_digest']}
    o['protected_drift']={r['path']:{'categories':r['categories'],'recorded':r['sha256'],'live':sha(T/c/r['repository_path'])} for r in prot['records'] if sha(T/c/r['repository_path'])!=r['sha256']}
    o['protected_population']=len(prot['records'])
a,b=out['6758e12'],out['256afac']
for k in('r25_drift','adoption_drift','protected_drift'):
    print(k,'before',len(a[k]),'after',len(b[k]),'NEW',sorted(set(b[k])-set(a[k])),'GONE',sorted(set(a[k])-set(b[k])),'CHANGED',[p for p in a[k] if p in b[k] and a[k][p]['live']!=b[k][p]['live']])
    for p in a[k]: print('   pre-existing',p)
print('docs equal',a['docs']==b['docs']); json.dump(out,open('/home/user/uxr3/inventory_compare.json','w'),indent=1)
