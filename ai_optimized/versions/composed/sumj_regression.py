#!/usr/bin/env python3
"""Check all experimental sum-to-J variants with intensive independent validation.
The production worker tree is not assumed invariant across stronger propagators."""
import argparse, os, re, subprocess, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
src=Path(__file__).resolve().parent
ap=argparse.ArgumentParser(description=__doc__)
ap.add_argument('--output', type=Path)
ap.add_argument('--threads',type=int,default=4)
a=ap.parse_args()
env={k:v for k,v in os.environ.items() if not k.startswith('MOORE_')}
env.update(OMP_DYNAMIC='false')
variants={'reference':'-DSUMJ_DIRTY=0',
          'direct_dirty':'-DSUMJ_DIRTY=1',
          'direct_early':'-DSUMJ_DIRTY=1 -DSUMJ_MIN_DEGREE=0',
          'dual_block':'-DSUMJ_DIRTY=1 -DDUAL_BLOCK_MATCH=1',
          'transpose':'-DSUMJ_DIRTY=1 -DTRANSPOSE_CANON=1',
          'order_preserving':'-DSUMJ_DIRTY=2'}
if a.output:
    root=a.output.resolve();root.mkdir(parents=True,exist_ok=False)
else:
    tmp=tempfile.TemporaryDirectory();root=Path(tmp.name)
def run(item):
    label,flags,k,target=item
    case=root/f'{label}_{k}';case.mkdir()
    out=case/'solver'
    check='-DMOORE_AUDIT_INTERVAL=256 -DMOORE_REGIN_SAMPLE_MASK=127 -DPATH_AUDIT_MASK=127'
    with (root/f'{label}_{k}.build.log').open('w') as f:
        subprocess.run(['make',f'K={k}','CHECK=2',f'OUT={out}',f'EXTRA={flags} {check}','CFLAGS=-std=c11 -O2 -fopenmp -DNDEBUG -Wall -Wextra'],cwd=src,check=True,stdout=f,stderr=subprocess.STDOUT)
    p=subprocess.run([str(out),str(a.threads),str(target)],cwd=case,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,check=True)
    log=root/f'{label}_{k}.log';log.write_text(p.stdout)
    if k==7:
        subprocess.run(['python3',str(src/'verify_moore_output.py'),str(log)],check=True)
        assert 'Found graph.' in p.stdout
    else:
        assert 'EXHAUSTED frontier:' in p.stdout and 'No graph found.' in p.stdout
        m=re.search(r'^nodes=(\d+) assignments=(\d+)',p.stdout,re.M)
        assert m
        n=tuple(map(int,m.groups()))
        if label in ('reference','order_preserving'):
            assert n=={8:(588,1557),9:(125935,465299)}[k],(label,k,n)
    print(f'PASS {label} K={k} CHECK=2',flush=True)
with ThreadPoolExecutor(max_workers=3) as pool:
    list(pool.map(run,[(label,flags,k,target) for label,flags in variants.items() for k,target in [(7,128),(8,128),(9,768)]]))
print('All variants passed exhaustive K8/K9 and independent K7 solution verification.',flush=True)
