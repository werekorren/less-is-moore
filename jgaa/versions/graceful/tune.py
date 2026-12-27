#!/usr/bin/env python3
"""Measure actual K=9 wall time for thread/frontier combinations."""
import argparse,csv,os,re,statistics,subprocess
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--binary',default='./moore_k9')
p.add_argument('--cores',type=int,help='physical cores (default: detect Linux CPU topology)')
p.add_argument('--threads',help='comma-separated explicit test list')
p.add_argument('--jobs-per-thread',default='16,32,64,96,128')
p.add_argument('--repeats',type=int,default=3)
p.add_argument('--output',help='default: <binary name>_tuning.csv')
a=p.parse_args()
binary=Path(a.binary).resolve(strict=True)
allowed=os.sched_getaffinity(0)
if a.cores is None:
    try:
        # Count distinct sibling groups among CPUs available to this process.
        a.cores=len({Path(f'/sys/devices/system/cpu/cpu{c}/topology/thread_siblings_list').read_text().strip() for c in allowed})
    except OSError:a.cores=len(allowed)
    a.cores=max(1,a.cores)
threads=[int(x) for x in a.threads.split(',')] if a.threads else sorted(set(min(len(allowed),t) for t in [1,2,max(1,a.cores//2),a.cores,int(a.cores*1.5),2*a.cores]))
print(f'Physical-core estimate: {a.cores}, available logical CPUs: {len(allowed)}, thread sweep: {threads}',flush=True)
ratios=[int(x) for x in a.jobs_per_thread.split(',')]
if min(threads+ratios+[a.repeats])<1:p.error('positive counts required')
env=os.environ.copy()
for key in list(env):
    if key.startswith('MOORE_'):env.pop(key)
env.update({'OMP_DYNAMIC':'FALSE','OMP_PLACES':'cores','OMP_PROC_BIND':'close'})
out=Path(a.output or f"{binary.stem}_tuning.csv").resolve();out.parent.mkdir(parents=True,exist_ok=True)
logs=out.with_suffix('');logs.mkdir(exist_ok=True)
rows=[]
for t in threads:
    for r in ratios:
        job=max(8,t*r)
        w=[];counts=[];build=[];actual=[]
        for rep in range(a.repeats):
            pr=subprocess.run([str(binary),str(t),str(job)],cwd=logs,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
            (logs/f't{t}_j{job}_r{rep+1}.log').write_text(pr.stdout)
            m=re.search(r'Wall time: ([0-9.]+) seconds',pr.stdout)
            n=re.search(r'^nodes=(\d+) assignments=(\d+)',pr.stdout,re.M)
            f=re.search(r'(\d+) adaptive MRV jobs, .*frontier-build=([0-9.]+)s',pr.stdout)
            if pr.returncode or not all((m,n,f)) or 'EXHAUSTED frontier:' not in pr.stdout:
                raise SystemExit(f'failed or incomplete benchmark: t={t}, jobs={job}, rep={rep+1}')
            w.append(float(m[1]));counts.append((int(n[1]),int(n[2])));actual.append(int(f[1]));build.append(float(f[2]))
        if len(set(counts))!=1 or len(set(actual))!=1:
            raise SystemExit(f'non-deterministic completed search: t={t} jobs={job}')
        row={'threads':t,'requested_jobs':job,'jobs_per_thread':r,'actual_jobs':actual[0],
             'nodes':counts[0][0],'assignments':counts[0][1],'wall_median_s':statistics.median(w),
             'wall_min_s':min(w),'wall_max_s':max(w),'frontier_median_s':statistics.median(build)}
        rows.append(row);print(row,flush=True)
        with out.open('w',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=row);writer.writeheader();writer.writerows(rows)
print('Best measured combination:',min(rows,key=lambda x:x['wall_median_s']))
