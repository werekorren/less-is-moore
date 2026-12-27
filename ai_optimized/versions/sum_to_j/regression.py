#!/usr/bin/env python3
"""Regression tests. Full K=9 legacy comparison optional."""
import argparse,os,re,subprocess,tempfile
from pathlib import Path
src=Path(__file__).resolve().parent
ap=argparse.ArgumentParser(description=__doc__)
ap.add_argument('--threads',type=int,default=4)
ap.add_argument('--legacy',action='store_true',help='also run slower K9 original reference')
a=ap.parse_args()
env=os.environ.copy()
for key in list(env):
    if key.startswith('MOORE_'):env.pop(key)
env['OMP_DYNAMIC']='FALSE'
with tempfile.TemporaryDirectory() as td:
    d=Path(td)
    def run(k,check,target,algo='optimized',extra=''):
        binary=d/f'k{k}_{check}_{algo}'
        subprocess.run(['make',f'K={k}',f'CHECK={check}',f'ALGO={algo}',f'OUT={binary}',f'EXTRA={extra}'],cwd=src,check=True)
        pr=subprocess.run([str(binary),str(a.threads),str(target)],cwd=d,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,check=True)
        log=d/f'{binary.name}.log';log.write_text(pr.stdout)
        if k==7:
            subprocess.run(['python3',str(src/'verify_moore_output.py'),str(log)],check=True)
            assert 'Found graph.' in pr.stdout
        else:
            assert 'EXHAUSTED frontier:' in pr.stdout and 'No graph found.' in pr.stdout,pr.stdout
            m=re.search(r'^nodes=(\d+) assignments=(\d+)',pr.stdout,re.M)
            assert m,pr.stdout
            actual=tuple(map(int,m.groups()))
            expected=(2920685,11252982) if algo=='legacy' else {8:(588,1557),9:(125935,465299)}[k]
            assert actual==expected,(k,check,actual,expected)
            print(f'PASS K={k} CHECK={check} {algo}: {actual}')
    run(7,2,128,extra='-DMOORE_AUDIT_INTERVAL=16 -DPATH_AUDIT_MASK=15')
    for check in (0,1,2):
        run(8,check,128,extra='-DMOORE_AUDIT_INTERVAL=16 -DPATH_AUDIT_MASK=15')
        run(9,check,768,extra='-DMOORE_AUDIT_INTERVAL=256 -DPATH_AUDIT_MASK=127 -DMOORE_REGIN_SAMPLE_MASK=127')
    if a.legacy:run(9,1,768,algo='legacy')
print('ALL REGRESSION TESTS PASSED')
