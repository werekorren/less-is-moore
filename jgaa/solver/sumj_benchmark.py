#!/usr/bin/env python3
"""Reproduce the sum-to-J A/B experiments, one candidate at a time.
Search-only K10 probe times are not full-run estimates. Avoid concurrent work
on the host while benchmarking. Each solver uses identical frontier paths."""
import argparse,csv,os,re,subprocess as sp,statistics
from pathlib import Path
src=Path(__file__).resolve().parent
ap=argparse.ArgumentParser(description=__doc__)
ap.add_argument('--output',type=Path,required=True)
ap.add_argument('--threads',type=int,default=4)
ap.add_argument('--repeats',type=int,default=5)
ap.add_argument('--probe-cap',type=float,default=30)
a=ap.parse_args()
root=a.output.resolve();root.mkdir(parents=True,exist_ok=False)
env={k:v for k,v in os.environ.items() if not k.startswith('MOORE_')}
env.update(OMP_DYNAMIC='false')
env.setdefault('OMP_PLACES','cores');env.setdefault('OMP_PROC_BIND','close')
flags={'previous':'-DSUMJ_DIRTY=0','A':'-DSUMJ_DIRTY=1',
       'early':'-DSUMJ_DIRTY=1 -DSUMJ_MIN_DEGREE=0',
       'dual':'-DSUMJ_DIRTY=1 -DDUAL_BLOCK_MATCH=1',
       'transpose':'-DSUMJ_DIRTY=1 -DTRANSPOSE_CANON=1',
       'B':'-DSUMJ_DIRTY=2'}
def run(cmd,log,cap=None):
    try:
        p=sp.run([str(x) for x in cmd],cwd=root,env=env,stdout=sp.PIPE,stderr=sp.STDOUT,text=True,timeout=cap)
        log.write_text(p.stdout)
        return p.returncode,p.stdout
    except sp.TimeoutExpired as e:
        raw=e.stdout or b''
        if isinstance(raw,bytes):raw=raw.decode(errors='replace')
        log.write_text(raw+'\nCENSORED: time cap reached\n')
        return 124,raw
for v,f in flags.items():
    with (root/f'{v}.build.log').open('w') as log:
        sp.run(['make','K=9','CHECK=1',f'OUT={root/v}',f'EXTRA={f}'],cwd=src,env=env,check=True,stdout=log,stderr=sp.STDOUT)
        if v!='transpose':
            sp.run(['gcc','-std=c11','-O3','-march=native','-flto','-fopenmp','-DNDEBUG','-DK=10','-DMOORE_CHECK_LEVEL=1','-DDEPTH_SAMPLE_STRIDE=1',*f.split(),str(src/'sumj_probe.c'),'-o',str(root/f'probe_{v}'),'-lm'],cwd=src,env=env,check=True,stdout=log,stderr=sp.STDOUT)
rows=[]
for base,new in [('previous','A'),('A','early'),('A','dual'),('A','transpose'),('previous','B')]:
    batch=base+'_'+new
    for i in range(a.repeats):
        for v in ([base,new] if i%2==0 else [new,base]):
            rc,t=run([root/v,a.threads,768],root/f'k9_{batch}_{v}_{i}.log')
            assert rc==0 and 'EXHAUSTED frontier:' in t
            n=re.search(r'^nodes=(\d+) assignments=(\d+)',t,re.M)
            w=re.search(r'Wall time: ([0-9.]+)',t)
            jobs=re.search(r'(\d+) adaptive MRV jobs',t)
            rows.append(dict(batch=batch,degree=9,variant=v,repeat=i,job_id='',steps='',status='exhausted',jobs=int(jobs[1]),nodes=int(n[1]),assignments=int(n[2]),seconds=float(w[1]),depth_hash='',prefix=''))
    for v in (base,new):
        print(batch,v,statistics.median(r['seconds'] for r in rows if r['batch']==batch and r['variant']==v),flush=True)
for steps,ids,variants,repeats in [(8,[17,89,233,305,377,449],['previous','A','early','dual'],1),(6,[17,89,233],['previous','B'],4)]:
    for i in range(repeats):
        for id in ids:
            prefixes=[]
            for v in (variants if i%2==0 else variants[::-1]):
                rc,t=run([root/f'probe_{v}',768,id,steps],root/f'k10_{steps}_{id}_{v}_{i}.log',a.probe_cap)
                prefix=re.search(r'^PREFIX .*?path=(.*)$',t,re.M)
                if prefix:prefixes.append(prefix[1])
                n=re.search(r'PROBE result=0 nodes=(\d+) assignments=(\d+) hist=([0-9a-f]+) wall=([0-9.]+)',t)
                assert rc in (0,124),(v,id,rc,t)
                assert rc!=0 or n
                rows.append(dict(batch=f'probe{steps}',degree=10,variant=v,repeat=i,job_id=id,steps=steps,status='exhausted' if n else 'censored',jobs=1,nodes=int(n[1]) if n else '',assignments=int(n[2]) if n else '',seconds=float(n[4]) if n else '',depth_hash=n[3] if n else '',prefix=prefix[1] if prefix else ''))
            assert len(set(prefixes))<=1,(id,prefixes)
with (root/'benchmark.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
print('Wrote benchmark.csv; censored subtrees are not used as completed results.')
