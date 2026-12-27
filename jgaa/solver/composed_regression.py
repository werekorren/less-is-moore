#!/usr/bin/env python3
"""Exercise all composed-propagation configurations with CHECK=2.
Compare complete deterministic counts to the prior solver for k=8 and 9,
and independently verify a k=7 solution. Optional fixed k=10 prefixes."""
import argparse,os,re,subprocess as sp,tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
src=Path(__file__).resolve().parent
ap=argparse.ArgumentParser(description=__doc__)
ap.add_argument('--output',type=Path)
ap.add_argument('--threads',type=int,default=4)
ap.add_argument('--probe10',action='store_true')
a=ap.parse_args()
env={k:v for k,v in os.environ.items() if not k.startswith('MOORE_')}
env['OMP_DYNAMIC']='false'
root=a.output.resolve() if a.output else Path(tempfile.mkdtemp(prefix='composed_check_'))
if a.output:root.mkdir(parents=True,exist_ok=False)
off='-DCOMPOSED_INCREMENTAL=0 -DCOMPOSED_NOOP_CACHE=0 -DCOMPOSED_SLOT_CACHE=0 -DCOMPOSED_PACKED=0 -DCOMPOSED_FUSED=0 -DCOMPOSED_NONEMPTY=0 -DCOMPOSED_CERTIFICATE=0'
variants={'reference':off,'epoch':off+' -UCOMPOSED_INCREMENTAL -DCOMPOSED_INCREMENTAL=1',
          'precise':off+' -UCOMPOSED_INCREMENTAL -DCOMPOSED_INCREMENTAL=2',
          'inverse_watch':off+' -UCOMPOSED_INCREMENTAL -DCOMPOSED_INCREMENTAL=3',
          'node_local':off+' -UCOMPOSED_INCREMENTAL -DCOMPOSED_INCREMENTAL=4',
          'noop':off+' -UCOMPOSED_NOOP_CACHE -DCOMPOSED_NOOP_CACHE=1',
          'slot':off+' -UCOMPOSED_SLOT_CACHE -DCOMPOSED_SLOT_CACHE=1',
          'packed':off+' -UCOMPOSED_NOOP_CACHE -DCOMPOSED_NOOP_CACHE=1 -UCOMPOSED_PACKED -DCOMPOSED_PACKED=1',
          'fused':off+' -UCOMPOSED_FUSED -DCOMPOSED_FUSED=1',
          'nonempty':off+' -UCOMPOSED_NONEMPTY -DCOMPOSED_NONEMPTY=1',
          'certificate':off+' -UCOMPOSED_NONEMPTY -DCOMPOSED_NONEMPTY=1 -UCOMPOSED_CERTIFICATE -DCOMPOSED_CERTIFICATE=1',
          'default':''}
check='-DMOORE_AUDIT_INTERVAL=256 -DMOORE_REGIN_SAMPLE_MASK=127 -DPATH_AUDIT_MASK=127 -DCOMPOSED_AUDIT_MASK=31'
def run(item):
    v,k=item;case=root/f'{v}_k{k}';case.mkdir()
    flags=variants[v]
    with (case/'build.log').open('w') as log:
        sp.run(['make',f'K={k}','CHECK=2',f'OUT={case/"solver"}',f'EXTRA={flags} {check}','CFLAGS=-std=c11 -O2 -fopenmp -DNDEBUG -Wall -Wextra'],cwd=src,env=env,check=True,stdout=log,stderr=sp.STDOUT)
    p=sp.run([str(case/'solver'),str(a.threads),str(128 if k<9 else 768)],cwd=case,env=env,stdout=sp.PIPE,stderr=sp.STDOUT,text=True)
    (case/'result.log').write_text(p.stdout);assert p.returncode==0,(v,k,p.stdout[-2000:])
    if k==7:
        sp.run(['python3',str(src/'verify_moore_output.py'),str(case/'result.log')],check=True)
    else:
        assert 'EXHAUSTED frontier:' in p.stdout and 'No graph found.' in p.stdout,(v,k)
        n=re.search(r'^nodes=(\d+) assignments=(\d+)',p.stdout,re.M)
        if v not in ('nonempty','certificate'):
            assert tuple(map(int,n.groups()))=={8:(588,1557),9:(125935,465299)}[k],(v,k,n.groups())
        elif k==9:
            assert tuple(map(int,n.groups()))==(125935,465158),(v,k,n.groups())
    print('PASS',v,k,flush=True)
with ThreadPoolExecutor(max_workers=3) as pool:
    list(pool.map(run,[(v,k) for v in variants for k in (7,8,9)]))
for k in (8,9):
    counts=[re.search(r'^nodes=(\d+) assignments=(\d+)',(root/f'{v}_k{k}'/'result.log').read_text(),re.M).groups() for v in ('nonempty','certificate')]
    assert counts[0]==counts[1],(k,counts)
if a.probe10:
    # independent intensive audits and exact-prefix comparison
    previous={}
    for v in ('reference','certificate','default'):
        b=root/f'probe_{v}';flags=variants[v]
        sp.run(['gcc','-std=c11','-O3','-march=native','-fopenmp','-DNDEBUG','-DK=10','-DMOORE_CHECK_LEVEL=2','-DDEPTH_SAMPLE_STRIDE=1',*flags.split(),*check.split(),str(src/'sumj_probe.c'),'-o',str(b),'-lm'],check=True,cwd=src,env=env)
        for id in (17,89,233):
            p=sp.run([str(b),'768',str(id),'5'],check=True,cwd=root,env=env,stdout=sp.PIPE,stderr=sp.STDOUT,text=True)
            (root/f'probe_{v}_{id}.log').write_text(p.stdout)
            key=re.search(r'^PREFIX .*?path=(.*)$',p.stdout,re.M)[1],re.search(r'PROBE result=0 nodes=(\d+) assignments=(\d+) hist=([0-9a-f]+)',p.stdout).groups()
            if v=='reference':previous[id]=key
            elif v=='default':assert previous[id]==key,(id,previous[id],key)
            else:
                # Eager detection of empty incidences can alter assignment counts.
                assert previous[id][0]==key[0] and previous[id][1][0]==key[1][0] and previous[id][1][2]==key[1][2],(id,previous[id],key)
                assert int(key[1][1])<=int(previous[id][1][1]),(id,previous[id],key)
    print('PASS K10 exact prefixes, default counts and histograms; certificate nodes/histograms conserved on these probes (eager contradiction detection may reduce assignments)',flush=True)
print('All composed-propagation regressions passed.',flush=True)
