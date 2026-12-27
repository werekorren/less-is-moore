#!/usr/bin/env python3
"""Populate the common-driver wall-time table for k=7,8,9.
No theorem filter, no extrapolated or incomplete timings counted as exhaustion."""
import argparse,csv,os,re,statistics,subprocess as sp
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
src=Path(__file__).resolve().parent
ap=argparse.ArgumentParser(description=__doc__)
ap.add_argument('--output',type=Path,required=True)
ap.add_argument('--threads',type=int,default=4)
ap.add_argument('--small-repeats',type=int,default=5)
ap.add_argument('--large-repeats',type=int,default=1)
ap.add_argument('--cap9',type=float,default=150)
a=ap.parse_args()
root=a.output.resolve();root.mkdir(parents=True,exist_ok=False)
env={k:v for k,v in os.environ.items() if not k.startswith('MOORE_')}
env['OMP_DYNAMIC']='false';env.setdefault('OMP_PLACES','cores');env.setdefault('OMP_PROC_BIND','close')
off='-DCOMPOSED_INCREMENTAL=0 -DCOMPOSED_NOOP_CACHE=0 -DCOMPOSED_SLOT_CACHE=0 -DCOMPOSED_PACKED=0 -DCOMPOSED_FUSED=0'
variants={'no_frontier_sym':('legacy','-DENABLE_FRONTIER_SYMMETRY_CANON=0 '+off),
          'transpositions':('legacy','-DENABLE_FULL_ORBIT_SYMMETRY=0 -DENABLE_FRONTIER_CANON_DEDUP=0 '+off),
          'residual_orbits':('legacy',off),
          'sum_to_j':('optimized',off),
          'final':('optimized','')}
def build(item):
    v,k=item;algo,extra=variants[v];b=root/f'{v}_k{k}'
    # Parallel compilation only, never parallel timed runs.
    with (root/f'{b.name}.build.log').open('w') as log:
        sp.run(['make',f'K={k}','CHECK=1',f'ALGO={algo}',f'OUT={b}',f'EXTRA={extra}'],cwd=src,env=env,check=True,stdout=log,stderr=sp.STDOUT)
with ThreadPoolExecutor(max_workers=3) as pool:
    list(pool.map(build,[(v,k) for k in (7,8,9) for v in variants]))
rows=[]
for k in (7,8,9):
    target=128 if k<9 else 768
    for i in range(a.small_repeats if k<9 else a.large_repeats):
        for v in (list(variants) if i%2==0 else list(variants)[::-1]):
            b=root/f'{v}_k{k}'
            log=root/f'{v}_k{k}_{i}.log'
            try:
                p=sp.run([str(b),str(a.threads),str(target)],cwd=root,env=env,stdout=sp.PIPE,stderr=sp.STDOUT,text=True,timeout=a.cap9 if k==9 else 30)
            except sp.TimeoutExpired as e:
                log.write_text((e.stdout or b'').decode(errors='replace')+'\nCENSORED\n')
                rows.append(dict(variant=v,k=k,repeat=i,threads=a.threads,target=target,actual_jobs='',seconds='',nodes='',assignments='',result='censored'))
                print(v,k,'censored',flush=True);continue
            log.write_text(p.stdout)
            assert p.returncode==0,(v,k,p.returncode)
            if k==7:
                sp.run(['python3',str(src/'verify_moore_output.py'),str(log)],check=True,stdout=sp.DEVNULL)
                assert 'Found graph.' in p.stdout
                result='verified_graph'
            else:
                assert 'EXHAUSTED frontier:' in p.stdout and 'No graph found.' in p.stdout,(v,k,p.stdout)
                result='exhausted'
            n=re.search(r'^nodes=(\d+) assignments=(\d+)',p.stdout,re.M)
            w=re.search(r'Wall time: ([0-9.]+)',p.stdout)
            j=re.search(r'(\d+) adaptive MRV jobs',p.stdout)
            rows.append(dict(variant=v,k=k,repeat=i,threads=a.threads,target=target,actual_jobs=int(j[1]),seconds=float(w[1]),nodes=int(n[1]),assignments=int(n[2]),result=result))
            print(v,k,i,w[1],n.groups(),result,flush=True)
            with (root/'timing_table.csv').open('w',newline='') as f:
                out=csv.DictWriter(f,fieldnames=rows[0]);out.writeheader();out.writerows(rows)
for v in variants:
    print(v,[(k,round(statistics.median(r['seconds'] for r in rows if r['variant']==v and r['k']==k and r['seconds']!=''),6)) for k in (7,8,9) if any(r['variant']==v and r['k']==k and r['seconds']!='' for r in rows)],flush=True)
