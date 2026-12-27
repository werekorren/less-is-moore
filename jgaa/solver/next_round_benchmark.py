#!/usr/bin/env python3
"""Paired exact-search experiments. Run one candidate against a chosen reference.
K7 stops at first verified graph; K8/K9 require complete frontier exhaustion.
K10 probes exhaust exact, printed matched subtrees; no extrapolation.
"""
import argparse,csv,os,re,statistics,subprocess as sp,shutil
from pathlib import Path
src=Path(__file__).resolve().parent
ap=argparse.ArgumentParser(description=__doc__)
ap.add_argument('--output',type=Path,required=True)
ap.add_argument('--ref',default='',help='reference EXTRA flags')
ap.add_argument('--reuse-ref',type=Path,help='directory of an already built reference (same build/check flags)')
ap.add_argument('--reuse-side',choices=['ref','new'],default='ref')
ap.add_argument('--candidate',required=True,help='candidate EXTRA flags')
ap.add_argument('--threads',type=int,default=4)
ap.add_argument('--repeats',type=int,default=5)
ap.add_argument('--probe-repeats',type=int,default=1)
ap.add_argument('--check',type=int,default=1)
ap.add_argument('--small',action='store_true',help='also verify K7 and exhaust K8')
ap.add_argument('--steps',type=int,default=5)
a=ap.parse_args();root=a.output.resolve();root.mkdir(parents=True,exist_ok=False)
env={k:v for k,v in os.environ.items() if not k.startswith('MOORE_')}
env['OMP_DYNAMIC']='false';env.setdefault('OMP_PLACES','cores');env.setdefault('OMP_PROC_BIND','close')
flags={'ref':a.ref,'new':a.candidate};rows=[]
for tag,defs in flags.items():
    for k in ((7,8,9) if a.small else (9,)):
        if tag=='ref' and a.reuse_ref:
            for ext in ('','.build-flags'):
                shutil.copy2(a.reuse_ref/f'{a.reuse_side}_k{k}{ext}',root/f'ref_k{k}{ext}')
        else:sp.run(['make',f'K={k}',f'CHECK={a.check}',f'OUT={root/f"{tag}_k{k}"}',f'EXTRA={defs}'],cwd=src,env=env,check=True)
    if not a.probe_repeats:continue
    if tag=='ref' and a.reuse_ref:
        for ext in ('','.build-flags'):shutil.copy2(a.reuse_ref/f'probe_{a.reuse_side}{ext}',root/f'probe_ref{ext}')
        continue
    cmd=['gcc','-std=c11','-O3','-march=native','-mtune=native','-flto','-fopenmp','-DNDEBUG','-DK=10',f'-DMOORE_CHECK_LEVEL={a.check}','-DDEPTH_SAMPLE_STRIDE=1',*defs.split(),str(src/'sumj_probe.c'),'-o',str(root/f'probe_{tag}'),'-lm']
    (root/f'probe_{tag}.build-flags').write_text(' '.join(cmd)+'\n');sp.run(cmd,cwd=src,env=env,check=True)
def run(cmd,name):
    p=sp.run(cmd,cwd=root,env=env,stdout=sp.PIPE,stderr=sp.STDOUT,text=True,timeout=300)
    (root/name).write_text(p.stdout);p.check_returncode();return p.stdout
for k in ((7,8,9) if a.small else (9,)):
    times={'ref':[], 'new':[]}
    for rep in range(a.repeats if k==9 else 1):
        for tag in (('ref','new') if rep%2==0 else ('new','ref')):
            name=f'k{k}_{tag}_{rep}.log';out=run([str(root/f'{tag}_k{k}'),str(a.threads),str(768 if k==9 else 128)],name)
            if k==7:
                assert 'Found graph.' in out;sp.run(['python3',str(src/'verify_moore_output.py'),str(root/name)],check=True)
            else:assert 'EXHAUSTED frontier:' in out and 'No graph found.' in out
            nw=re.search(r'^nodes=(\d+) assignments=(\d+)',out,re.M).groups()
            t=float(re.search(r'Wall time: ([0-9.]+)',out)[1]);times[tag].append(t)
            rows.append([k,rep,tag,'',t,*nw,'']);print(k,tag,rep,t,*nw,flush=True)
    print('K',k,'median ref/new',*[statistics.median(times[x]) for x in ('ref','new')],flush=True)
for rep in range(a.probe_repeats):
    for jid in (17,89,233):
        paths={}
        for tag in (('ref','new') if rep%2==0 else ('new','ref')):
            out=run([str(root/f'probe_{tag}'),'768',str(jid),str(a.steps)],f'k10_{jid}_{tag}_{rep}.log')
            paths[tag]=re.search(r'^PREFIX .*?path=(.*)$',out,re.M)[1]
            n,ass,h,t=re.search(r'PROBE result=0 nodes=(\d+) assignments=(\d+) hist=([0-9a-f]+) wall=([0-9.]+)',out).groups()
            rows.append([10,rep,tag,jid,float(t),n,ass,h]);print(10,jid,tag,t,n,ass,flush=True)
            for line in out.splitlines():
                if line.startswith(('CONFLICT ','DEEP_SYM ')):print(line,flush=True)
        assert paths['ref']==paths['new'],paths
with (root/'results.csv').open('w',newline='') as f:
    w=csv.writer(f);w.writerow(['k','repeat','side','job','wall_seconds','nodes','assignments','hist_digest']);w.writerows(rows)
