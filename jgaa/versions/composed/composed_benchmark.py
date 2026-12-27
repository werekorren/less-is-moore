#!/usr/bin/env python3
"""Paired K9 exhaustion and fixed-prefix K10 benchmarks, one candidate at a time."""
import argparse,csv,os,re,statistics,subprocess as sp
from pathlib import Path
src=Path(__file__).resolve().parent
ap=argparse.ArgumentParser(description=__doc__)
ap.add_argument('--output',type=Path,required=True)
ap.add_argument('--threads',type=int,default=4)
ap.add_argument('--repeats',type=int,default=5)
ap.add_argument('--probe-repeats',type=int,default=1)
ap.add_argument('--only',choices=['epoch','precise','inverse_watch','noop','slot','node_local','packed','fused','nonempty','certificate'])
a=ap.parse_args();root=a.output.resolve();root.mkdir(parents=True,exist_ok=False)
env={k:v for k,v in os.environ.items() if not k.startswith('MOORE_')}
env['OMP_DYNAMIC']='false';env.setdefault('OMP_PLACES','cores');env.setdefault('OMP_PROC_BIND','close')
variants={'epoch':'-DCOMPOSED_INCREMENTAL=1','precise':'-DCOMPOSED_INCREMENTAL=2',
 'inverse_watch':'-DCOMPOSED_INCREMENTAL=3','noop':'-DCOMPOSED_NOOP_CACHE=1',
 'slot':'-DCOMPOSED_SLOT_CACHE=1','node_local':'-DCOMPOSED_INCREMENTAL=4',
 'packed':'-DCOMPOSED_NOOP_CACHE=1 -DCOMPOSED_PACKED=1','fused':'-DCOMPOSED_FUSED=1',
 'nonempty':'-DCOMPOSED_NONEMPTY=1','certificate':'-DCOMPOSED_NONEMPTY=1 -DCOMPOSED_CERTIFICATE=1'}
rows=[]
def run(cmd,log,timeout=300):
    p=sp.run(cmd,cwd=root,env=env,stdout=sp.PIPE,stderr=sp.STDOUT,text=True,timeout=timeout)
    log.write_text(p.stdout);p.check_returncode();return p.stdout
for v,flags in variants.items():
    if a.only and v!=a.only:continue
    case=root/v;case.mkdir()
    for tag,defs in [('ref',''),('new',flags)]:
        sp.run(['make','K=9','CHECK=1',f'OUT={case/tag}',f'EXTRA={defs}'],cwd=src,env=env,check=True)
        cmd=['gcc','-std=c11','-O3','-march=native','-mtune=native','-flto','-fopenmp','-DNDEBUG','-DK=10','-DMOORE_CHECK_LEVEL=1','-DDEPTH_SAMPLE_STRIDE=1',*defs.split(),str(src/'sumj_probe.c'),'-o',str(case/f'probe_{tag}'),'-lm']
        (case/f'probe_{tag}.build-flags').write_text(' '.join(cmd)+'\n');sp.run(cmd,cwd=src,env=env,check=True)
    times={'ref':[], 'new':[]}
    for rep in range(a.repeats):
        for tag in (('ref','new') if rep%2==0 else ('new','ref')):
            out=run([str(case/tag),str(a.threads),'768'],case/f'k9_{tag}_{rep}.log')
            assert 'EXHAUSTED frontier:' in out and 'No graph found.' in out
            nw=re.search(r'^nodes=(\d+) assignments=(\d+)',out,re.M).groups()
            assert int(nw[0])==125935
            if v not in ('nonempty','certificate') or tag=='ref':assert int(nw[1])==465299
            t=float(re.search(r'Wall time: ([0-9.]+)',out)[1]);times[tag].append(t)
            rows.append([v,9,rep,tag,'',t,*nw,''])
    print(v,'K9 medians',*[statistics.median(times[x]) for x in ('ref','new')],flush=True)
    for rep in range(a.probe_repeats):
        for jid in (17,89,233):
            results={}
            for tag in (('ref','new') if rep%2==0 else ('new','ref')):
                out=run([str(case/f'probe_{tag}'),'768',str(jid),'5'],case/f'k10_{jid}_{tag}_{rep}.log')
                path=re.search(r'^PREFIX .*?path=(.*)$',out,re.M)[1]
                n,ass,h,t=re.search(r'PROBE result=0 nodes=(\d+) assignments=(\d+) hist=([0-9a-f]+) wall=([0-9.]+)',out).groups()
                results[tag]=(path,n,ass,h);rows.append([v,10,rep,tag,jid,float(t),n,ass,h]);print(v,jid,tag,t,flush=True)
            assert results['ref'][0]==results['new'][0],results
            if v not in ('nonempty','certificate'):assert results['ref']==results['new'],results
    with (root/'results.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow(['variant','k','repeat','side','job','wall_seconds','nodes','assignments','hist_digest']);w.writerows(rows)
