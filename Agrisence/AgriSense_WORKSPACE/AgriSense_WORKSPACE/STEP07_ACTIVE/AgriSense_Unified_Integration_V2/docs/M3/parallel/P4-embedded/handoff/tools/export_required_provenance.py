#!/usr/bin/env python3
"""Optional exact provenance export; no working/remote branch changes, scratch detached HEAD only."""
import argparse,hashlib,json,subprocess,tempfile
from pathlib import Path
BASE='ad0ee98dfd76346f7e0e341b0558d8a023cf08d3';TIP='76012aebc853ca05cfb214b81419173082c93cff'
def export(repo,out):
    def run(*a,**kw):return subprocess.run(['git',*a],check=True,capture_output=True,**kw)
    for obj in [BASE,TIP,'02b357f066d7eaf0fe49b4f5da11033a8f035391']:run('-C',str(repo),'cat-file','-e',obj+'^{commit}')
    objects=Path(run('-C',str(repo),'rev-parse','--git-path','objects').stdout.decode().strip());objects=(repo/objects).resolve()if not objects.is_absolute()else objects
    with tempfile.TemporaryDirectory(prefix='cp07-provenance-')as td:
        bare=Path(td)/'export.git';run('init','--bare','-q',str(bare));(bare/'objects/info/alternates').write_text(str(objects)+'\n');run('--git-dir='+str(bare),'update-ref','--no-deref','HEAD',TIP);run('--git-dir='+str(bare),'-c','pack.threads=1','bundle','create',str(out),'HEAD','^'+BASE)
        isolated=Path(td)/'verify.git';run('init','--bare','-q',str(isolated));run('--git-dir='+str(isolated),'fetch','--no-tags',str(repo),BASE);run('--git-dir='+str(isolated),'bundle','verify',str(out));run('--git-dir='+str(isolated),'fetch',str(out),'HEAD')
        for obj in [TIP,'02b357f066d7eaf0fe49b4f5da11033a8f035391']:run('--git-dir='+str(isolated),'cat-file','-e',obj+'^{commit}')
    raw=out.read_bytes();return {'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),'isolated_verify_fetch':'PASS','prerequisite':BASE,'tip':TIP,'qualification':'Original R2 provenance ancestry closure since BASE, no working repository refs or remote writes. Existing prerequisite objects required; no mock replacement.'}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--repository',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();print(json.dumps(export(a.repository.resolve(),a.output.resolve()),indent=2))
