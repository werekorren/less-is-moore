#!/usr/bin/env python3
"""CHECK=2 differential correctness suite for this round.
Different heuristics or exact pruning may legitimately change tree counts.
For representation-only experiments, counts must be exactly conserved.
"""
import argparse,os,re,subprocess as sp,csv
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
src=Path(__file__).resolve().parent
ap=argparse.ArgumentParser(description=__doc__)
ap.add_argument('--output',type=Path,required=True)
ap.add_argument('--workers',type=int,default=3)
ap.add_argument('--probe10',action='store_true')
a=ap.parse_args();root=a.output.resolve();root.mkdir(parents=True,exist_ok=False)
env={k:v for k,v in os.environ.items() if not k.startswith('MOORE_')};env['OMP_DYNAMIC']='false'
variants={'reference':'','backjump':'-DCONFLICT_MODE=1','nogood':'-DCONFLICT_MODE=2','unit':'-DCONFLICT_MODE=3','pressure':'-DBRANCH_HEURISTIC=1','discriminate':'-DBRANCH_HEURISTIC=2','weight':'-DBRANCH_HEURISTIC=3','unrooted':'-DDEEP_FRONTIER_ISO=1','pack':'-DCPU_PACK_MASKS=1','layout':'-DCPU_PACK_MASKS=1 -DCPU_COLUMN_LAYOUT=1','simd':'-DCPU_PACK_MASKS=1 -DCPU_COLUMN_LAYOUT=1 -DCPU_SIMD_COMPOSE=1','default':''}
# Explicit overrides for the pure reference will be added if a representation
# experiment is adopted as a compile-time default.
check='-DMOORE_AUDIT_INTERVAL=256 -DMOORE_REGIN_SAMPLE_MASK=127 -DPATH_AUDIT_MASK=127'
exact={'reference','pack','layout','simd','default'}
def run(case):
    v,k=case;d=root/f'{v}_k{k}';d.mkdir();b=d/'solver';flags=variants[v]
    with (d/'build.log').open('w') as f:
        sp.run(['make',f'K={k}','CHECK=2',f'OUT={b}',f'EXTRA={flags} {check}','CFLAGS=-std=c11 -O2 -march=native -fopenmp -DNDEBUG -Wall -Wextra'],cwd=src,env=env,stdout=f,stderr=sp.STDOUT,check=True)
    p=sp.run([str(b),'2',str(768 if k==9 else 128)],cwd=d,env=env,stdout=sp.PIPE,stderr=sp.STDOUT,text=True,timeout=300);(d/'result.log').write_text(p.stdout);p.check_returncode()
    if k==7:
        assert 'Found graph.' in p.stdout;sp.run(['python3',str(src/'verify_moore_output.py'),str(d/'result.log')],check=True)
    else:
        assert 'No graph found.' in p.stdout and 'EXHAUSTED frontier:' in p.stdout
        n=tuple(map(int,re.search(r'^nodes=(\d+) assignments=(\d+)',p.stdout,re.M).groups()))
        if v in exact:assert n=={8:(588,1557),9:(125935,465299)}[k],(v,k,n)
    print('PASS',v,k,flush=True)
with ThreadPoolExecutor(max_workers=a.workers) as e:list(e.map(run,[(v,k) for v in variants for k in (7,8,9)]))
if a.probe10:
    data={}
    for v in ('reference','backjump','nogood','unit','pack','layout','simd','default'):
        b=root/f'probe_{v}';cmd=['gcc','-std=c11','-O3','-march=native','-fopenmp','-DNDEBUG','-DK=10','-DMOORE_CHECK_LEVEL=2','-DDEPTH_SAMPLE_STRIDE=1',*variants[v].split(),*check.split(),str(src/'sumj_probe.c'),'-o',str(b),'-lm'];sp.run(cmd,cwd=src,env=env,check=True)
        for id in (17,89,233):
            p=sp.run([str(b),'768',str(id),'5'],check=True,cwd=root,env=env,stdout=sp.PIPE,stderr=sp.STDOUT,text=True,timeout=300);(root/f'probe_{v}_{id}.log').write_text(p.stdout)
            path=re.search(r'^PREFIX .*?path=(.*)$',p.stdout,re.M)[1];n=re.search(r'PROBE result=0 nodes=(\d+) assignments=(\d+) hist=([0-9a-f]+)',p.stdout).groups()
            if v=='reference':data[id]=(path,n)
            else:
                assert data[id][0]==path,(v,id)
                if v in exact:assert data[id][1]==n,(v,id,n,data[id])
            print('PASS K10',v,id,n,flush=True)
print('All next-round regressions passed.',flush=True)
