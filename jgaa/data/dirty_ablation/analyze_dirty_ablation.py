#!/usr/bin/env python3
"""Verify the paired laptop SUMJ_DIRTY ablation and regenerate its statistics."""
import argparse, ast, csv, io, math, re, statistics as st, zipfile
from collections import defaultdict
from pathlib import Path

ap=argparse.ArgumentParser(description=__doc__)
ap.add_argument('--archive',type=Path,default=Path(__file__).with_name('dirty_ablation_raw.zip'))
ap.add_argument('--output',type=Path,default=Path(__file__).resolve().parent)
a=ap.parse_args()
a.output.mkdir(parents=True,exist_ok=True)
def require(p,s):
    m=re.search(p,s,re.M)
    assert m,p
    return m.groups()
def graph(s):
    start=s.index('matrix([\n')+len('matrix(')
    end=s.index('])',start)
    A=ast.literal_eval(s[start:end+1])
    assert len(A)==50 and all(len(row)==50 for row in A)
    for i in range(50):
        assert A[i][i]==0 and sum(A[i])==7 and all(x in (0,1) for x in A[i])
        for j in range(i+1,50):
            assert A[i][j]==A[j][i] and A[i][j]+sum(x*y for x,y in zip(A[i],A[j]))==1

rows={}
configs=defaultdict(list)
verified=exhausted=0
with zipfile.ZipFile(a.archive) as z:
    assert z.testzip() is None
    names=set(z.namelist())
    pre=next(s.rsplit('/',1)[0]+'/' for s in names if s.endswith('/results.csv'))
    def read(name):return z.read(pre+name).decode()
    def table(name):return list(csv.DictReader(io.StringIO(read(name))))
    supplied=table('results.csv')
    assert len(supplied)==360
    for i,r in enumerate(supplied):
        k,t,rep,m=(int(r[x]) for x in ('k','threads','repeat','dirty'))
        assert (k,t,rep,m) not in rows
        assert int(r['requested_jobs'])==128*t
        # Preserve alternating order: odd pair off/on; even pair on/off.
        assert m==((0,2) if rep%2 else (2,0))[i%2]
        s=read(f'k{k}_t{t}_r{rep:02d}_dirty{m}.log')
        assert f'Requested balanced frontier: {128*t} jobs' in s
        assert f'Searching degree {k} Moore graph' in s
        assert f'Sum-to-J: dirty={m} min-degree=4 dual-block=0 transpose-canon=0' in s
        assert 'Composed propagation: dirty=0 noop-cache=0 slot-cache=0 packed=0 fused=0 nonempty=0 certificate=0' in s
        assert 'Algorithm: path=1 dual=1 incidence-MRV=1 path-min-degree=4 block-bitmatch=1' in s
        assert 'Correctness mode: level 1' in s
        threads,jobs,pruned,frontier=require(r'^Balanced search: (\d+) thread\(s\), (\d+) adaptive MRV jobs, frontier symmetry-pruned=(\d+) equivalent branches, frontier-build=([\d.]+)s$',s)
        assert int(threads)==t and int(jobs)==int(r['actual_jobs'])
        n,ass=map(int,require(r'^nodes=(\d+) assignments=(\d+)$',s))
        wall=float(require(r'^Wall time: ([\d.]+) seconds$',s)[0])
        assert (n,ass,wall)==(int(r['nodes']),int(r['assignments']),float(r['wall_seconds']))
        workers=re.findall(r'^\s*T(\d+) jobs=\s*(\d+) nodes=\s*(\d+) assignments=\s*(\d+) busy=\s*([\d.]+)s$',s,re.M)
        assert len(workers)==t and sum(int(x[2]) for x in workers)==n and sum(int(x[3]) for x in workers)==ass
        if k==7:
            assert 'Found graph.' in s
            graph(s);verified+=1
        else:
            assert f'EXHAUSTED frontier: {jobs}/{jobs} jobs' in s and 'No graph found.' in s
            exhausted+=1
        assert 'sample-stride=1' in s
        rows[k,t,rep,m]=dict(wall=wall,jobs=int(jobs),nodes=n,assignments=ass,pruned=int(pruned),frontier=float(frontier),maxbusy=max(float(v[4]) for v in workers),sumbusy=sum(float(v[4]) for v in workers))
    assert set(rows)=={(k,t,i,m) for k in (7,8,9) for t in (1,6,12) for i in range(1,21) for m in (0,2)}
    orig={(int(r['k']),int(r['threads'])):r for r in table('summary.csv')}
    pairs=[]
    for k in (7,8,9):
        for t in (1,6,12):
            expected=None
            for i in range(1,21):
                x,y=rows[k,t,i,0],rows[k,t,i,2]
                for field in ('jobs','nodes','assignments','pruned'):
                    assert x[field]==y[field],(k,t,i,field)
                work=tuple(x[f] for f in ('jobs','nodes','assignments','pruned'))
                if expected is None: expected=work
                assert work==expected
                p=dict(k=k,threads=t,repeat=i,order='off_on' if i%2 else 'on_off',jobs=x['jobs'],nodes=x['nodes'],assignments=x['assignments'],symmetry_pruned=x['pruned'])
                for field in ('wall','frontier','maxbusy','sumbusy'):
                    p[field+'_off_s']=x[field];p[field+'_on_s']=y[field]
                p['paired_change_pct']=100*(y['wall']/x['wall']-1)
                p['post_frontier_change_pct']=100*((y['wall']-y['frontier'])/(x['wall']-x['frontier'])-1)
                pairs.append(p);configs[k,t].append(p)
    summary=[]
    for (k,t),g in sorted(configs.items()):
        diffs=sorted(p['paired_change_pct'] for p in g)
        wins=sum(d<0 for d in diffs)
        n=len(diffs);assert n==20
        med=lambda f:st.median(r[f] for r in g)
        # 6th and 15th order statistics form a nominal 95.86% sign-based
        # interval for the population median under independent continuous pairs.
        p=min(1.,2*sum(math.comb(n,i) for i in range(min(wins,n-wins)+1))/2**n)
        r=dict(k=k,threads=t,requested_jobs=128*t,pairs=n,
            actual_jobs=g[0]['jobs'],nodes=g[0]['nodes'],assignments=g[0]['assignments'],
            median_off_s=med('wall_off_s'),median_on_s=med('wall_on_s'),
            paired_change_pct=st.median(diffs),interval_lower_pct=diffs[5],interval_upper_pct=diffs[14],
            dirty_wins=wins,nominal_sign_p_value=p,
            frontier_off_s=med('frontier_off_s'),frontier_on_s=med('frontier_on_s'),
            maxbusy_off_s=med('maxbusy_off_s'),maxbusy_on_s=med('maxbusy_on_s'),
            post_frontier_change_pct=med('post_frontier_change_pct'),
            on_second_change_pct=st.median(p['paired_change_pct'] for p in g if p['repeat']%2),
            on_first_change_pct=st.median(p['paired_change_pct'] for p in g if not p['repeat']%2))
        for f in ('median_off_s','median_on_s','paired_change_pct','dirty_wins'):
            assert math.isclose(float(orig[k,t][f]),r[f],abs_tol=1e-10)
        summary.append(r)

for name,table in [('pairs.csv',pairs),('paired_summary.csv',summary)]:
    with (a.output/name).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=table[0]);w.writeheader();w.writerows(table)
print(f'Verified {len(rows)} raw runs, {len(pairs)} alternating pairs; {verified} independently verified adjacency matrices; {exhausted} complete negative searches.')
print('All work counters including actual jobs and symmetry prunes match within pairs, and are constant within configurations.')
for r in summary:
    print(f"K={r['k']} t={r['threads']}: {r['median_off_s']:.6f} / {r['median_on_s']:.6f} s, paired {r['paired_change_pct']:+.2f}% [{r['interval_lower_pct']:+.2f}, {r['interval_upper_pct']:+.2f}], wins {r['dirty_wins']}/20; frontier {r['frontier_off_s']:.4f}/{r['frontier_on_s']:.4f} s; post-frontier {r['post_frontier_change_pct']:+.2f}%")
print('Intervals are descriptive nominal 95.86% sign-based intervals conditional on independent pairs; no multiple-comparison adjustment. Frontier timing is rounded to milliseconds; post-frontier time is subtraction, not a pure worker-only benchmark.')
