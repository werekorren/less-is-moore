#!/usr/bin/env python3
"""Train GCC PGO on the actual solver, then benchmark held-out subtrees.
No CHECK change. K10 training uses bounded-depth subtrees, not full search.
Profile data is machine/build specific; run locally, never ship it as portable.
"""
import argparse, csv, os, re, statistics, subprocess as sp
from pathlib import Path
src=Path(__file__).resolve().parent
ap=argparse.ArgumentParser(description=__doc__)
ap.add_argument('--output',type=Path,required=True)
ap.add_argument('--k',type=int,choices=(9,10),required=True)
ap.add_argument('--extra',default='')
ap.add_argument('--threads',type=int,default=4)
ap.add_argument('--repeats',type=int,default=5)
ap.add_argument('--train-only',action='store_true')
a=ap.parse_args();root=a.output.resolve();root.mkdir(parents=True,exist_ok=False)
env={k:v for k,v in os.environ.items() if not k.startswith('MOORE_')}
env['OMP_DYNAMIC']='false';env.setdefault('OMP_PLACES','cores');env.setdefault('OMP_PROC_BIND','close')
profile=root/'profile';profile.mkdir();pgo=root/f'moore_pgo_k{a.k}';ref=root/f'moore_ref_k{a.k}'
common=['gcc','-std=c11','-O3','-march=native','-mtune=native','-flto','-fopenmp','-DNDEBUG',f'-DK={a.k}','-DMOORE_CHECK_LEVEL=1','-DDEPTH_SAMPLE_STRIDE=1','-DSTATUS_PRINTOUT="30sec"',*a.extra.split(),str(src/'main.c'),str(src/'moore_matrix.c'),'-lm']
def build(binary,flags,log):
    cmd=common+flags+['-o',str(binary)];(root/(log+'.flags')).write_text(' '.join(cmd)+'\n')
    with (root/(log+'.log')).open('w') as f:sp.run(cmd,cwd=src,env=env,stdout=f,stderr=sp.STDOUT,check=True)
def run(binary,threads,name,**extra):
    p=sp.run([str(binary),str(threads),'768'],cwd=root,env={**env,**{k:str(v) for k,v in extra.items()}},stdout=sp.PIPE,stderr=sp.STDOUT,text=True,timeout=180)
    (root/name).write_text(p.stdout);p.check_returncode()
    expected='Selected subtree exhausted; no global conclusion.' if 'MOORE_JOB_INDEX' in extra else 'No graph found.'
    assert expected in p.stdout and 'EXHAUSTED' in p.stdout,(name,p.stdout[-3000:])
    return p.stdout
build(pgo,[f'-fprofile-generate={profile}','-fprofile-update=atomic'],'generate')
if a.k==9:run(pgo,1,'train_k9.log')
else:
    for id in (25,144,377):
        run(pgo,1,f'train_{id}.log',MOORE_JOB_INDEX=id,MOORE_PROBE_STEPS=7,MOORE_PROBE_SEED=id+97)
assert list(profile.rglob('*.gcda')),'missing profile data'
build(pgo,[f'-fprofile-use={profile}','-fprofile-correction','-Werror=missing-profile','-Werror=coverage-mismatch'],'use')
if a.train_only:
    print('Trained and linked',pgo);raise SystemExit
build(ref,[],'reference');rows=[]
for rep in range(a.repeats):
    for id in ((None,) if a.k==9 else (17,89,233)):
        extra={} if id is None else dict(MOORE_JOB_INDEX=id,MOORE_PROBE_STEPS=5,MOORE_PROBE_SEED=id+1)
        result={}
        for side,binary in ((('ref',ref),('pgo',pgo)) if rep%2==0 else (('pgo',pgo),('ref',ref))):
            out=run(binary,a.threads if a.k==9 else 1,f'test_{id}_{side}_{rep}.log',**extra)
            path=re.search(r'^PROBE .*?path=(.*)$',out,re.M) if id is not None else None
            n,ass=re.search(r'^nodes=(\d+) assignments=(\d+)',out,re.M).groups()
            t=float(re.search(r'Wall time: ([0-9.]+)',out)[1]);result[side]=(path[1] if path else '',n,ass)
            rows.append([a.k,rep,side,id,t,n,ass]);print(a.k,rep,id,side,t,n,ass,flush=True)
        assert result['ref']==result['pgo'],result
    with (root/'results.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow(['k','repeat','side','job','wall_seconds','nodes','assignments']);w.writerows(rows)
print('Finished verified paired PGO evaluation',flush=True)
