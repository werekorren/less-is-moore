#!/usr/bin/env python3
"""Reproduce the manuscript's short configurations or replay the degree-10 audit."""
import argparse, csv, os, re, statistics, subprocess as sp
from pathlib import Path
root = Path(__file__).resolve().parents[1]
ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument('mode', choices=('quick','laptop','k10-audit','paired9'))
ap.add_argument('--output', type=Path, required=True)
ap.add_argument('--threads', type=int, default=4, help='quick/paired9 worker count')
ap.add_argument('--repeats', type=int, help='defaults: laptop=10, paired9=3, quick=1')
ap.add_argument('--check', type=int, choices=(0,1,2), default=1)
a = ap.parse_args()
if a.threads < 1 or (a.repeats is not None and a.repeats < 1):
    ap.error('worker count and repetitions must be positive')
out = a.output.resolve(); out.mkdir(parents=True,exist_ok=False)
env = {k:v for k,v in os.environ.items() if not k.startswith('MOORE_')}
env['OMP_DYNAMIC']='false';env.setdefault('OMP_PLACES','cores');env.setdefault('OMP_PROC_BIND','close')
tmp=out/'tmp';tmp.mkdir();env['TMPDIR']=str(tmp)
measured=root/'versions/sum_to_j'
latest=root/'solver'
def build(src,k,check,tag,extra=(),opts=()):
    binary=out/tag
    with (out/(tag+'.build.log')).open('w') as log:
        sp.run(['make',f'K={k}',f'CHECK={check}',f'OUT={binary}',*opts,'EXTRA='+' '.join(extra)],cwd=src,env=env,stdout=log,stderr=sp.STDOUT,check=True)
    return binary
def run(binary,threads,target,tag,overrides=None):
    log=out/(tag+'.log')
    with log.open('w') as f:
        sp.run([str(binary),str(threads),str(target)],env={**env,**(overrides or {})},cwd=out,stdout=f,stderr=sp.STDOUT,check=True)
    return log,log.read_text()
def parse(s):
    n=re.search(r'^nodes=(\d+) assignments=(\d+)$',s,re.M)
    wall=re.search(r'Wall time: ([0-9.]+)',s)
    j=re.search(r'(\d+) adaptive MRV jobs',s)
    assert n and wall and j
    return int(j[1]),int(n[1]),int(n[2]),float(wall[1])
def check(k,log,s):
    if k==7:
        assert 'Found graph.' in s
        sp.run(['python3',str(latest/'verify_moore_output.py'),str(log)],check=True)
    else:
        jobs,_,_,_=parse(s)
        assert f'EXHAUSTED frontier: {jobs}/{jobs} jobs' in s and 'No graph found.' in s
    assert f'Correctness mode: level {a.check}' in s
def rows_write(rows):
    with (out/'results.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
def config_rows():
    with (root/'data/laptop/laptop_summary.csv').open() as f:
        return {(int(r['degree']),int(r['threads'])):r for r in csv.DictReader(f)}
if a.mode=='k10-audit':
    # The earlier, production Sum-to-J revision is the one used for the historical manifest.
    data=root/'data/k10_completion'
    b=build(measured,10,1,'k10_manifest')
    dest=out/'frontier.txt'
    run(b,1,1536,'manifest',{'MOORE_FRONTIER_MANIFEST':str(dest)})
    assert dest.read_bytes()==(data/'frontier.txt').read_bytes(), 'manifest differs'
    print('MATCH: all 932 exact frontier paths',flush=True)
    b=build(measured,10,2,'k10_check2')
    with (data/'job_profile.csv').open() as f:
        profiles={int(r['job_id']):r for r in csv.DictReader(f)}
    for job in (0,345,346):
        log,s=run(b,1,1536,f'replay_{job}',{'MOORE_JOB_INDEX':str(job)})
        assert 'Correctness mode: level 2' in s and 'Selected subtree exhausted; no global conclusion.' in s
        _,nodes,assignments,wall=parse(s)
        r=profiles[job];assert (nodes,assignments)==(int(r['nodes']),int(r['assignments']))
        m=re.search(r'^PROBE id=(\d+) len=(\d+) path=(.*)$',s,re.M)
        assert m and int(m[1])==job
        expect=r['replay_path'].split()
        assert int(m[2])==int(expect[1]) and m[3].rstrip(',').split(',')==expect[2:]
        print(f'MATCH: job {job}, {nodes} nodes, {assignments} assignments, {wall:.3f}s',flush=True)
    print('Manifest and three independent replays matched; not a full K=10 rerun.')
elif a.mode=='paired9':
    # Exact earlier common-driver comparisons. Retain the same switches, work
    # counters, target, validation and status frequency as the recorded A/B.
    src=root/'versions/path_kernel'
    binaries={v:build(src,9,a.check,v,opts=(f'ALGO={algo}','STATUS_PRINTOUT=1d')) for v,algo in [('legacy','legacy'),('optimized','optimized')]}
    rows=[]
    for rep in range(a.repeats or 3):
        for v in (('legacy','optimized') if rep%2==0 else ('optimized','legacy')):
            log,s=run(binaries[v],a.threads,768,f'{v}_{rep+1}')
            check(9,log,s)
            j,n,ass,w=parse(s)
            assert (j,n,ass)==({'legacy':(555,2920685,11252982),'optimized':(555,125935,465299)}[v])
            rows.append(dict(variant=v,repetition=rep+1,threads=a.threads,jobs=j,nodes=n,assignments=ass,wall_seconds=w));rows_write(rows)
            print(rows[-1],flush=True)
    med={v:statistics.median(r['wall_seconds'] for r in rows if r['variant']==v) for v in binaries}
    print(med,'ratio',med['legacy']/med['optimized'])
else:
    rows=[]
    reps=a.repeats or (10 if a.mode=='laptop' else 1)
    conf=config_rows()
    sources=[('sum_to_j',measured)] if a.mode=='laptop' else [('sum_to_j',measured),('latest',latest)]
    for name,src in sources:
        for k in (7,8,9):
            b=build(src,k,a.check,f'{name}_k{k}')
            settings=[(t,128*t) for t in (1,6,12)] if a.mode=='laptop' else [(a.threads,128 if k<9 else 768)]
            for t,target in settings:
                for i in range(1,reps+1):
                    log,s=run(b,t,target,f'{name}_k{k}_t{t}_r{i}')
                    check(k,log,s)
                    j,n,ass,w=parse(s)
                    if a.mode=='laptop':
                        expected=conf[k,t]
                        assert (j,n,ass)==tuple(int(expected[x]) for x in ('actual_jobs','nodes','assignments'))
                    else:
                        assert (n,ass)=={7:(1,0),8:(588,1557),9:(125935,465299)}[k]
                    rows.append(dict(revision=name,degree=k,threads=t,target=target,actual_jobs=j,nodes=n,assignments=ass,wall_seconds=w,result='verified_graph' if k==7 else 'exhausted',check=a.check,repetition=i));rows_write(rows)
                    print(rows[-1],flush=True)
    print('All configurations passed; wall time depends on hardware.')
