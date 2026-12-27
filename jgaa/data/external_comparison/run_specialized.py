#!/usr/bin/env python3
import pathlib, subprocess, sys, os, time, re
d=pathlib.Path(__file__).resolve().parent
k,run=sys.argv[1:3]
out=d/'logs'/f'specialized_k{k}_{run}'
env=dict(os.environ,OMP_NUM_THREADS='1',OMP_DYNAMIC='false',OMP_PROC_BIND='false')
env.pop('OMP_PLACES',None)
t=time.perf_counter()
with open(str(out)+'.log','w') as f:
    rc=subprocess.run([str(d/'specialized'/f'moore_k{k}'),'1','128'],cwd=d/'specialized',env=env,stdout=f,stderr=subprocess.STDOUT,check=True)
elapsed=time.perf_counter()-t
log=pathlib.Path(str(out)+'.log').read_text()
assert 'Correctness mode: level 1' in log and 'Sum-to-J: dirty=0' in log
wall=float(re.search(r'Wall time: ([0-9.]+) seconds',log)[1])
if k=='7':
    result=subprocess.run([sys.executable,str(d/'verify_moore_output.py'),str(out)+'.log'],capture_output=True,text=True,check=True)
    pathlib.Path(str(out)+'.verify').write_text(result.stdout)
else:
    counts={'8':(88,588,1557),'9':(117,170707,631790)}
    jobs,nodes,assign=counts[k]
    assert f'EXHAUSTED frontier: {jobs}/{jobs} jobs' in log and f'nodes={nodes} assignments={assign}' in log and 'No graph found.' in log
pathlib.Path(str(out)+'.time').write_text(f'real {elapsed:.6f}\n')
print(f'specialized k={k} run={run} wall={wall:.6f} process={elapsed:.6f}',flush=True)
